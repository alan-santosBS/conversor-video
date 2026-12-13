"""
Leitura de DVD (vídeo) e de CD de música, para copiar para o computador.

* DVD: só discos SEM proteção contra cópia (DVDs gravados em casa, de festas,
  filmadoras etc.). DVDs comerciais protegidos (CSS) não são suportados: quebrar
  essa proteção é proibido por lei.
* CD de música: lê o áudio direto do disco pelo Windows (DeviceIoControl) e entrega
  ao FFmpeg, que gera MP3/FLAC/etc.
"""

import ctypes
import os
import re
import string
import sys
from ctypes import wintypes

# ---------------------------------------------------------------------------
# Unidades de disco
# ---------------------------------------------------------------------------

DRIVE_CDROM = 5


def unidades_opticas():
    """Lista [(letra, rótulo)] das unidades de CD/DVD."""
    if sys.platform != "win32":
        return []
    k32 = ctypes.windll.kernel32
    mascara = k32.GetLogicalDrives()
    unidades = []
    for i, letra in enumerate(string.ascii_uppercase):
        if not mascara & (1 << i):
            continue
        raiz = f"{letra}:\\"
        if k32.GetDriveTypeW(raiz) != DRIVE_CDROM:
            continue
        nome = ctypes.create_unicode_buffer(261)
        ok = k32.GetVolumeInformationW(raiz, nome, 261, None, None, None, None, 0)
        unidades.append((letra, nome.value if ok else ""))
    return unidades

# ---------------------------------------------------------------------------
# DVD
# ---------------------------------------------------------------------------

class DVDProtegido(Exception):
    pass


def achar_video_ts(raiz):
    for c in (os.path.join(raiz, "VIDEO_TS"), raiz):
        if os.path.isdir(c) and any(n.upper().endswith(".VOB") for n in os.listdir(c)):
            return c
    return None


def titulos_dvd(raiz):
    """
    Retorna [{numero, vobs, tamanho}] em ordem de tamanho (o maior costuma ser o filme).
    Os arquivos VTS_XX_0.VOB são menus e ficam de fora.
    """
    pasta = achar_video_ts(raiz)
    if not pasta:
        raise FileNotFoundError("Não encontrei a pasta VIDEO_TS. Isso não parece ser um DVD de "
                                "vídeo.")
    grupos = {}
    for nome in os.listdir(pasta):
        m = re.fullmatch(r"VTS_(\d\d)_(\d)\.VOB", nome.upper())
        if m and m.group(2) != "0":
            grupos.setdefault(int(m.group(1)), []).append((int(m.group(2)),
                                                           os.path.join(pasta, nome)))
    titulos = []
    for numero, partes in grupos.items():
        vobs = [c for _, c in sorted(partes)]
        tamanho = sum(os.path.getsize(v) for v in vobs)
        if tamanho > 1024 * 1024:                       # ignora trechos minúsculos
            titulos.append(dict(numero=numero, vobs=vobs, tamanho=tamanho))
    if not titulos:
        raise FileNotFoundError("O DVD não tem nenhum título de vídeo.")
    titulos.sort(key=lambda t: -t["tamanho"])
    return titulos


def dvd_protegido(vob, limite=4 * 1024 * 1024):
    """
    Verifica a proteção CSS: nos DVDs protegidos, os pacotes de vídeo vêm marcados como
    'embaralhados' (bits PES_scrambling_control). Se o drive recusar a leitura, também
    é sinal de proteção.
    """
    try:
        with open(vob, "rb") as f:
            dados = f.read(limite)
    except OSError:
        return True
    pos = 0
    vistos = 0
    while vistos < 50:
        pos = dados.find(b"\x00\x00\x01\xe0", pos)
        if pos < 0 or pos + 7 >= len(dados):
            break
        bandeiras = dados[pos + 6]
        if bandeiras & 0xC0 == 0x80 and bandeiras & 0x30:      # MPEG-2 PES + embaralhado
            return True
        vistos += 1
        pos += 4
    return False


def entrada_dvd(vobs):
    """Os VOBs de um título formam um vídeo só: o FFmpeg lê tudo em sequência."""
    return "concat:" + "|".join(vobs)


def info_dvd(vobs):
    """Informações do título; a duração é a soma das partes (lida parte por parte)."""
    import motor as m
    info = m.analisar(entrada_dvd(vobs))
    soma = sum(m.analisar(v)["duracao"] or 0 for v in vobs)
    if soma:
        info["duracao"] = soma
    return info

# ---------------------------------------------------------------------------
# CD de música
# ---------------------------------------------------------------------------

IOCTL_CDROM_READ_TOC = 0x00024000
IOCTL_CDROM_RAW_READ = 0x0002403E
CDDA = 2
SETOR_AUDIO = 2352          # bytes por setor de áudio (1/75 de segundo)
SETORES_POR_LEITURA = 20


class TRACK_DATA(ctypes.Structure):
    _fields_ = [("Reserved", ctypes.c_ubyte), ("ControlAdr", ctypes.c_ubyte),
                ("TrackNumber", ctypes.c_ubyte), ("Reserved1", ctypes.c_ubyte),
                ("Address", ctypes.c_ubyte * 4)]


class CDROM_TOC(ctypes.Structure):
    _fields_ = [("Length", ctypes.c_ubyte * 2), ("FirstTrack", ctypes.c_ubyte),
                ("LastTrack", ctypes.c_ubyte), ("TrackData", TRACK_DATA * 100)]


class RAW_READ_INFO(ctypes.Structure):
    _fields_ = [("DiskOffset", ctypes.c_longlong), ("SectorCount", wintypes.ULONG),
                ("TrackMode", ctypes.c_int)]


def _msf_para_lba(endereco):
    return (endereco[1] * 60 + endereco[2]) * 75 + endereco[3] - 150


def faixas_do_toc(toc):
    """Converte o TOC em [{numero, inicio, setores, segundos}] só com faixas de áudio."""
    n = toc.LastTrack - toc.FirstTrack + 1
    entradas = [toc.TrackData[i] for i in range(n + 1)]        # +1 = lead-out
    faixas = []
    for i in range(n):
        atual, prox = entradas[i], entradas[i + 1]
        controle = atual.ControlAdr & 0x0F
        if controle & 0x04:                                   # faixa de dados, não de áudio
            continue
        inicio = _msf_para_lba(atual.Address)
        fim = _msf_para_lba(prox.Address)
        if prox.ControlAdr & 0x04 and i + 1 == n - 1 and fim - 11400 > inicio:
            fim -= 11400       # CD "enhanced" (faixa de dados no fim): pula o vão entre sessões
        setores = max(fim - inicio, 0)
        faixas.append(dict(numero=atual.TrackNumber, inicio=inicio, setores=setores,
                           segundos=setores / 75))
    return faixas


class LeitorCD:
    """Acesso direto ao CD pelo Windows."""

    def __init__(self, letra):
        self.letra = letra
        k32 = ctypes.windll.kernel32
        k32.CreateFileW.restype = wintypes.HANDLE
        self.k32 = k32
        self.h = k32.CreateFileW(f"\\\\.\\{letra}:", 0x80000000, 0x1 | 0x2, None, 3, 0, None)
        if self.h in (None, wintypes.HANDLE(-1).value):
            raise OSError(f"Não foi possível abrir a unidade {letra}:. Verifique se há um CD "
                          "nela.")

    def fechar(self):
        if self.h:
            self.k32.CloseHandle(wintypes.HANDLE(self.h))
            self.h = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.fechar()

    def _ioctl(self, codigo, entrada, saida):
        lidos = wintypes.DWORD(0)
        ok = self.k32.DeviceIoControl(
            wintypes.HANDLE(self.h), codigo,
            ctypes.byref(entrada) if entrada is not None else None,
            ctypes.sizeof(entrada) if entrada is not None else 0,
            ctypes.byref(saida), ctypes.sizeof(saida), ctypes.byref(lidos), None)
        return ok, lidos.value

    def faixas(self):
        toc = CDROM_TOC()
        ok, _ = self._ioctl(IOCTL_CDROM_READ_TOC, None, toc)
        if not ok:
            raise OSError("Não foi possível ler o índice do CD. Há um CD de música na unidade?")
        faixas = faixas_do_toc(toc)
        if not faixas:
            raise OSError("Este disco não tem faixas de música (pode ser um CD de dados).")
        return faixas

    def ler(self, lba, quantidade):
        """Lê setores de áudio; tenta de novo em caso de erro (riscos no disco)."""
        info = RAW_READ_INFO(lba * 2048, quantidade, CDDA)
        buf = (ctypes.c_ubyte * (quantidade * SETOR_AUDIO))()
        for _ in range(4):
            ok, lidos = self._ioctl(IOCTL_CDROM_RAW_READ, info, buf)
            if ok:
                return bytes(buf)[:lidos]
        if quantidade > 1:              # lê um setor de cada vez para salvar o resto
            return b"".join(self.ler(lba + i, 1) for i in range(quantidade))
        self.setores_com_erro = getattr(self, "setores_com_erro", 0) + 1
        return b"\x00" * SETOR_AUDIO     # setor ilegível: silêncio no lugar


def copiar_faixa(leitor, faixa, escrever, cancelado=lambda: False, progresso=None):
    """Lê a faixa inteira e entrega os dados (PCM) para a função escrever()."""
    feito = 0
    total = faixa["setores"]
    while feito < total:
        if cancelado():
            return
        n = min(SETORES_POR_LEITURA, total - feito)
        escrever(leitor.ler(faixa["inicio"] + feito, n))
        feito += n
        if progresso:
            progresso(feito / total * 100)
