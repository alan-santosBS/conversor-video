"""
Integração com o Windows:
* Opção "Converter com Conversor de Vídeo" no botão direito (só para o usuário atual,
  sem precisar de administrador: HKEY_CURRENT_USER).
* Instância única: se o programa já estiver aberto, os arquivos vão para a janela aberta.
"""

import os
import sys

import motor as m

try:
    import winreg
except ImportError:            # fora do Windows
    winreg = None

CHAVE = "ConversorDeVideo"
TEXTO_MENU = "Converter com Conversor de Vídeo"
BASE = r"Software\Classes\SystemFileAssociations"
EXTENSOES = sorted("." + e.lstrip(".") for e in set(m.EXT_VIDEO) | set(m.EXT_AUDIO) | set(m.EXT_IMAGEM))


def comando_programa():
    """Comando que abre o programa (o .exe ou, em desenvolvimento, o script)."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"', sys.executable
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.isfile(pythonw):
        pythonw = sys.executable
    script = os.path.abspath(sys.argv[0])
    return f'"{pythonw}" "{script}"', pythonw


def _caminho(ext):
    return rf"{BASE}\{ext}\shell\{CHAVE}"


def registrar():
    cmd, icone = comando_programa()
    for ext in EXTENSOES:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _caminho(ext)) as k:
            winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, TEXTO_MENU)
            winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, f'"{icone}",0')
            winreg.SetValueEx(k, "MultiSelectModel", 0, winreg.REG_SZ, "Player")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _caminho(ext) + r"\command") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f'{cmd} "%1"')


def _vazia(caminho):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, caminho) as k:
            subchaves, valores, _ = winreg.QueryInfoKey(k)
            return subchaves == 0 and valores == 0
    except OSError:
        return False


def remover():
    for ext in EXTENSOES:
        for sub in (r"\command", ""):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, _caminho(ext) + sub)
            except OSError:
                pass
        # apaga as pastas que ficaram vazias (só se não houver mais nada de outros programas)
        for pasta in (rf"{BASE}\{ext}\shell", rf"{BASE}\{ext}"):
            if _vazia(pasta):
                try:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, pasta)
                except OSError:
                    pass


def _comando_atual():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _caminho(".mp4") + r"\command") as k:
            return winreg.QueryValueEx(k, "")[0]
    except OSError:
        return None


def registrado():
    return winreg is not None and _comando_atual() is not None


def atualizar_se_preciso():
    """Se o .exe foi movido de pasta, corrige o atalho do botão direito."""
    try:
        atual = _comando_atual()
        if atual and atual != f'{comando_programa()[0]} "%1"':
            registrar()
    except OSError:
        pass

# ---------------------------------------------------------------------------
# Instância única (os arquivos do botão direito vão para a janela já aberta)
# ---------------------------------------------------------------------------

PORTA = 47391


def _senha(cfg):
    import secrets
    if not cfg.get("chave_ipc"):
        cfg["chave_ipc"] = secrets.token_hex(16)
    return cfg["chave_ipc"].encode()


def enviar_para_aberto(arquivos, cfg):
    """Tenta entregar os arquivos para um programa já aberto. True = entregue."""
    from multiprocessing.connection import Client
    if not cfg.get("chave_ipc"):
        return False
    try:
        with Client(("127.0.0.1", PORTA), authkey=_senha(cfg)) as c:
            c.send(list(arquivos))
            return c.recv() == "ok"
    except Exception:
        return False


def escutar(cfg, ao_receber):
    """Recebe arquivos de outras aberturas do programa (roda numa thread)."""
    import threading
    from multiprocessing.connection import Listener
    try:
        ouvinte = Listener(("127.0.0.1", PORTA), authkey=_senha(cfg))
    except OSError:
        return None                    # porta ocupada: segue sem instância única

    def laco():
        while True:
            try:
                with ouvinte.accept() as c:
                    arquivos = c.recv()
                    c.send("ok")
                if isinstance(arquivos, list):
                    ao_receber([a for a in arquivos if isinstance(a, str)])
            except Exception:
                continue
    threading.Thread(target=laco, daemon=True).start()
    return ouvinte
