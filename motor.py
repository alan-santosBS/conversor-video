"""
Motor de conversão: formatos, montagem dos comandos do FFmpeg e execução.
Não tem nada de interface aqui, para poder ser testado sozinho.
"""

import ctypes
import os
import re
import shutil
import subprocess
import sys
import threading

# ---------------------------------------------------------------------------
# FFmpeg
# ---------------------------------------------------------------------------

def pasta_recursos():
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def encontrar_ffmpeg():
    for c in (os.path.join(pasta_recursos(), "ffmpeg.exe"),
              os.path.join(os.path.dirname(sys.executable), "ffmpeg.exe")):
        if os.path.isfile(c):
            return c
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


FFMPEG = encontrar_ffmpeg()
SEM_JANELA = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

# ---------------------------------------------------------------------------
# Catálogo de formatos
# ---------------------------------------------------------------------------
# Marcadores trocados conforme a qualidade: {crf} {crf265} {crf_vp9} {q} {abr} {qimg}

H264 = ["-c:v", "libx264", "-preset", "medium", "-crf", "{crf}",
        "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p"]
AAC = ["-c:a", "aac", "-b:a", "192k", "-ac", "2"]

FORMATOS = {
    # ------------------------------------------------------------- vídeo
    "MP4": dict(grupo="Vídeo", ext=".mp4", dica="TV, celular, PC", cor="#3ecf8e",
                gpu_codec="h264", faixa_legenda="mov_text",
                video=H264, audio=AAC, extra=["-movflags", "+faststart"]),
    "AVI": dict(grupo="Vídeo", ext=".avi", dica="DVD / TV antiga", cor="#4f8cff",
                video=["-c:v", "mpeg4", "-vtag", "XVID", "-q:v", "{q}", "-pix_fmt", "yuv420p"],
                audio=["-c:a", "libmp3lame", "-b:a", "192k", "-ac", "2"]),
    "MKV": dict(grupo="Vídeo", ext=".mkv", dica="PC / TV moderna", cor="#a78bfa",
                gpu_codec="h264", faixa_legenda="srt",
                video=H264, audio=AAC),
    "MP4 H.265": dict(grupo="Vídeo", ext=".mp4", dica="Arquivo menor", cor="#22d3ee",
                      gpu_codec="hevc", faixa_legenda="mov_text",
                      video=["-c:v", "libx265", "-preset", "medium", "-crf", "{crf265}",
                             "-tag:v", "hvc1", "-pix_fmt", "yuv420p", "-x265-params", "log-level=error"],
                      audio=AAC, extra=["-movflags", "+faststart"]),
    "MOV": dict(grupo="Vídeo", ext=".mov", dica="iPhone / Mac", cor="#94a3b8",
                gpu_codec="h264", faixa_legenda="mov_text",
                video=H264, audio=AAC, extra=["-movflags", "+faststart"]),
    "WMV": dict(grupo="Vídeo", ext=".wmv", dica="Windows antigo", cor="#2dd4bf",
                video=["-c:v", "wmv2", "-q:v", "{q}", "-pix_fmt", "yuv420p"],
                audio=["-c:a", "wmav2", "-b:a", "192k", "-ac", "2"]),
    "WEBM": dict(grupo="Vídeo", ext=".webm", dica="Navegador (lento)", cor="#fb923c",
                 faixa_legenda="webvtt",
                 video=["-c:v", "libvpx-vp9", "-crf", "{crf_vp9}", "-b:v", "0", "-row-mt", "1",
                        "-deadline", "good", "-cpu-used", "4", "-pix_fmt", "yuv420p"],
                 audio=["-c:a", "libopus", "-b:a", "160k"]),
    "3GP": dict(grupo="Vídeo", ext=".3gp", dica="Celular antigo", cor="#d6a77a", altura_max=288,
                faixa_legenda="mov_text",
                video=["-c:v", "libx264", "-preset", "medium", "-crf", "{crf}", "-profile:v",
                       "baseline", "-level", "3.0", "-pix_fmt", "yuv420p"],
                audio=["-c:a", "aac", "-b:a", "96k", "-ac", "1", "-ar", "22050"]),
    "GIF": dict(grupo="Vídeo", ext=".gif", dica="Animação", cor="#f472b6", gif=True,
                altura_padrao=360),
    # ------------------------------------------------------------- áudio
    "MP3": dict(grupo="Áudio", ext=".mp3", dica="Música", cor="#f87171", so_audio=True,
                audio=["-c:a", "libmp3lame", "-b:a", "{abr}"]),
    "M4A": dict(grupo="Áudio", ext=".m4a", dica="iPhone / AAC", cor="#e879f9", so_audio=True,
                audio=["-c:a", "aac", "-b:a", "{abr}"]),
    "WAV": dict(grupo="Áudio", ext=".wav", dica="Sem compressão", cor="#c4a484", so_audio=True,
                audio=["-c:a", "pcm_s16le"]),
    "FLAC": dict(grupo="Áudio", ext=".flac", dica="Sem perdas", cor="#fbbf24", so_audio=True,
                 audio=["-c:a", "flac"]),
    "OGG": dict(grupo="Áudio", ext=".ogg", dica="Vorbis", cor="#60a5fa", so_audio=True,
                audio=["-c:a", "libvorbis", "-b:a", "{abr}"]),
    "WMA": dict(grupo="Áudio", ext=".wma", dica="Windows Media", cor="#34d399", so_audio=True,
                audio=["-c:a", "wmav2", "-b:a", "{abr}"]),
    # ------------------------------------------------------------- imagem
    "JPG": dict(grupo="Imagem", ext=".jpg", dica="Foto", cor="#fca5a5", imagem=True,
                video=["-c:v", "mjpeg", "-q:v", "{qimg}", "-pix_fmt", "yuvj420p"]),
    "PNG": dict(grupo="Imagem", ext=".png", dica="Sem perdas", cor="#93c5fd", imagem=True,
                video=["-c:v", "png"]),
    "WEBP": dict(grupo="Imagem", ext=".webp", dica="Web", cor="#86efac", imagem=True,
                 video=["-c:v", "libwebp", "-quality", "{qwebp}"]),
    "BMP": dict(grupo="Imagem", ext=".bmp", dica="Bitmap", cor="#cbd5e1", imagem=True,
                video=["-c:v", "bmp", "-pix_fmt", "bgr24"]),
    "ICO": dict(grupo="Imagem", ext=".ico", dica="Ícone (256px)", cor="#fde68a", imagem=True,
                icone=True, video=["-c:v", "png", "-pix_fmt", "rgba"]),
    "TIFF": dict(grupo="Imagem", ext=".tiff", dica="Impressão", cor="#d8b4fe", imagem=True,
                 video=["-c:v", "tiff"]),
}

GRUPOS = ("Vídeo", "Áudio", "Imagem")

QUALIDADES = {
    "Alta": dict(crf=19, crf265=22, crf_vp9=28, q=3, abr="320k", qimg=2, qwebp=95),
    "Média": dict(crf=23, crf265=27, crf_vp9=33, q=5, abr="192k", qimg=4, qwebp=85),
    "Baixa": dict(crf=28, crf265=31, crf_vp9=40, q=8, abr="128k", qimg=8, qwebp=70),
}

RESOLUCOES = {"Original": None, "2160p (4K)": 2160, "1080p (Full HD)": 1080,
              "720p (HD)": 720, "480p (DVD)": 480, "360p": 360, "240p": 240}

ROTACOES = {"Não girar": None, "90° horário": "transpose=1", "90° anti-horário": "transpose=2",
            "180°": "hflip,vflip", "Espelhar": "hflip"}

EXT_VIDEO = ("mp4 mkv avi mov wmv flv webm m4v mpg mpeg 3gp ts mts m2ts vob ogv divx rmvb "
             "asf f4v gif").split()
EXT_AUDIO = "mp3 m4a wav aac ogg flac wma opus amr aiff ac3".split()
EXT_IMAGEM = "jpg jpeg png webp bmp ico tif tiff heic avif".split()


VELOCIDADES = {
    "Normal (1x)": 1.0,
    "0,25x (bem lenta)": 0.25,
    "0,5x (câmera lenta)": 0.5,
    "0,75x": 0.75,
    "1,25x": 1.25,
    "1,5x": 1.5,
    "2x (rápido)": 2.0,
    "3x": 3.0,
    "4x": 4.0,
}


def opcoes_padrao():
    return dict(qualidade="Média", resolucao="Original", inicio="", fim="", girar="Não girar",
                volume=100, sem_audio=False, tamanho_mb=0, velocidade="Normal (1x)",
                atraso_som=0)


def fator_velocidade(op):
    return VELOCIDADES.get(op.get("velocidade"), 1.0)

# ---------------------------------------------------------------------------
# Informações do arquivo
# ---------------------------------------------------------------------------

def tempo_para_seg(texto):
    """'1:02:03.5', '02:03', '93' -> segundos. Vazio -> None."""
    texto = (texto or "").strip().replace(",", ".")
    if not texto:
        return None
    partes = texto.split(":")
    if len(partes) > 3:
        raise ValueError(texto)
    seg = 0.0
    for p in partes:
        seg = seg * 60 + float(p)
    return seg


def seg_para_tempo(s):
    s = int(round(s or 0))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def analisar(arquivo):
    """Lê informações básicas do arquivo usando 'ffmpeg -i'."""
    info = dict(duracao=None, largura=None, altura=None, video=None, audio=None,
                bitrate=None, texto="")
    try:
        r = subprocess.run([FFMPEG, "-hide_banner", "-i", arquivo], capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           creationflags=SEM_JANELA, timeout=30)
    except Exception as e:
        info["texto"] = str(e)
        return info
    txt = r.stderr
    info["texto"] = txt
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", txt)
    if m:
        h, mi, s = m.groups()
        info["duracao"] = int(h) * 3600 + int(mi) * 60 + float(s)
    m = re.search(r"bitrate:\s*(\d+)\s*kb/s", txt)
    if m:
        info["bitrate"] = int(m.group(1))
    for linha in txt.splitlines():
        if "Stream #" not in linha:
            continue
        if "Video:" in linha and info["video"] is None and "attached pic" not in linha:
            info["video"] = linha.split("Video:", 1)[1].split(",")[0].strip()
            m = re.search(r",\s*(\d{2,5})x(\d{2,5})", linha)
            if m:
                info["largura"], info["altura"] = int(m.group(1)), int(m.group(2))
        elif "Audio:" in linha and info["audio"] is None:
            info["audio"] = linha.split("Audio:", 1)[1].split(",")[0].strip()
        elif "Subtitle:" in linha:
            info["legendas"] = info.get("legendas", 0) + 1
    return info


def resumo_info(arquivo):
    i = analisar(arquivo)
    linhas = [f"Arquivo: {os.path.basename(arquivo)}"]
    try:
        linhas.append(f"Tamanho: {tamanho_legivel(os.path.getsize(arquivo))}")
    except OSError:
        pass
    if i["duracao"]:
        linhas.append(f"Duração: {seg_para_tempo(i['duracao'])}")
    if i["video"]:
        res = f" — {i['largura']}x{i['altura']}" if i["largura"] else ""
        linhas.append(f"Vídeo: {i['video']}{res}")
    if i["audio"]:
        linhas.append(f"Áudio: {i['audio']}")
    if i["bitrate"]:
        linhas.append(f"Taxa total: {i['bitrate']} kb/s")
    detalhes = "\n".join(l.strip() for l in i["texto"].splitlines()
                         if l.strip().startswith(("Stream #", "Duration:")))
    return "\n".join(linhas), detalhes


def tamanho_legivel(n):
    for unidade in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unidade}" if unidade == "B" else f"{n:.1f} {unidade}"
        n /= 1024
    return f"{n:.1f} TB"

# ---------------------------------------------------------------------------
# Montagem dos comandos
# ---------------------------------------------------------------------------

def _trocar_qualidade(args, q):
    return [a.format(**q) for a in args]


def _sem_controle_qualidade(args):
    """Remove -crf/-q:v/-quality/-b:v (para usar taxa fixa no modo 'tamanho máximo')."""
    saida, pular = [], False
    for a in args:
        if pular:
            pular = False
            continue
        if a in ("-crf", "-q:v", "-b:v"):
            pular = True
            continue
        saida.append(a)
    return saida


def _filtro_escala(altura, altura_max=None):
    if altura_max:
        altura = min(altura or altura_max, altura_max)
    if altura:
        return f"scale=-2:'trunc(min({altura},ih)/2)*2'"     # reduz, nunca aumenta
    return "scale=trunc(iw/2)*2:trunc(ih/2)*2"                # largura/altura pares

# ---------------------------------------------------------------------------
# Placa de vídeo (aceleração por hardware)
# ---------------------------------------------------------------------------

GPUS = {        # ordem de preferência
    "nvenc": "NVIDIA",
    "qsv": "Intel",
    "amf": "AMD",
    "mf": "placa de vídeo via Windows",
}

# taxa (kbps) para 1080p; é ajustada pela resolução de saída
TAXA_1080 = {"Alta": 10000, "Média": 6000, "Baixa": 3500}


def _taxa_gpu(qualidade, altura, codec):
    kbps = TAXA_1080.get(qualidade, 6000) * ((altura or 1080) / 1080) ** 1.6
    if codec == "hevc":
        kbps *= 0.65
    return max(int(kbps), 600)


def args_gpu(nome, codec, qualidade, altura, kbps=None):
    """Argumentos do codificador por hardware. kbps = taxa fixa (modo 'tamanho máximo')."""
    crf = QUALIDADES[qualidade]["crf" if codec == "h264" else "crf265"]
    enc = f"{codec}_{nome}"
    if nome == "nvenc":
        a = ["-c:v", enc, "-preset", "p5", "-pix_fmt", "yuv420p"]
        a += ["-rc", "vbr", "-b:v", f"{kbps}k", "-maxrate", f"{int(kbps * 1.3)}k"] if kbps else \
             ["-rc", "vbr", "-cq", str(crf), "-b:v", "0"]
    elif nome == "qsv":
        a = ["-c:v", enc, "-preset", "medium", "-pix_fmt", "nv12"]
        a += ["-b:v", f"{kbps}k", "-maxrate", f"{int(kbps * 1.3)}k"] if kbps else \
             ["-global_quality", str(crf)]
    elif nome == "amf":
        a = ["-c:v", enc, "-quality", "balanced", "-pix_fmt", "nv12"]
        a += ["-rc", "vbr_peak", "-b:v", f"{kbps}k", "-maxrate", f"{int(kbps * 1.3)}k"] if kbps \
            else ["-rc", "cqp", "-qp_i", str(crf), "-qp_p", str(crf + 2)]
    else:  # mf: Media Foundation do Windows (usa a placa pelo próprio sistema)
        taxa = kbps or _taxa_gpu(qualidade, altura, codec)
        a = ["-c:v", enc, "-hw_encoding", "1", "-pix_fmt", "nv12", "-b:v", f"{taxa}k"]
    if codec == "hevc":
        a += ["-tag:v", "hvc1"]
    return a


def detectar_gpu():
    """Testa de verdade cada codificador (ter a placa não basta: o driver precisa aceitar)."""
    if not FFMPEG:
        return None
    for nome in GPUS:
        cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
               "testsrc2=size=640x360:rate=30:duration=0.4"] + \
            args_gpu(nome, "h264", "Média", 360) + ["-f", "null", "-"]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=20, creationflags=SEM_JANELA)
            if r.returncode == 0:
                return nome
        except Exception:
            pass
    return None

# ---------------------------------------------------------------------------
# Legendas e volume
# ---------------------------------------------------------------------------

EXT_LEGENDA = (".srt", ".ass", ".ssa", ".vtt")
NORMALIZAR = "loudnorm=I=-16:TP=-1.5:LRA=11"


def achar_legenda(video):
    """Procura uma legenda com o mesmo nome do vídeo (ex.: filme.srt, filme.pt-BR.srt)."""
    pasta = os.path.dirname(video) or "."
    base = os.path.splitext(os.path.basename(video))[0].lower()
    candidatos = []
    try:
        for nome in os.listdir(pasta):
            n = nome.lower()
            if n.endswith(EXT_LEGENDA) and (n.startswith(base + ".") and
                                            os.path.splitext(n)[0].startswith(base)):
                candidatos.append(nome)
    except OSError:
        return None
    if not candidatos:
        return None
    # prefere português, depois o nome mais curto (filme.srt)
    candidatos.sort(key=lambda n: (".pt" not in n.lower(), len(n)))
    return os.path.join(pasta, candidatos[0])


def legendas_do_video(video):
    """Todas as legendas com o mesmo nome do vídeo (ex.: as que o download deixou)."""
    pasta = os.path.dirname(video) or "."
    base = os.path.splitext(os.path.basename(video))[0].lower()
    try:
        return [os.path.join(pasta, n) for n in os.listdir(pasta)
                if n.lower().endswith(EXT_LEGENDA) and n.lower().startswith(base + ".")]
    except OSError:
        return []


def embutir_legendas(video, legendas):
    """Coloca as legendas como faixa (liga/desliga) sem reconverter o vídeo; apaga os .srt."""
    ext = os.path.splitext(video)[1].lower()
    codec = {".mp4": "mov_text", ".mov": "mov_text", ".mkv": "srt", ".webm": "webvtt"}.get(ext)
    if not codec:
        return False
    temp = os.path.splitext(video)[0] + ".legendando" + ext
    cmd = [FFMPEG, "-hide_banner", "-y", "-loglevel", "error", "-i", video]
    for leg in legendas:
        cmd += ["-sub_charenc", "UTF-8", "-i", leg]
    cmd += ["-map", "0"]
    for n, leg in enumerate(legendas, 1):
        cmd += ["-map", f"{n}:s:0", f"-metadata:s:s:{n - 1}", "language=por"]
    cmd += ["-c", "copy", "-c:s", codec, "-disposition:s:0", "default", temp]
    try:
        ok = subprocess.run(cmd, capture_output=True, creationflags=SEM_JANELA,
                            timeout=600).returncode == 0
        if ok:
            os.replace(temp, video)
            for leg in legendas:
                apagar(leg)
        return ok
    except Exception:
        return False
    finally:
        apagar(temp)


def preparar_legenda(arquivo, pasta_temp):
    """Copia a legenda para uma pasta temporária, em UTF-8 e com nome simples
    (o filtro de legendas do FFmpeg se confunde com acentos e ':' no caminho do Windows)."""
    ext = os.path.splitext(arquivo)[1].lower()
    os.makedirs(pasta_temp, exist_ok=True)
    destino = os.path.join(pasta_temp, "legenda" + ext)
    with open(arquivo, "rb") as f:
        dados = f.read()
    for cod in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texto = dados.decode(cod)
            break
        except UnicodeDecodeError:
            continue
    with open(destino, "w", encoding="utf-8", newline="") as f:
        f.write(texto)
    return destino


def deslocar_legenda(arquivo, segundos, fator=1.0):
    """Cria uma cópia da legenda adiantada em 'segundos' (para vídeos cortados) e
    ajustada à velocidade (fator 2 = vídeo 2x mais rápido).
    Falas que terminam antes do corte são removidas."""
    with open(arquivo, encoding="utf-8") as f:
        texto = f.read()
    ass = arquivo.lower().endswith((".ass", ".ssa"))
    padrao = r"(\d+):(\d{2}):(\d{2})[.,](\d{2,3})"

    def novo(mt):
        h, mi, se, fr = mt.groups()
        t = int(h) * 3600 + int(mi) * 60 + int(se) + int(fr) / (10 ** len(fr)) - segundos
        t = max(t, 0) / fator
        h, resto = divmod(t, 3600)
        mi, se = divmod(resto, 60)
        if ass:
            return f"{int(h)}:{int(mi):02d}:{se:05.2f}"
        sep = "," if "," in mt.group(0) else "."
        return f"{int(h):02d}:{int(mi):02d}:{int(se):02d}{sep}{int(round((se % 1) * 1000)) % 1000:03d}"

    if ass:
        linhas = []
        for linha in texto.splitlines(keepends=True):
            if linha.startswith("Dialogue:"):
                partes = linha.split(",", 3)
                partes[1] = re.sub(padrao, novo, partes[1])
                partes[2] = re.sub(padrao, novo, partes[2])
                if partes[2].strip() in ("0:00:00.00",):
                    continue
                linha = ",".join(partes)
            linhas.append(linha)
        texto = "".join(linhas)
    else:
        blocos = re.split(r"\n\s*\n", texto.replace("\r\n", "\n"))
        saida = []
        for bloco in blocos:
            mt = re.search(padrao + r"\s*-->\s*" + padrao, bloco)
            if mt:
                bloco = re.sub(padrao, novo, bloco)
                if re.search(r"-->\s*00:00:00[.,]000", bloco):
                    continue                        # fala inteira antes do corte
            saida.append(bloco)
        texto = "\n\n".join(saida)
    base, ext = os.path.splitext(arquivo)
    destino = base + "_cortada" + ext
    with open(destino, "w", encoding="utf-8") as f:
        f.write(texto)
    return destino


def _atempo(fator):
    """O filtro atempo aceita de 0,5 a 2 por vez: encadeia para valores maiores/menores."""
    partes = []
    while fator > 2.0:
        partes.append("atempo=2.0")
        fator /= 2.0
    while fator < 0.5:
        partes.append("atempo=0.5")
        fator /= 0.5
    if abs(fator - 1.0) > 1e-6:
        partes.append(f"atempo={fator:.4f}")
    return partes


def _filtros_audio(op):
    filtros, extra = [], []
    atraso = float(op.get("atraso_som") or 0)
    if atraso > 0:          # som chega cedo demais: atrasa
        filtros.append(f"adelay={int(atraso * 1000)}:all=1")
    elif atraso < 0:        # som chega atrasado: adianta (corta o começo do som)
        filtros += [f"atrim=start={-atraso:.3f}", "asetpts=PTS-STARTPTS"]
    filtros += _atempo(fator_velocidade(op))
    if op.get("normalizar"):
        filtros.append(NORMALIZAR)
        extra = ["-ar", "48000"]
    else:
        volume = op.get("volume", 100)
        if volume != 100:
            filtros.append(f"volume={volume / 100:.2f}")
    return (["-af", ",".join(filtros)] if filtros else []) + extra

# ---------------------------------------------------------------------------
# Comandos
# ---------------------------------------------------------------------------

def comando_converter(entrada, saida, formato, op, info=None):
    """
    Retorna (comando, duração_esperada_em_segundos).
    Chaves especiais de op:
      gpu: 'nvenc'/'qsv'/'amf'/'mf' para usar a placa de vídeo (só formatos H.264/H.265)
      legenda_local: legenda já preparada com preparar_legenda()
      legenda_modo: 'gravar' (na imagem) ou 'faixa' (liga/desliga no aparelho)
      normalizar: deixa o volume num nível padrão
      dvd / desentrelacar: entrada vinda de DVD (VOB)
    Se legenda_modo == 'gravar', o comando deve rodar com cwd = pasta da legenda.
    """
    fmt = FORMATOS[formato]
    q = QUALIDADES[op.get("qualidade", "Média")]
    info = info or analisar(entrada)
    inicio = tempo_para_seg(op.get("inicio"))
    fim = tempo_para_seg(op.get("fim"))
    duracao = info["duracao"]
    if fim is not None and inicio is not None and fim <= inicio:
        raise ValueError("O fim do corte precisa ser depois do início.")
    if fmt.get("so_audio") and not info["audio"]:
        raise ValueError("Este arquivo não tem som, então não dá para gerar um áudio dele.")
    if not fmt.get("so_audio") and not info["video"]:
        raise ValueError("Este arquivo não tem imagem (parece ser só áudio).\n"
                         "Escolha um formato da aba Áudio.")
    if duracao is not None:
        duracao = (min(fim, duracao) if fim else duracao) - (inicio or 0)
    elif fim:
        duracao = fim - (inicio or 0)
    fator = fator_velocidade(op)
    if duracao and not fmt.get("imagem"):
        duracao /= fator                     # mais rápido = arquivo final mais curto
    acelerar = [f"setpts=PTS/{fator:g}"] if fator != 1.0 else []

    cmd = [FFMPEG, "-hide_banner", "-y"]
    if op.get("dvd"):
        cmd += ["-fflags", "+genpts"]
    if inicio:
        cmd += ["-ss", str(inicio)]
    cmd += ["-i", entrada]

    legenda = op.get("legenda_local")
    modo_leg = op.get("legenda_modo", "gravar")
    if legenda and not fmt.get("faixa_legenda"):
        modo_leg = "gravar"                # AVI, WMV, GIF… não têm faixa de legenda
    if legenda and modo_leg == "faixa" and not (fmt.get("so_audio") or fmt.get("imagem")):
        cmd += ["-i", deslocar_legenda(legenda, inicio or 0, fator)
                if inicio or fator != 1.0 else legenda]
    if fim:   # -t vale para o arquivo final: com outra velocidade, a duração muda
        cmd += ["-t", f"{(fim - (inicio or 0)) / (1.0 if fmt.get('imagem') else fator):.3f}"]

    altura = RESOLUCOES.get(op.get("resolucao"))
    girar = ROTACOES.get(op.get("girar"))
    filtro_audio = _filtros_audio(op)

    def filtro_legenda():
        if not (legenda and modo_leg == "gravar"):
            return []
        estilo = "force_style='Fontname=Arial,FontSize=22,Outline=2,Shadow=1'"
        nome = os.path.basename(legenda)
        if inicio:   # depois de cortar, o tempo recomeça em 0: compensa para a legenda
            return [f"setpts=PTS+{inicio}/TB", f"subtitles={nome}:{estilo}", "setpts=PTS-STARTPTS"]
        return [f"subtitles={nome}:{estilo}"]

    # ---------------- imagem ----------------
    if fmt.get("imagem"):
        filtros = [f for f in (girar,) if f]
        if fmt.get("icone"):
            filtros.append("scale='min(256,iw)':'min(256,ih)':force_original_aspect_ratio=decrease")
        elif altura:
            filtros.append(f"scale=-2:'min({altura},ih)'")
        cmd += ["-map", "0:v:0", "-frames:v", "1", "-update", "1"]
        if filtros:
            cmd += ["-vf", ",".join(filtros)]
        cmd += _trocar_qualidade(fmt["video"], q)
        return cmd + [saida], None

    # ---------------- áudio ----------------
    if fmt.get("so_audio"):
        cmd += ["-map", "0:a:0", "-vn"] + filtro_audio
        cmd += _trocar_qualidade(fmt["audio"], q)
        return cmd + ["-progress", "pipe:1", "-nostats", saida], duracao

    # ---------------- GIF ----------------
    if fmt.get("gif"):
        alt = altura or fmt["altura_padrao"]
        pre = [f for f in (girar,) if f] + filtro_legenda() + acelerar
        pre += ["fps=12", f"scale=-2:'min({alt},ih)':flags=lanczos"]
        grafo = "[0:v:0]" + ",".join(pre) + ",split[a][b];[a]palettegen=stats_mode=diff[p];" \
                                            "[b][p]paletteuse=dither=bayer:bayer_scale=5[gif]"
        cmd += ["-filter_complex", grafo, "-map", "[gif]", "-loop", "0"]
        return cmd + ["-progress", "pipe:1", "-nostats", saida], duracao

    # ---------------- vídeo ----------------
    cmd += ["-map", "0:v:0"]
    if not op.get("sem_audio"):
        cmd += ["-map", "0:a:0?"]
    if legenda and modo_leg == "faixa":
        cmd += ["-map", "1:s:0", "-c:s", fmt["faixa_legenda"],
                "-metadata:s:s:0", "language=por", "-disposition:s:0", "default"]
    filtros = ["yadif"] if op.get("desentrelacar") else []
    filtros += [f for f in (girar,) if f]
    filtros += [_filtro_escala(altura, fmt.get("altura_max")), "setsar=1"]
    filtros += filtro_legenda() + acelerar
    cmd += ["-vf", ",".join(filtros)]

    # altura final (para calcular a taxa da placa de vídeo)
    deitado = girar in ("transpose=1", "transpose=2")
    altura_origem = info.get("largura") if deitado else info.get("altura")
    limite = min([x for x in (altura, fmt.get("altura_max"), altura_origem) if x], default=None)

    tamanho = float(op.get("tamanho_mb") or 0)
    kbps = None
    if tamanho > 0 and duracao:
        # taxa de bits para caber no tamanho pedido (com 4% de folga)
        audio_kbps = 0 if op.get("sem_audio") else 128
        kbps = int(tamanho * 8192 * 0.96 / duracao) - audio_kbps
        if kbps < 100:
            raise ValueError(f"{tamanho:g} MB é pouco para {seg_para_tempo(duracao)} de vídeo. "
                             "Escolha um tamanho maior ou corte o vídeo.")
        audio = [a if a not in ("192k", "160k") else "128k" for a in fmt["audio"]]
    else:
        audio = fmt["audio"]

    if op.get("gpu") and fmt.get("gpu_codec"):
        video = args_gpu(op["gpu"], fmt["gpu_codec"], op.get("qualidade", "Média"), limite, kbps)
    else:
        video = _trocar_qualidade(fmt["video"], q)
        if kbps:
            video = _sem_controle_qualidade(video) + [
                "-b:v", f"{kbps}k", "-maxrate", f"{int(kbps * 1.3)}k", "-bufsize", f"{kbps * 2}k"]
    cmd += video
    if op.get("sem_audio"):
        cmd += ["-an"]
    else:
        cmd += filtro_audio + audio
        if float(op.get("atraso_som") or 0) > 0:
            cmd += ["-shortest"]          # o som atrasado não passa do fim da imagem
    cmd += fmt.get("extra", [])
    return cmd + ["-progress", "pipe:1", "-nostats", saida], duracao


def comando_juntar(entradas, saida, formato, op):
    """Junta vários vídeos (ou áudios) em um só, nesta ordem."""
    fmt = FORMATOS[formato]
    q = QUALIDADES[op.get("qualidade", "Média")]
    infos = [analisar(e) for e in entradas]
    total = sum(i["duracao"] or 0 for i in infos) or None
    so_audio = bool(fmt.get("so_audio"))
    final_audio = f";[aout]{NORMALIZAR},aresample=48000[afinal]" if op.get("normalizar") else ""
    rot_audio = "[afinal]" if final_audio else "[aout]"

    cmd = [FFMPEG, "-hide_banner", "-y"]
    for e in entradas:
        cmd += ["-i", e]

    partes, rotulos = [], []
    if so_audio:
        for n, i in enumerate(infos):
            if not i["audio"]:
                raise ValueError(f"\"{os.path.basename(entradas[n])}\" não tem áudio.")
            partes.append(f"[{n}:a:0]aresample=44100,aformat=channel_layouts=stereo[a{n}]")
            rotulos.append(f"[a{n}]")
        grafo = ";".join(partes) + ";" + "".join(rotulos) + \
            f"concat=n={len(entradas)}:v=0:a=1[aout]" + final_audio
        cmd += ["-filter_complex", grafo, "-map", rot_audio]
        cmd += _trocar_qualidade(fmt["audio"], q)
        return cmd + ["-progress", "pipe:1", "-nostats", saida], total

    # vídeo: todos ficam com o tamanho do primeiro (ou da resolução escolhida)
    base = infos[0]
    if not base["largura"]:
        raise ValueError(f"\"{os.path.basename(entradas[0])}\" não parece ser um vídeo.")
    alt = RESOLUCOES.get(op.get("resolucao")) or base["altura"]
    alt = min(alt, base["altura"])
    larg = int(base["largura"] * alt / base["altura"])
    larg, alt = larg - larg % 2, alt - alt % 2
    for n, i in enumerate(infos):
        if not i["largura"]:
            raise ValueError(f"\"{os.path.basename(entradas[n])}\" não parece ser um vídeo.")
        partes.append(f"[{n}:v:0]scale={larg}:{alt}:force_original_aspect_ratio=decrease,"
                      f"pad={larg}:{alt}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[v{n}]")
        if i["audio"]:
            partes.append(f"[{n}:a:0]aresample=44100,aformat=channel_layouts=stereo[a{n}]")
        else:  # vídeo sem som: gera silêncio do mesmo tamanho
            partes.append(f"anullsrc=r=44100:cl=stereo,atrim=duration={i['duracao'] or 1}[a{n}]")
        rotulos.append(f"[v{n}][a{n}]")
    grafo = ";".join(partes) + ";" + "".join(rotulos) + \
        f"concat=n={len(entradas)}:v=1:a=1[vout][aout]" + final_audio
    cmd += ["-filter_complex", grafo, "-map", "[vout]", "-map", rot_audio]
    if op.get("gpu") and fmt.get("gpu_codec"):
        cmd += args_gpu(op["gpu"], fmt["gpu_codec"], op.get("qualidade", "Média"), alt)
    else:
        cmd += _trocar_qualidade(fmt["video"], q)
    cmd += fmt["audio"] + fmt.get("extra", [])
    return cmd + ["-progress", "pipe:1", "-nostats", saida], total


def comando_cd(saida, formato, op, segundos):
    """Codifica o áudio de uma faixa de CD que chega pela entrada padrão (PCM 16 bits)."""
    fmt = FORMATOS[formato]
    q = QUALIDADES[op.get("qualidade", "Média")]
    cmd = [FFMPEG, "-hide_banner", "-y", "-f", "s16le", "-ar", "44100", "-ac", "2", "-i", "pipe:0"]
    if op.get("normalizar"):
        cmd += ["-af", NORMALIZAR, "-ar", "44100"]
    cmd += _trocar_qualidade(fmt["audio"], q)
    for chave in ("title", "album", "artist", "track"):
        if op.get(chave):
            cmd += ["-metadata", f"{chave}={op[chave]}"]
    return cmd + ["-progress", "pipe:1", "-nostats", saida], segundos

# ---------------------------------------------------------------------------
# Arquivos
# ---------------------------------------------------------------------------

def nome_livre(pasta, base, ext):
    caminho = os.path.join(pasta, base + ext)
    n = 2
    while os.path.exists(caminho):
        caminho = os.path.join(pasta, f"{base} ({n}){ext}")
        n += 1
    return caminho


def mandar_para_lixeira(caminho):
    """Envia um arquivo para a Lixeira do Windows (pode ser recuperado)."""
    if sys.platform != "win32":
        os.remove(caminho)
        return

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", ctypes.c_void_p), ("wFunc", ctypes.c_uint),
                    ("pFrom", ctypes.c_wchar_p), ("pTo", ctypes.c_wchar_p),
                    ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", ctypes.c_int),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", ctypes.c_wchar_p)]

    op = SHFILEOPSTRUCTW(None, 3, os.path.abspath(caminho) + "\0", None,
                         0x4 | 0x10 | 0x40 | 0x400, 0, None, None)
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) != 0:
        raise OSError("não foi possível mandar o original para a Lixeira")


def apagar(caminho):
    try:
        if caminho and os.path.exists(caminho):
            os.remove(caminho)
    except OSError:
        pass

# ---------------------------------------------------------------------------
# Execução
# ---------------------------------------------------------------------------

class Execucao:
    """Roda um comando do FFmpeg e informa o progresso (0-100)."""

    def __init__(self, cmd, duracao, ao_progredir=None, cwd=None, alimentar=None):
        """alimentar(processo): função que escreve na entrada do FFmpeg (usada no CD)."""
        self.cmd, self.duracao, self.ao_progredir = cmd, duracao, ao_progredir
        self.cwd, self.alimentar = cwd, alimentar
        self.processo = None
        self.cancelado = False

    def rodar(self):
        """Retorna (sucesso, mensagem_de_erro)."""
        try:
            self.processo = subprocess.Popen(
                self.cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                stdin=subprocess.PIPE if self.alimentar else subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="replace", creationflags=SEM_JANELA,
                cwd=self.cwd)
        except Exception as e:
            return False, str(e)
        erros = []
        leitor = threading.Thread(target=lambda: erros.extend(self.processo.stderr), daemon=True)
        leitor.start()
        self.erro_entrada = None
        if self.alimentar:
            def escrever():
                try:
                    self.alimentar(self.processo)
                except Exception as e:      # erro de leitura do disco, por exemplo
                    self.erro_entrada = str(e) or e.__class__.__name__
                    self.cancelar_processo()
                finally:
                    try:
                        self.processo.stdin.close()
                    except Exception:
                        pass
            threading.Thread(target=escrever, daemon=True).start()
        velocidade = ""
        for linha in self.processo.stdout:
            if linha.startswith("speed="):
                velocidade = linha.split("=", 1)[1].strip()
            elif linha.startswith("out_time_us=") and self.duracao and self.ao_progredir:
                try:
                    seg = int(linha.split("=", 1)[1]) / 1e6
                except ValueError:
                    continue
                self.ao_progredir(max(0.0, min(100.0, seg / self.duracao * 100)), velocidade)
        self.processo.wait()
        leitor.join(timeout=2)
        if self.cancelado:
            return False, "Cancelado"
        if self.erro_entrada:
            return False, self.erro_entrada
        if self.processo.returncode != 0:
            uteis = [l for l in erros if l.strip()]
            return False, "".join(uteis[-15:]).strip() or f"código {self.processo.returncode}"
        return True, ""

    def cancelar(self):
        self.cancelado = True
        self.cancelar_processo()

    def cancelar_processo(self):
        if self.processo and self.processo.poll() is None:
            try:
                self.processo.kill()
            except Exception:
                pass
