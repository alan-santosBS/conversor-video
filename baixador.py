"""
Download de vídeos e músicas a partir de links (YouTube e outros sites), usando o yt-dlp.

Segurança:
  * O yt-dlp e o Deno vêm SOMENTE das páginas oficiais no GitHub (endereços fixos abaixo).
  * Cada arquivo baixado tem a "impressão digital" (SHA-256) conferida com a lista
    publicada pelo próprio projeto. Se não bater, o arquivo é descartado.
  * Nada é atualizado sozinho: o programa só verifica e avisa; quem atualiza é o usuário.
  * Tudo fica na pasta do usuário (sem precisar de administrador).
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
import zipfile

import motor as m

PASTA = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                     "ConversorDeVideo", "componentes")
YTDLP = os.path.join(PASTA, "yt-dlp.exe")
DENO = os.path.join(PASTA, "deno.exe")
PASTA_TEMP = os.path.join(PASTA, "..", "temp")

REPO_YTDLP = "yt-dlp/yt-dlp"
REPO_DENO = "denoland/deno"
ARQ_YTDLP = "yt-dlp.exe"
ARQ_DENO = "deno-x86_64-pc-windows-msvc.zip"

CABECALHO = {"User-Agent": "ConversorDeVideo", "Accept": "application/vnd.github+json"}


class ErroSeguranca(Exception):
    pass


class Cancelado(Exception):
    pass

# ---------------------------------------------------------------------------
# Componentes (instalar / verificar versão)
# ---------------------------------------------------------------------------

def instalado():
    return os.path.isfile(YTDLP)


def deno_instalado():
    return os.path.isfile(DENO)


def versao_instalada():
    if not instalado():
        return None
    try:
        r = subprocess.run([YTDLP, "--version"], capture_output=True, text=True, timeout=30,
                           creationflags=m.SEM_JANELA)
        return r.stdout.strip() or None
    except OSError:
        return None


def versao_deno_instalada():
    """Ex.: 'v2.9.9' (no mesmo formato das versões publicadas no GitHub)."""
    if not deno_instalado():
        return None
    try:
        r = subprocess.run([DENO, "--version"], capture_output=True, text=True, timeout=30,
                           creationflags=m.SEM_JANELA)
        achou = re.search(r"deno\s+(\d+\.\d+\.\d+)", r.stdout)
        return f"v{achou.group(1)}" if achou else None
    except OSError:
        return None


def _com_retentativas(funcao, tentativas=4):
    """O GitHub às vezes falha por alguns segundos (502/503/504): tenta de novo."""
    for n in range(tentativas):
        try:
            return funcao()
        except urllib.error.HTTPError as e:
            if e.code < 500 or n == tentativas - 1:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if n == tentativas - 1:
                raise
        time.sleep(2 * (n + 1))


def _baixar_json(url):
    def pedir():
        req = urllib.request.Request(url, headers=CABECALHO)
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))
    return _com_retentativas(pedir)


def _tag_pelo_redirecionamento(repo):
    """github.com/<repo>/releases/latest redireciona para .../releases/tag/<versão>."""
    def pedir():
        req = urllib.request.Request(f"https://github.com/{repo}/releases/latest", method="HEAD",
                                     headers={"User-Agent": "ConversorDeVideo"})
        with urllib.request.urlopen(req, timeout=20) as r:
            achou = re.search(r"/releases/tag/([^/?#]+)$", r.geturl())
            if not achou:
                raise urllib.error.URLError("versão não encontrada")
            return urllib.request.unquote(achou.group(1))
    return _com_retentativas(pedir, tentativas=2)


def _ultima_release(repo):
    try:
        tag = _tag_pelo_redirecionamento(repo)
    except Exception:
        try:
            tag = _baixar_json(f"https://api.github.com/repos/{repo}/releases/latest")["tag_name"]
        except Exception as e:
            raise ConnectionError("Não foi possível falar com o GitHub agora. Verifique a "
                                  "internet ou tente de novo em alguns minutos.") from e
    if not re.fullmatch(r"[\w.\-]+", tag):
        raise ErroSeguranca(f"Versão com nome inesperado: {tag!r}")
    return tag, f"https://github.com/{repo}/releases/download/{tag}/"


def ultima_versao():
    """Versão mais nova do yt-dlp publicada no GitHub oficial."""
    return _ultima_release(REPO_YTDLP)[0]


def tem_atualizacao():
    """Retorna (instalada, mais_nova) ou levanta erro se não houver internet."""
    nova = ultima_versao()
    atual = versao_instalada()
    return atual, nova if atual != nova else None


def verificar_atualizacoes():
    """
    Verifica o yt-dlp e o Deno (se instalado) no GitHub oficial.
    Retorna (versoes_instaladas, pendentes), onde pendentes é uma lista de
    dicts {nome, atual, nova, instalar}. Levanta erro se não houver internet.
    """
    componentes = [("yt-dlp", REPO_YTDLP, versao_instalada, instalar_ytdlp)]
    if deno_instalado():
        componentes.append(("Deno", REPO_DENO, versao_deno_instalada, instalar_deno))
    instaladas, pendentes = {}, []
    for nome, repo, versao, instalar in componentes:
        atual = versao()
        nova = _ultima_release(repo)[0]
        instaladas[nome] = atual
        if atual != nova:
            pendentes.append(dict(nome=nome, atual=atual or "?", nova=nova, instalar=instalar))
    return instaladas, pendentes


def _baixar(url, destino, ao_progredir=None, cancelar=None):
    """Baixa um arquivo do GitHub oficial (só aceita endereços github.com/<repo>/releases)."""
    if not re.match(r"^https://github\.com/(yt-dlp/yt-dlp|denoland/deno)/releases/download/", url):
        raise ErroSeguranca(f"Endereço não permitido: {url}")
    return _com_retentativas(lambda: _baixar_uma_vez(url, destino, ao_progredir, cancelar))


def _baixar_uma_vez(url, destino, ao_progredir, cancelar):
    req = urllib.request.Request(url, headers={"User-Agent": "ConversorDeVideo"})
    with urllib.request.urlopen(req, timeout=30) as r, open(destino, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        feito = 0
        while True:
            if cancelar and cancelar():
                raise Cancelado()
            bloco = r.read(256 * 1024)
            if not bloco:
                break
            f.write(bloco)
            feito += len(bloco)
            if ao_progredir:
                ao_progredir(feito, total)


def _baixar_texto(url):
    tmp = tempfile.mktemp(suffix=".txt")
    try:
        _baixar(url, tmp)
        with open(tmp, encoding="utf-8", errors="replace") as f:
            return f.read()
    finally:
        m.apagar(tmp)


def _sha256(caminho):
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest().lower()


def instalar_ytdlp(ao_progredir=None, cancelar=None):
    os.makedirs(PASTA, exist_ok=True)
    tag, base = _ultima_release(REPO_YTDLP)
    somas = _baixar_texto(base + "SHA2-256SUMS")
    esperado = None
    for linha in somas.splitlines():
        partes = linha.split()
        if len(partes) == 2 and partes[1].lstrip("*") == ARQ_YTDLP:
            esperado = partes[0].lower()
    if not esperado:
        raise ErroSeguranca("A lista de impressões digitais do yt-dlp não tem o arquivo esperado.")
    tmp = YTDLP + ".baixando"
    try:
        _baixar(base + ARQ_YTDLP, tmp, ao_progredir, cancelar)
        if _sha256(tmp) != esperado:
            raise ErroSeguranca("A impressão digital do yt-dlp NÃO confere. O arquivo foi "
                                "descartado por segurança.")
        os.replace(tmp, YTDLP)
    finally:
        m.apagar(tmp)
    return tag


def instalar_deno(ao_progredir=None, cancelar=None):
    os.makedirs(PASTA, exist_ok=True)
    tag, base = _ultima_release(REPO_DENO)
    soma = re.search(r"\b([0-9a-fA-F]{64})\b", _baixar_texto(base + ARQ_DENO + ".sha256sum"))
    if not soma:
        raise ErroSeguranca("Não foi possível ler a impressão digital do Deno.")
    tmp = os.path.join(PASTA, "deno.zip.baixando")
    try:
        _baixar(base + ARQ_DENO, tmp, ao_progredir, cancelar)
        if _sha256(tmp) != soma.group(1).lower():
            raise ErroSeguranca("A impressão digital do Deno NÃO confere. O arquivo foi "
                                "descartado por segurança.")
        with zipfile.ZipFile(tmp) as z:
            with z.open("deno.exe") as origem, open(DENO + ".novo", "wb") as destino:
                shutil.copyfileobj(origem, destino)
        os.replace(DENO + ".novo", DENO)
    finally:
        m.apagar(tmp)
        m.apagar(DENO + ".novo")
    return tag

# ---------------------------------------------------------------------------
# Opções de download
# ---------------------------------------------------------------------------

QUALIDADES_VIDEO = {
    "Melhor compatível (MP4)": None,
    "1080p": 1080,
    "720p": 720,
    "480p": 480,
    "360p": 360,
    "Máxima (pode vir em MKV)": "max",
}

FORMATOS_AUDIO = {
    "MP3": "mp3", "M4A": "m4a", "FLAC": "flac", "WAV": "wav", "OGG": "vorbis", "OPUS": "opus",
    "Original (sem converter)": "best",
}

BITRATES = {"320 kbps": "320K", "192 kbps (recomendado)": "192K", "128 kbps": "128K"}

SEM_CAPA = {"WAV"}      # formatos que não aceitam capa


def comando(url, op, pasta_temp):
    pasta = op["pasta"]
    cmd = [YTDLP, "--newline", "--progress", "--no-colors", "--encoding", "utf-8",
           "--ffmpeg-location", m.FFMPEG, "--windows-filenames", "--no-mtime",
           "--concurrent-fragments", "4", "-P", pasta, "-P", f"temp:{pasta_temp}",
           "--progress-template",
           "download:PROG %(progress._percent_str)s|%(progress._speed_str)s|%(progress._eta_str)s",
           "--print", "before_dl:ITEM %(playlist_index|)s/%(n_entries|)s|%(title)s",
           "--print", "after_move:ARQUIVO %(webpage_url|)s|%(filepath)s"]
    if deno_instalado():
        cmd += ["--js-runtimes", f"deno:{DENO}"]
    if op.get("playlist"):
        cmd += ["--yes-playlist", "-o",
                "%(playlist_title,playlist_id|Playlist)s/%(playlist_index|0)02d - %(title)s.%(ext)s"]
    else:
        cmd += ["--no-playlist", "-o", "%(title)s.%(ext)s"]

    if op["modo"] == "audio":
        fmt = FORMATOS_AUDIO[op["formato_audio"]]
        cmd += ["-f", "ba/b", "-x", "--audio-format", fmt]
        if fmt in ("mp3", "m4a", "vorbis", "opus"):
            cmd += ["--audio-quality", BITRATES.get(op.get("bitrate"), "192K")]
        if op.get("capa") and op["formato_audio"] not in SEM_CAPA:
            cmd += ["--embed-thumbnail", "--convert-thumbnails", "jpg", "--embed-metadata"]
        if op.get("normalizar") and fmt != "best":
            cmd += ["--postprocessor-args", f"ExtractAudio:-af {m.NORMALIZAR} -ar 48000"]
    else:
        q = QUALIDADES_VIDEO[op["qualidade_video"]]
        if q == "max":
            cmd += ["-S", "res,fps", "--merge-output-format", "mkv"]
        else:
            ordem = "vcodec:h264,acodec:m4a" + (f",res:{q}" if q else "")
            cmd += ["-S", ordem, "--merge-output-format", "mp4"]
    return cmd + ["--", url]


def comando_legenda(url, video):
    """
    Baixa só a legenda em português, com o mesmo nome do vídeo (ex.: video.pt-en.srt).
    Fica separado do download do vídeo: se o site recusar a legenda, o vídeo não se perde.
    Prefere a feita por pessoas; senão, a automática (traduzida: "pt-en", "pt-es"…).
    """
    base = os.path.splitext(video)[0].replace("%", "%%")
    cmd = [YTDLP, "--no-colors", "--encoding", "utf-8", "--ffmpeg-location", m.FFMPEG,
           "--skip-download", "--no-playlist", "--write-subs", "--write-auto-subs",
           "--sub-langs", "pt-BR,pt,pt-[a-z]+", "--convert-subs", "srt",
           "--sleep-subtitles", "2", "-o", base + ".%(ext)s"]
    if deno_instalado():
        cmd += ["--js-runtimes", f"deno:{DENO}"]
    return cmd + ["--", url]


def mensagem_amigavel(erro):
    e = erro.lower()
    casos = [
        ("unsupported url", "Esse link não é de um site suportado (ou não é link de vídeo)."),
        ("is not a valid url", "Esse texto não parece ser um link válido."),
        ("private video", "Esse vídeo é privado."),
        ("video unavailable", "Esse vídeo não está disponível (removido ou bloqueado)."),
        ("is unavailable", "Esse vídeo não está disponível (removido, bloqueado ou link "
                           "errado)."),
        ("http error 404", "Página não encontrada. Confira se o link está certo."),
        ("sign in to confirm your age", "O site pede login para confirmar a idade; "
                                        "não dá para baixar esse vídeo sem conta."),
        ("sign in to confirm", "O YouTube pediu verificação. Tente de novo mais tarde ou "
                               "atualize o yt-dlp."),
        ("members-only", "Vídeo exclusivo para membros do canal."),
        ("live event will begin", "Essa transmissão ao vivo ainda não começou."),
        ("http error 403", "O site recusou o download. Normalmente atualizar o yt-dlp resolve."),
        ("http error 429", "Muitos downloads seguidos; o site pediu uma pausa. Tente mais tarde."),
        ("getaddrinfo failed", "Sem conexão com a internet."),
        ("timed out", "A conexão demorou demais. Verifique a internet."),
        ("requested format is not available", "Esse vídeo não tem a qualidade escolhida. "
                                              "Tente outra qualidade."),
    ]
    for chave, texto in casos:
        if chave in e:
            return texto
    return None

# ---------------------------------------------------------------------------
# Execução
# ---------------------------------------------------------------------------

class Download:
    """Roda o yt-dlp e informa progresso. Arquivos temporários ficam numa pasta própria."""

    def __init__(self, url, op, ao_progredir=None, ao_titulo=None):
        self.url, self.op = url, op
        self.ao_progredir, self.ao_titulo = ao_progredir, ao_titulo
        self.processo = None
        self.cancelado = False
        self.arquivos = []
        self.urls = {}
        self.sem_legenda = []
        self.pasta_temp = os.path.abspath(os.path.join(PASTA_TEMP, uuid.uuid4().hex[:10]))

    def rodar(self):
        """Retorna (sucesso, mensagem_de_erro)."""
        if not instalado():
            return False, "O componente yt-dlp não está instalado."
        os.makedirs(self.op["pasta"], exist_ok=True)
        os.makedirs(self.pasta_temp, exist_ok=True)
        ambiente = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        try:
            self.processo = subprocess.Popen(
                comando(self.url, self.op, self.pasta_temp), stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                errors="replace", creationflags=m.SEM_JANELA, env=ambiente)
        except OSError as e:
            shutil.rmtree(self.pasta_temp, ignore_errors=True)
            if getattr(e, "winerror", None) == 225:
                return False, ("O antivírus bloqueou o yt-dlp. Isso costuma ser alarme falso; "
                               "libere o arquivo no antivírus ou reinstale o componente.")
            return False, str(e)

        erros = []
        leitor = threading.Thread(target=lambda: erros.extend(self.processo.stderr), daemon=True)
        leitor.start()
        item, total = 1, 1
        for linha in self.processo.stdout:
            linha = linha.rstrip("\n")
            if linha.startswith("ITEM "):
                pos, _, titulo = linha[5:].partition("|")
                a, _, b = pos.partition("/")
                if a.isdigit() and b.isdigit():
                    item, total = int(a), max(int(b), 1)
                if self.ao_titulo:
                    self.ao_titulo(titulo, item, total)
            elif linha.startswith("ARQUIVO "):
                url, _, caminho = linha[8:].strip().rpartition("|")
                self.arquivos.append(caminho)
                self.urls[caminho] = url or self.url
            elif linha.startswith("PROG ") and self.ao_progredir:
                pct, _, resto = linha[5:].partition("|")
                velocidade = resto.split("|")[0].strip()
                try:
                    p = float(pct.strip().rstrip("%"))
                except ValueError:
                    continue
                # Em playlists, o progresso considera todos os itens.
                geral = ((item - 1) + p / 100) / total * 100
                self.ao_progredir(min(geral, 99.5), velocidade)
        self.processo.wait()
        leitor.join(timeout=2)
        shutil.rmtree(self.pasta_temp, ignore_errors=True)

        if self.cancelado:
            return False, "Cancelado"
        texto_erro = "".join(l for l in erros if "ERROR" in l or "error" in l.lower()[:20])
        if self.processo.returncode != 0 and not self.arquivos:
            bruto = texto_erro.strip() or "".join(erros[-10:]).strip() or \
                f"código {self.processo.returncode}"
            amigavel = mensagem_amigavel(bruto)
            return False, (amigavel + "\n\nDetalhes técnicos:\n" + bruto) if amigavel else bruto
        aviso = ""
        if self.processo.returncode != 0:      # playlist com alguns itens que falharam
            aviso = "Alguns itens não puderam ser baixados:\n" + texto_erro.strip()
        if self.op.get("legenda") and self.op["modo"] == "video":
            aviso = "\n".join(x for x in (aviso, self._legendas()) if x)
            if self.cancelado:
                return False, "Cancelado"
        return True, aviso

    def _legendas(self):
        """Baixa as legendas e, se pedido, coloca como faixa dentro do vídeo."""
        limitado = 0
        for video in list(self.arquivos):
            if self.cancelado or not os.path.isfile(video):
                continue
            if self.ao_progredir:
                self.ao_progredir(99.5, "legenda…")
            for tentativa in range(2):
                try:
                    r = subprocess.run(comando_legenda(self.urls.get(video, self.url), video),
                                       capture_output=True, text=True, encoding="utf-8",
                                       errors="replace", creationflags=m.SEM_JANELA, timeout=180,
                                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
                    saida = r.stderr
                except Exception as e:
                    saida = str(e)
                if m.legendas_do_video(video) or "429" not in saida:
                    break
                time.sleep(5)
            legendas = m.legendas_do_video(video)
            if not legendas:
                self.sem_legenda.append(video)
                limitado += "429" in saida
                continue
            if not self.op.get("legenda_gravar"):
                m.embutir_legendas(video, legendas)
        if not self.sem_legenda:
            return ""
        if limitado:
            return "O YouTube não deixou baixar a legenda agora (muitos pedidos). O vídeo foi " \
                   "baixado sem legenda; tente de novo mais tarde."
        return "Este vídeo não tem legenda em português." if len(self.arquivos) == 1 else \
            f"{len(self.sem_legenda)} vídeo(s) não têm legenda em português."

    def cancelar(self):
        self.cancelado = True
        if self.processo and self.processo.poll() is None:
            # encerra o yt-dlp e o FFmpeg que ele abriu
            subprocess.run(["taskkill", "/PID", str(self.processo.pid), "/T", "/F"],
                           capture_output=True, creationflags=m.SEM_JANELA)
