"""
Conversor de Vídeo — interface.
Converte vídeos, áudios e imagens localmente (nada vai para a internet).
A parte de conversão fica em motor.py.
"""

import ctypes
import datetime
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import baixador as b
import disco as dk
import integracao
import motor as m

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    BaseTk = TkinterDnD.Tk
    TEM_DND = True
except Exception:          # sem arrastar-e-soltar, o resto funciona igual
    BaseTk = tk.Tk
    TEM_DND = False

NOME_APP = "Conversor de Vídeo"
VERSAO = "5.0"

# ---------------------------------------------------------------------------
# Tema
# ---------------------------------------------------------------------------
C = dict(
    fundo="#16181d", painel="#1d2027", card="#252932", card_hover="#2f3440",
    borda="#323744", texto="#e8eaf0", fraco="#9aa1ae", apagado="#6b7280",
    acento="#5b8cff", acento_hover="#7aa2ff", ok="#3ecf8e", erro="#ff6b7a",
    aviso="#fbbf24", rodando="#7aa2ff", selecao="#2f4a85",
)
FONTE = "Segoe UI"

MODO_MANTER = "Copiar e converter (original intacto)"
MODO_SUBSTITUIR = "Converter e substituir (original → Lixeira)"
DESTINO_SUBPASTA = "Subpasta \"Convertidos\""
DESTINO_MESMA = "Mesma pasta do original"
DESTINO_OUTRA = "Escolher pasta…"
FIM_NADA = "Não fazer nada"
FIM_PASTA = "Abrir pasta de saída"
FIM_DESLIGAR = "Desligar o computador"

DOWNLOADS = [
    ("🎬  Baixar vídeo", "YouTube, Instagram, TikTok, X…", "#38bdf8", "baixar_video"),
    ("🎵  Baixar música", "Do link para MP3, M4A, FLAC…", "#a78bfa", "baixar_musica"),
]

DISCOS = [
    ("📀  Copiar DVD", "Filmes de DVD para MP4, MKV…", "#f59e0b", "dvd"),
    ("💿  Copiar CD de música", "Faixas do CD para MP3, FLAC…", "#ec4899", "cd"),
]

FERRAMENTAS = [
    ("🔗  Juntar vídeos", "Une vários vídeos em um só", "#5b8cff", "juntar_video"),
    ("🎶  Juntar áudios", "Une várias músicas em uma faixa", "#f87171", "juntar_audio"),
    ("🗜  Comprimir vídeo", "Diminui para caber em X MB (WhatsApp…)", "#3ecf8e", "comprimir"),
    ("✂  Cortar trecho", "Pega só uma parte do vídeo", "#fbbf24", "cortar"),
    ("🎧  Extrair áudio", "Tira a música de um vídeo (MP3)", "#e879f9", "extrair"),
    ("🎞  Vídeo → GIF", "Transforma um trecho em animação", "#f472b6", "gif"),
    ("ℹ  Informações da mídia", "Resolução, duração, codecs…", "#94a3b8", "info"),
]

ICONES_GRUPO = {"Vídeo": "🎬", "Áudio": "🎵", "Imagem": "🖼", "Baixar": "📥", "Disco": "💿",
                "Ferramentas": "🧰"}

ARQ_CONFIG = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")),
                          "ConversorDeVideo", "config.json")


def carregar_config():
    try:
        with open(ARQ_CONFIG, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def salvar_config(dados):
    try:
        os.makedirs(os.path.dirname(ARQ_CONFIG), exist_ok=True)
        with open(ARQ_CONFIG, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def tipos_arquivo(grupo=None):
    todos = m.EXT_VIDEO + m.EXT_AUDIO + m.EXT_IMAGEM
    escolhidos = {"Vídeo": m.EXT_VIDEO, "Áudio": m.EXT_VIDEO + m.EXT_AUDIO,
                  "Imagem": m.EXT_IMAGEM + m.EXT_VIDEO}.get(grupo, todos)
    padrao = " ".join(f"*.{e}" for e in escolhidos)
    return [("Arquivos compatíveis", padrao), ("Todos os arquivos", "*.*")]


def formato_sugerido(caminhos):
    exts = {os.path.splitext(c)[1].lower().lstrip(".") for c in caminhos}
    if exts and exts <= set(m.EXT_IMAGEM):
        return "JPG"
    if exts and exts <= set(m.EXT_AUDIO):
        return "MP3"
    return "MP4"


def clarear(cor, fator):
    r, g, b = (int(cor[i:i + 2], 16) for i in (1, 3, 5))
    r, g, b = (int(c + (255 - c) * fator) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def abrir_no_explorer(caminho, selecionar=True):
    if sys.platform != "win32":
        return
    if selecionar and os.path.exists(caminho):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(caminho)])
    elif os.path.isdir(caminho):
        os.startfile(caminho)

# ---------------------------------------------------------------------------
# Componentes visuais
# ---------------------------------------------------------------------------

class Botao(tk.Label):
    """Botão plano com efeito ao passar o mouse."""

    def __init__(self, pai, texto, comando, estilo="normal", **kw):
        cores = {
            "acento": (C["acento"], C["acento_hover"], "#ffffff"),
            "normal": (C["card"], C["card_hover"], C["texto"]),
            "perigo": (C["card"], "#4a2a31", C["erro"]),
            "fantasma": (kw.pop("bg_pai", C["painel"]), C["card_hover"], C["texto"]),
        }[estilo]
        self.bg, self.bg_hover, self.fg = cores
        super().__init__(pai, text=texto, bg=self.bg, fg=self.fg, cursor="hand2",
                         font=kw.pop("font", (FONTE, 10, "bold" if estilo == "acento" else "normal")),
                         padx=kw.pop("padx", 14), pady=kw.pop("pady", 7), **kw)
        self.comando = comando
        self.ativo = True
        self.bind("<Enter>", lambda e: self.ativo and self.configure(bg=self.bg_hover))
        self.bind("<Leave>", lambda e: self.ativo and self.configure(bg=self.bg))
        self.bind("<Button-1>", lambda e: self.ativo and self.comando and self.comando())

    def habilitar(self, sim=True):
        self.ativo = sim
        if not sim and self.bg == C["acento"]:
            self.bg_inativo = C["card"]
        self.configure(fg=self.fg if sim else C["apagado"], cursor="hand2" if sim else "arrow",
                       bg=self.bg if sim else getattr(self, "bg_inativo", self.bg))


class Bloco(tk.Frame):
    """Bloco clicável de formato/ferramenta (estilo FormatFactory, mas moderno)."""

    def __init__(self, pai, titulo, dica, cor, comando, altura=62):
        super().__init__(pai, bg=C["card"], cursor="hand2", height=altura)
        self.pack_propagate(False)
        faixa = tk.Frame(self, bg=cor, width=4)
        faixa.pack(side="left", fill="y")
        meio = tk.Frame(self, bg=C["card"])
        meio.pack(side="left", fill="both", expand=True, padx=(10, 6))
        t1 = tk.Label(meio, text=titulo, bg=C["card"], fg=C["texto"], anchor="w",
                      font=(FONTE, 11 if altura >= 62 else 10, "bold"))
        t2 = tk.Label(meio, text=dica, bg=C["card"], fg=C["fraco"], anchor="w", font=(FONTE, 8))
        t1.pack(fill="x", pady=((altura - 42) // 2, 0))
        t2.pack(fill="x")
        partes = (self, meio, t1, t2)
        for w in partes + (faixa,):
            w.bind("<Button-1>", lambda e: comando())
            w.bind("<Enter>", lambda e: [p.configure(bg=C["card_hover"]) for p in partes])
            w.bind("<Leave>", lambda e: [p.configure(bg=C["card"]) for p in partes])


def rotulo(pai, texto, fraco=False, bg=None, **kw):
    return tk.Label(pai, text=texto, bg=bg or C["painel"], fg=C["fraco"] if fraco else C["texto"],
                    font=kw.pop("font", (FONTE, 9)), **kw)


def aplicar_tema(raiz):
    s = ttk.Style(raiz)
    s.theme_use("clam")
    s.configure(".", background=C["painel"], foreground=C["texto"], font=(FONTE, 9),
                bordercolor=C["borda"], lightcolor=C["borda"], darkcolor=C["borda"],
                troughcolor=C["fundo"], focuscolor=C["acento"])
    s.configure("Treeview", background=C["painel"], fieldbackground=C["painel"],
                foreground=C["texto"], rowheight=34, borderwidth=0, font=(FONTE, 10))
    s.map("Treeview", background=[("selected", C["selecao"])],
          foreground=[("selected", "#ffffff")])
    s.configure("Treeview.Heading", background=C["fundo"], foreground=C["fraco"],
                font=(FONTE, 9, "bold"), borderwidth=0, relief="flat", padding=(8, 8))
    s.map("Treeview.Heading", background=[("active", C["card"])])
    s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    for tipo in ("TCombobox", "TEntry", "TSpinbox"):
        s.configure(tipo, fieldbackground=C["card"], background=C["card"], foreground=C["texto"],
                    arrowcolor=C["fraco"], bordercolor=C["borda"], lightcolor=C["card"],
                    darkcolor=C["card"], insertcolor=C["texto"], padding=5,
                    selectbackground=C["card"], selectforeground=C["texto"])
        s.map(tipo, fieldbackground=[("readonly", C["card"]), ("disabled", C["fundo"])],
              foreground=[("disabled", C["apagado"])],
              bordercolor=[("focus", C["acento"]), ("hover", C["card_hover"])],
              background=[("active", C["card_hover"])])
    raiz.option_add("*TCombobox*Listbox.background", C["card"])
    raiz.option_add("*TCombobox*Listbox.foreground", C["texto"])
    raiz.option_add("*TCombobox*Listbox.selectBackground", C["acento"])
    raiz.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    raiz.option_add("*TCombobox*Listbox.font", (FONTE, 10))
    raiz.option_add("*TCombobox*Listbox.borderWidth", 0)
    s.configure("TCheckbutton", background=C["painel"], foreground=C["texto"],
                indicatorbackground=C["card"], indicatorforeground=C["acento"])
    s.map("TCheckbutton", background=[("active", C["painel"])],
          indicatorbackground=[("selected", C["card"])])
    s.configure("Card.TRadiobutton", background=C["card"], foreground=C["texto"],
                indicatorbackground=C["fundo"], indicatorforeground=C["acento"],
                font=(FONTE, 10, "bold"))
    s.map("Card.TRadiobutton", background=[("active", C["card"])],
          foreground=[("disabled", C["apagado"])],
          indicatorbackground=[("selected", C["fundo"])])
    s.configure("Card.TCheckbutton", background=C["card"], foreground=C["texto"],
                indicatorbackground=C["fundo"], indicatorforeground=C["acento"])
    s.map("Card.TCheckbutton", background=[("active", C["card"])])
    s.configure("Inst.Horizontal.TProgressbar", background=C["acento"], troughcolor=C["card"],
                bordercolor=C["card"], lightcolor=C["acento"], darkcolor=C["acento"],
                thickness=10)
    s.configure("Vertical.TScrollbar", background=C["card"], troughcolor=C["painel"],
                bordercolor=C["painel"], arrowcolor=C["fraco"], gripcount=0,
                lightcolor=C["card"], darkcolor=C["card"])
    s.map("Vertical.TScrollbar", background=[("active", C["card_hover"])])
    s.configure("Total.Horizontal.TProgressbar", background=C["acento"], troughcolor=C["card"],
                bordercolor=C["card"], lightcolor=C["acento"], darkcolor=C["acento"],
                thickness=6)


class Dialogo(tk.Toplevel):
    """Janela modal escura com título, corpo e rodapé de botões."""

    def __init__(self, pai, titulo, subtitulo="", cor=C["acento"]):
        super().__init__(pai)
        self.withdraw()
        self.title(titulo)
        self.configure(bg=C["painel"])
        self.transient(pai)
        self.resizable(False, False)
        topo = tk.Frame(self, bg=C["fundo"])
        topo.pack(fill="x")
        tk.Frame(topo, bg=cor, height=3).pack(fill="x")
        tk.Label(topo, text=titulo, bg=C["fundo"], fg=C["texto"], font=(FONTE, 14, "bold"),
                 anchor="w").pack(fill="x", padx=20, pady=(14, 0))
        tk.Label(topo, text=subtitulo, bg=C["fundo"], fg=C["fraco"], font=(FONTE, 9),
                 anchor="w").pack(fill="x", padx=20, pady=(0, 12))
        self.corpo = tk.Frame(self, bg=C["painel"])
        self.corpo.pack(fill="both", expand=True, padx=20, pady=14)
        self.rodape = tk.Frame(self, bg=C["painel"])
        self.rodape.pack(fill="x", padx=20, pady=(0, 16))
        self.bind("<Escape>", lambda e: self.destroy())
        self.resultado = None

    def mostrar(self):
        self.update_idletasks()
        p = self.master
        x = p.winfo_rootx() + (p.winfo_width() - self.winfo_reqwidth()) // 2
        y = p.winfo_rooty() + (p.winfo_height() - self.winfo_reqheight()) // 3
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.deiconify()
        self.grab_set()
        self.focus_set()
        self.wait_window()
        pai = self.master
        if isinstance(pai, tk.Toplevel) and pai.winfo_exists():
            pai.grab_set()           # devolve o foco ao diálogo que abriu este
        return self.resultado


class ListaArquivos(tk.Frame):
    """Lista de arquivos com botões e suporte a arrastar-e-soltar."""

    def __init__(self, pai, arquivos, grupo_tipos=None, ordenavel=False, altura=7):
        super().__init__(pai, bg=C["painel"])
        self.arquivos = list(arquivos)
        self.grupo_tipos = grupo_tipos
        caixa = tk.Frame(self, bg=C["borda"], padx=1, pady=1)
        caixa.pack(fill="both", expand=True)
        self.lb = tk.Listbox(caixa, height=altura, width=62, bg=C["card"], fg=C["texto"],
                             selectbackground=C["selecao"], selectforeground="#ffffff",
                             activestyle="none", bd=0, highlightthickness=0,
                             font=(FONTE, 10), selectmode="extended")
        self.lb.pack(side="left", fill="both", expand=True)
        rol = ttk.Scrollbar(caixa, orient="vertical", command=self.lb.yview)
        rol.pack(side="right", fill="y")
        self.lb.configure(yscrollcommand=rol.set)
        barra = tk.Frame(self, bg=C["painel"])
        barra.pack(fill="x", pady=(8, 0))
        Botao(barra, "＋ Adicionar arquivos", self.adicionar, "normal").pack(side="left")
        Botao(barra, "Remover", self.remover, "normal").pack(side="left", padx=6)
        if ordenavel:
            Botao(barra, "▲", lambda: self.mover(-1), "normal", padx=10).pack(side="left")
            Botao(barra, "▼", lambda: self.mover(1), "normal", padx=10).pack(side="left", padx=6)
        self.lbl_qtd = rotulo(barra, "", fraco=True)
        self.lbl_qtd.pack(side="right")
        if TEM_DND:
            self.lb.drop_target_register(DND_FILES)
            self.lb.dnd_bind("<<Drop>>", lambda e: self.incluir(self.tk.splitlist(e.data)))
        self.redesenhar()

    def redesenhar(self):
        self.lb.delete(0, "end")
        for a in self.arquivos:
            self.lb.insert("end", "  " + os.path.basename(a))
        n = len(self.arquivos)
        dica = "  ·  arraste arquivos para cá" if TEM_DND else ""
        self.lbl_qtd.configure(text=f"{n} arquivo(s){dica}")

    def incluir(self, caminhos):
        for c in caminhos:
            c = os.path.normpath(c)
            if os.path.isfile(c) and c not in self.arquivos:
                self.arquivos.append(c)
        self.redesenhar()

    def adicionar(self):
        self.incluir(filedialog.askopenfilenames(parent=self, title="Escolha os arquivos",
                                                 filetypes=tipos_arquivo(self.grupo_tipos)))

    def remover(self):
        for i in reversed(self.lb.curselection()):
            del self.arquivos[i]
        self.redesenhar()

    def mover(self, delta):
        sel = list(self.lb.curselection())
        if len(sel) != 1:
            return
        i, j = sel[0], sel[0] + delta
        if 0 <= j < len(self.arquivos):
            self.arquivos[i], self.arquivos[j] = self.arquivos[j], self.arquivos[i]
            self.redesenhar()
            self.lb.selection_set(j)


def campo(pai, linha, coluna, texto, widget, dica=None):
    rotulo(pai, texto).grid(row=linha, column=coluna, sticky="w", pady=(6, 2))
    widget.grid(row=linha + 1, column=coluna, sticky="ew", padx=(0, 14))
    if dica:
        rotulo(pai, dica, fraco=True, font=(FONTE, 8)).grid(row=linha + 2, column=coluna,
                                                             sticky="w")

# ---------------------------------------------------------------------------
# Diálogo "Adicionar arquivos" (como o "Output Setting" do FormatFactory)
# ---------------------------------------------------------------------------

LEG_AUTO = "Arquivo com o mesmo nome do vídeo (.srt)"
LEG_ESCOLHER = "Escolher arquivo de legenda…"
LEG_GRAVAR = "Gravar na imagem (aparece em qualquer TV)"
LEG_FAIXA = "Faixa que liga/desliga (MP4, MKV, MOV)"


class DialogoAdicionar(Dialogo):
    def __init__(self, pai, formato, arquivos=(), foco=None):
        fmt = m.FORMATOS[formato]
        super().__init__(pai, f"Converter para {formato}",
                         "Escolha os arquivos e, se quiser, ajuste as configurações.", fmt["cor"])
        self.formato = tk.StringVar(value=formato)
        op = m.opcoes_padrao()
        self.v = {k: tk.StringVar(value=str(op[k])) for k in
                  ("qualidade", "resolucao", "inicio", "fim", "girar", "volume", "tamanho_mb",
                   "velocidade", "atraso_som")}
        self.v["tamanho_mb"].set("")
        self.sem_audio = tk.BooleanVar(value=False)
        self.normalizar = tk.BooleanVar(value=False)
        self.usar_legenda = tk.BooleanVar(value=False)
        self.fonte_legenda = tk.StringVar(value=LEG_AUTO)
        self.modo_legenda = tk.StringVar(value=LEG_GRAVAR)
        self.arquivo_legenda = None

        topo = tk.Frame(self.corpo, bg=C["painel"])
        topo.pack(fill="x")
        rotulo(topo, "Formato de saída:").pack(side="left")
        cb = ttk.Combobox(topo, textvariable=self.formato, values=list(m.FORMATOS),
                          state="readonly", width=14)
        cb.pack(side="left", padx=8)
        cb.bind("<<ComboboxSelected>>", lambda e: self._ajustar())
        self.lbl_dica = rotulo(topo, "", fraco=True)
        self.lbl_dica.pack(side="left")

        rotulo(self.corpo, "Arquivos", font=(FONTE, 10, "bold")).pack(anchor="w", pady=(14, 6))
        self.lista = ListaArquivos(self.corpo, arquivos, fmt["grupo"], altura=6)
        self.lista.pack(fill="both", expand=True)

        rotulo(self.corpo, "Configurações", font=(FONTE, 10, "bold")).pack(anchor="w",
                                                                           pady=(16, 0))
        self.grade = tk.Frame(self.corpo, bg=C["painel"])
        self.grade.pack(fill="x")
        for i in range(4):
            self.grade.columnconfigure(i, weight=1, uniform="c")

        self.w = {
            "qualidade": ttk.Combobox(self.grade, textvariable=self.v["qualidade"],
                                      values=list(m.QUALIDADES), state="readonly", width=12),
            "resolucao": ttk.Combobox(self.grade, textvariable=self.v["resolucao"],
                                      values=list(m.RESOLUCOES), state="readonly", width=14),
            "girar": ttk.Combobox(self.grade, textvariable=self.v["girar"],
                                  values=list(m.ROTACOES), state="readonly", width=14),
            "volume": ttk.Spinbox(self.grade, textvariable=self.v["volume"], from_=0, to=400,
                                  increment=10, width=8),
            "inicio": ttk.Entry(self.grade, textvariable=self.v["inicio"], width=12),
            "fim": ttk.Entry(self.grade, textvariable=self.v["fim"], width=12),
            "tamanho_mb": ttk.Entry(self.grade, textvariable=self.v["tamanho_mb"], width=10),
            "sem_audio": ttk.Checkbutton(self.grade, text="Remover o som", variable=self.sem_audio),
            "velocidade": ttk.Combobox(self.grade, textvariable=self.v["velocidade"],
                                       values=list(m.VELOCIDADES), state="readonly", width=16),
            "atraso_som": ttk.Spinbox(self.grade, textvariable=self.v["atraso_som"], from_=-10,
                                      to=10, increment=0.1, width=8, format="%.1f"),
            "normalizar": ttk.Checkbutton(self.grade, text="Normalizar volume",
                                          variable=self.normalizar),
        }
        self.textos = {
            "qualidade": ("Qualidade", None), "resolucao": ("Resolução", "nunca aumenta"),
            "girar": ("Girar", None), "volume": ("Volume (%)", "100 = normal"),
            "inicio": ("Cortar: início", "ex.: 00:01:30"), "fim": ("Cortar: fim", "vazio = até o fim"),
            "tamanho_mb": ("Tamanho máximo (MB)", "vazio = automático"),
            "sem_audio": ("Som", None),
            "normalizar": ("Volume igual", "tudo no mesmo nível"),
            "velocidade": ("Velocidade", "câmera lenta ou rápido"),
            "atraso_som": ("Sincronizar som (seg.)", "− adianta · + atrasa"),
        }

        # ---- legenda (só para vídeo) ----
        self.card_leg = tk.Frame(self.corpo, bg=C["card"], padx=14, pady=10)
        ttk.Checkbutton(self.card_leg, text="Adicionar legenda", variable=self.usar_legenda,
                        style="Card.TCheckbutton",
                        command=self._ajustar_legenda).grid(row=0, column=0, columnspan=2,
                                                            sticky="w")
        self.cb_fonte = ttk.Combobox(self.card_leg, textvariable=self.fonte_legenda,
                                     values=[LEG_AUTO, LEG_ESCOLHER], state="readonly", width=40)
        self.cb_fonte.bind("<<ComboboxSelected>>", self._fonte_mudou)
        self.cb_modo = ttk.Combobox(self.card_leg, textvariable=self.modo_legenda,
                                    values=[LEG_GRAVAR, LEG_FAIXA], state="readonly", width=40)
        self.cb_fonte.grid(row=1, column=0, sticky="ew", pady=(8, 0), padx=(0, 10))
        self.cb_modo.grid(row=1, column=1, sticky="ew", pady=(8, 0))
        self.lbl_leg = tk.Label(self.card_leg, text="", bg=C["card"], fg=C["fraco"],
                                font=(FONTE, 8), justify="left")
        self.lbl_leg.grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.card_leg.columnconfigure(0, weight=1)
        self.card_leg.columnconfigure(1, weight=1)

        Botao(self.rodape, "Cancelar", self.destroy, "normal").pack(side="right")
        Botao(self.rodape, "✓  Adicionar à lista", self.confirmar, "acento").pack(side="right",
                                                                                padx=8)
        self.bind("<Return>", lambda e: self.confirmar())
        self._ajustar()
        if foco in self.w:
            self.after(100, self.w[foco].focus_set)

    def _ajustar(self):
        fmt = m.FORMATOS[self.formato.get()]
        self.lbl_dica.configure(text=f"{fmt['ext']}  ·  {fmt['dica']}")
        self.lista.grupo_tipos = fmt["grupo"]
        if fmt.get("imagem"):
            campos = ["qualidade", "resolucao", "girar", "inicio"]
        elif fmt.get("so_audio"):
            campos = ["qualidade", "volume", "normalizar", "velocidade", "inicio", "fim"]
        elif fmt.get("gif"):
            campos = ["resolucao", "girar", "velocidade", "inicio", "fim"]
        else:
            campos = ["qualidade", "resolucao", "girar", "volume", "inicio", "fim",
                      "tamanho_mb", "sem_audio", "normalizar", "velocidade", "atraso_som"]
        for w in self.grade.winfo_children():
            if w in self.w.values():
                w.grid_forget()
            else:
                w.destroy()
        for n, chave in enumerate(campos):
            texto, dica = self.textos[chave]
            if chave == "inicio" and fmt.get("imagem"):
                texto, dica = "Momento do quadro", "se for vídeo"
            campo(self.grade, (n // 4) * 3, n % 4, texto, self.w[chave], dica)
        if fmt["grupo"] == "Vídeo":
            self.card_leg.pack(fill="x", pady=(14, 0))
        else:
            self.card_leg.pack_forget()
            self.usar_legenda.set(False)
        self._ajustar_legenda()

    def _ajustar_legenda(self):
        fmt = m.FORMATOS[self.formato.get()]
        ativo = self.usar_legenda.get()
        self.cb_fonte.configure(state="readonly" if ativo else "disabled")
        tem_faixa = bool(fmt.get("faixa_legenda")) and not fmt.get("gif")
        if not tem_faixa:
            self.modo_legenda.set(LEG_GRAVAR)
        self.cb_modo.configure(state="readonly" if ativo and tem_faixa else "disabled")
        if not ativo:
            texto = "Grava uma legenda (.srt, .ass, .vtt) no vídeo."
        elif self.modo_legenda.get() == LEG_GRAVAR:
            texto = "A legenda vira parte da imagem: aparece em qualquer aparelho, mas não dá " \
                    "para desligar."
        else:
            texto = "A legenda fica como faixa separada: dá para ligar/desligar no aparelho " \
                    "(nem toda TV mostra)."
        if ativo and self.fonte_legenda.get() == LEG_AUTO:
            texto += "\nEx.: para “filme.mp4”, usa “filme.srt” ou “filme.pt-BR.srt” da mesma pasta."
        self.lbl_leg.configure(text=texto)
        self.cb_modo.bind("<<ComboboxSelected>>", lambda e: self._ajustar_legenda())

    def _fonte_mudou(self, _=None):
        if self.fonte_legenda.get() == LEG_ESCOLHER:
            arq = filedialog.askopenfilename(parent=self, title="Escolha a legenda",
                                             filetypes=[("Legendas", "*.srt *.ass *.ssa *.vtt")])
            if arq:
                self.arquivo_legenda = os.path.normpath(arq)
                nome = os.path.basename(arq)
                self.cb_fonte.configure(values=[LEG_AUTO, nome, LEG_ESCOLHER])
                self.fonte_legenda.set(nome)
            else:
                self.fonte_legenda.set(LEG_AUTO)
        self._ajustar_legenda()

    def confirmar(self):
        if not self.lista.arquivos:
            messagebox.showinfo(NOME_APP, "Adicione pelo menos um arquivo.", parent=self)
            return
        op = {k: v.get().strip() for k, v in self.v.items()}
        try:
            for k in ("inicio", "fim"):
                m.tempo_para_seg(op[k])
            op["volume"] = int(float(op["volume"] or 100))
            op["atraso_som"] = round(float(op["atraso_som"].replace(",", ".") or 0), 2)
            if abs(op["atraso_som"]) > 60:
                raise ValueError
            op["tamanho_mb"] = float(op["tamanho_mb"].replace(",", ".") or 0)
        except ValueError:
            messagebox.showerror(NOME_APP, "Confira os campos: tempos no formato 00:01:30 e "
                                           "números em volume, tamanho e sincronia do som\n"
                                           "(sincronia: de -60 a 60 segundos).", parent=self)
            return
        op["sem_audio"] = self.sem_audio.get()
        op["normalizar"] = self.normalizar.get()
        if self.usar_legenda.get() and m.FORMATOS[self.formato.get()]["grupo"] == "Vídeo":
            if self.fonte_legenda.get() == LEG_AUTO:
                op["legenda"] = "auto"
            elif self.arquivo_legenda:
                op["legenda"] = self.arquivo_legenda
            op["legenda_modo"] = "faixa" if self.modo_legenda.get() == LEG_FAIXA else "gravar"
        self.resultado = (self.formato.get(), list(self.lista.arquivos), op)
        self.destroy()


class DialogoJuntar(Dialogo):
    def __init__(self, pai, audio=False, arquivos=()):
        self.audio = audio
        titulo = "Juntar áudios" if audio else "Juntar vídeos"
        super().__init__(pai, titulo, "Os arquivos serão unidos nesta ordem, um depois do outro.",
                         "#f87171" if audio else C["acento"])
        formatos = ["MP3", "M4A", "WAV", "FLAC"] if audio else ["MP4", "MKV", "AVI", "MOV"]
        self.formato = tk.StringVar(value=formatos[0])
        self.qualidade = tk.StringVar(value="Média")
        self.resolucao = tk.StringVar(value="Original")
        self.nome = tk.StringVar(value="Juntos")
        self.normalizar = tk.BooleanVar(value=audio)

        self.lista = ListaArquivos(self.corpo, arquivos, "Áudio" if audio else "Vídeo",
                                   ordenavel=True, altura=9)
        self.lista.pack(fill="both", expand=True)
        grade = tk.Frame(self.corpo, bg=C["painel"])
        grade.pack(fill="x", pady=(14, 0))
        for i in range(4):
            grade.columnconfigure(i, weight=1, uniform="c")
        campo(grade, 0, 0, "Nome do arquivo", ttk.Entry(grade, textvariable=self.nome, width=18))
        campo(grade, 0, 1, "Formato", ttk.Combobox(grade, textvariable=self.formato,
                                                   values=formatos, state="readonly", width=10))
        campo(grade, 0, 2, "Qualidade", ttk.Combobox(grade, textvariable=self.qualidade,
                                                     values=list(m.QUALIDADES), state="readonly",
                                                     width=10))
        if not audio:
            campo(grade, 0, 3, "Resolução", ttk.Combobox(grade, textvariable=self.resolucao,
                                                         values=list(m.RESOLUCOES),
                                                         state="readonly", width=14),
                  "padrão: a do 1º vídeo")
        ttk.Checkbutton(self.corpo, text="Normalizar volume (todas as partes com o mesmo nível "
                                         "de som)", variable=self.normalizar).pack(anchor="w",
                                                                                  pady=(12, 0))
        Botao(self.rodape, "Cancelar", self.destroy, "normal").pack(side="right")
        Botao(self.rodape, "✓  Adicionar à lista", self.confirmar, "acento").pack(side="right",
                                                                                padx=8)

    def confirmar(self):
        if len(self.lista.arquivos) < 2:
            messagebox.showinfo(NOME_APP, "Adicione pelo menos dois arquivos para juntar.",
                                parent=self)
            return
        nome = "".join(ch for ch in self.nome.get().strip() if ch not in '\\/:*?"<>|') or "Juntos"
        op = dict(m.opcoes_padrao(), qualidade=self.qualidade.get(),
                  resolucao=self.resolucao.get(), nome=nome, normalizar=self.normalizar.get())
        self.resultado = (self.formato.get(), list(self.lista.arquivos), op)
        self.destroy()


class DialogoInfo(Dialogo):
    def __init__(self, pai, arquivo):
        resumo, detalhes = m.resumo_info(arquivo)
        super().__init__(pai, "Informações da mídia", os.path.basename(arquivo))
        self.resizable(True, True)
        rotulo(self.corpo, resumo, font=(FONTE, 11), justify="left").pack(anchor="w")
        rotulo(self.corpo, "Detalhes técnicos", fraco=True).pack(anchor="w", pady=(14, 4))
        txt = tk.Text(self.corpo, height=8, width=90, bg=C["card"], fg=C["fraco"], bd=0,
                      font=("Consolas", 9), wrap="word", padx=10, pady=8)
        txt.insert("1.0", detalhes or "(nada)")
        txt.configure(state="disabled")
        txt.pack(fill="both", expand=True)
        Botao(self.rodape, "Fechar", self.destroy, "acento").pack(side="right")


class DialogoTexto(Dialogo):
    def __init__(self, pai, titulo, texto, cor=C["erro"]):
        super().__init__(pai, titulo, "", cor)
        txt = tk.Text(self.corpo, height=14, width=90, bg=C["card"], fg=C["texto"], bd=0,
                      font=("Consolas", 9), wrap="word", padx=10, pady=8)
        txt.insert("1.0", texto)
        txt.configure(state="disabled")
        txt.pack(fill="both", expand=True)
        Botao(self.rodape, "Fechar", self.destroy, "acento").pack(side="right")

# ---------------------------------------------------------------------------
# Download da internet
# ---------------------------------------------------------------------------

def hoje():
    return datetime.date.today().isoformat()


class DialogoComponentes(Dialogo):
    """Explica o que será instalado e de onde vem, antes do primeiro download."""

    def __init__(self, pai, so_deno=False):
        super().__init__(pai, "Instalar componentes de download",
                         "Necessário só uma vez. Depois disso, tudo fica pronto para usar.",
                         "#38bdf8")
        self.deno = tk.BooleanVar(value=True)
        texto = ("Para baixar vídeos e músicas, o programa usa ferramentas gratuitas e de código "
                 "aberto,\nbaixadas direto dos sites oficiais no GitHub:")
        rotulo(self.corpo, texto, justify="left").pack(anchor="w")

        def item(titulo, detalhe, origem, var=None):
            card = tk.Frame(self.corpo, bg=C["card"], padx=14, pady=10)
            card.pack(fill="x", pady=(10, 0))
            if var is not None:
                ttk.Checkbutton(card, text=titulo, variable=var,
                                style="Card.TCheckbutton").pack(anchor="w")
            else:
                tk.Label(card, text="✔  " + titulo, bg=C["card"], fg=C["texto"],
                         font=(FONTE, 10, "bold")).pack(anchor="w")
            tk.Label(card, text=detalhe, bg=C["card"], fg=C["fraco"], font=(FONTE, 9),
                     justify="left").pack(anchor="w", pady=(2, 0))
            tk.Label(card, text="Origem: " + origem, bg=C["card"], fg=C["acento_hover"],
                     font=(FONTE, 8)).pack(anchor="w", pady=(2, 0))

        if not so_deno:
            item("yt-dlp  (obrigatório, ~23 MB)", "Faz o download dos vídeos e músicas.",
                 "github.com/yt-dlp/yt-dlp")
            item("Deno  (recomendado para o YouTube, ~44 MB)",
                 "O YouTube exige este componente para liberar todas as qualidades de vídeo.",
                 "github.com/denoland/deno", self.deno)
        else:
            item("Deno  (~44 MB)", "O YouTube exige este componente para liberar todas as "
                                   "qualidades de vídeo.", "github.com/denoland/deno")
        seg = ("🔒  Cada arquivo tem a impressão digital (SHA-256) conferida com a publicada pelo "
               "projeto.\n     Se não bater, é descartado. Nada é instalado no sistema e nada se "
               "atualiza sem você mandar.")
        tk.Label(self.corpo, text=seg, bg=C["painel"], fg=C["ok"], font=(FONTE, 9),
                 justify="left").pack(anchor="w", pady=(14, 0))
        Botao(self.rodape, "Cancelar", self.destroy, "normal").pack(side="right")
        Botao(self.rodape, "📥  Instalar", self.confirmar, "acento").pack(side="right", padx=8)

    def confirmar(self):
        self.resultado = {"deno": self.deno.get()}
        self.destroy()


class DialogoProgresso(Dialogo):
    """Executa passos de instalação em segundo plano, mostrando o progresso."""

    def __init__(self, pai, titulo, passos):
        super().__init__(pai, titulo, "Baixando dos sites oficiais e conferindo a segurança…",
                         "#38bdf8")
        self.passos = passos
        self.cancelar = False
        self.lbl = rotulo(self.corpo, "Preparando…", width=60, anchor="w")
        self.lbl.pack(fill="x")
        self.barra = ttk.Progressbar(self.corpo, style="Inst.Horizontal.TProgressbar",
                                     maximum=100, length=460)
        self.barra.pack(fill="x", pady=(10, 4))
        self.lbl_mb = rotulo(self.corpo, "", fraco=True, anchor="w")
        self.lbl_mb.pack(fill="x")
        self.btn = Botao(self.rodape, "Cancelar", self._cancelar, "normal")
        self.btn.pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self._cancelar)
        self.resultado = False
        threading.Thread(target=self._rodar, daemon=True).start()

    def _seguro(self, func, *a):
        try:
            self.after(0, lambda: self.winfo_exists() and func(*a))
        except (RuntimeError, tk.TclError):
            pass

    def _rodar(self):
        try:
            for texto, funcao in self.passos:
                self._seguro(self.lbl.configure, {"text": texto})

                def prog(feito, total):
                    pct = feito / total * 100 if total else 0
                    mb = f"{feito / 1e6:.1f} de {total / 1e6:.1f} MB" if total else \
                        f"{feito / 1e6:.1f} MB"
                    self._seguro(self.barra.configure, {"value": pct})
                    self._seguro(self.lbl_mb.configure, {"text": mb})

                funcao(prog, lambda: self.cancelar)
            self._seguro(self._fim, True, "")
        except b.Cancelado:
            self._seguro(self._fim, False, "")
        except Exception as e:
            self._seguro(self._fim, False, str(e))

    def _fim(self, ok, erro):
        self.resultado = ok
        if ok or not erro:
            self.destroy()
            return
        self.lbl.configure(text="Não foi possível concluir:", fg=C["erro"])
        self.lbl_mb.configure(text=erro, fg=C["texto"], wraplength=460, justify="left")
        self.btn.configure(text="Fechar")
        self.btn.comando = self.destroy

    def _cancelar(self):
        self.cancelar = True
        self.lbl.configure(text="Cancelando…")


class DialogoBaixar(Dialogo):
    def __init__(self, pai, modo, cfg):
        super().__init__(pai, "Baixar da internet",
                         "Cole links do YouTube, Instagram, TikTok, X, Facebook, Vimeo e "
                         "centenas de outros sites.", "#38bdf8")
        self.app = pai
        self.cfg = cfg
        self.modo = tk.StringVar(value=modo)
        self.qualidade = tk.StringVar(value=cfg.get("dl_qualidade", "Melhor compatível (MP4)"))
        self.converter = tk.StringVar(value="Não converter")
        self.formato_audio = tk.StringVar(value=cfg.get("dl_formato_audio", "MP3"))
        self.bitrate = tk.StringVar(value="192 kbps (recomendado)")
        self.capa = tk.StringVar(value=cfg.get("dl_capa", "sim"))
        self.playlist = tk.BooleanVar(value=False)
        self.legenda = tk.BooleanVar(value=False)
        self.legenda_gravar = tk.BooleanVar(value=True)
        self.normalizar = tk.BooleanVar(value=False)
        self.pasta = tk.StringVar(value=cfg.get("pasta_downloads") or
                                  os.path.join(os.path.expanduser("~"), "Downloads"))

        # ---- Vídeo / Música ----
        seg = tk.Frame(self.corpo, bg=C["card"], padx=3, pady=3)
        seg.pack(anchor="w")
        self.botoes_modo = {}
        for chave, texto in (("video", "🎬  Vídeo"), ("audio", "🎵  Música")):
            bt = tk.Label(seg, text=texto, font=(FONTE, 10, "bold"), padx=22, pady=6,
                          cursor="hand2")
            bt.pack(side="left")
            bt.bind("<Button-1>", lambda e, c=chave: self._trocar_modo(c))
            self.botoes_modo[chave] = bt

        # ---- links ----
        linha = tk.Frame(self.corpo, bg=C["painel"])
        linha.pack(fill="x", pady=(16, 6))
        rotulo(linha, "Links", font=(FONTE, 10, "bold")).pack(side="left")
        rotulo(linha, "  (um por linha — Ctrl+V para colar)", fraco=True).pack(side="left")
        Botao(linha, "📋  Colar", self._colar, "normal", pady=4).pack(side="right")
        caixa = tk.Frame(self.corpo, bg=C["borda"], padx=1, pady=1)
        caixa.pack(fill="x")
        self.txt = tk.Text(caixa, height=5, width=78, bg=C["card"], fg=C["texto"], bd=0,
                           insertbackground=C["texto"], font=(FONTE, 10), wrap="none",
                           padx=10, pady=8, undo=True)
        self.txt.pack(fill="x")

        # ---- opções (mudam com o modo) ----
        self.area = tk.Frame(self.corpo, bg=C["painel"])
        self.area.pack(fill="x", pady=(14, 0))

        # ---- pasta ----
        rotulo(self.corpo, "Salvar em", font=(FONTE, 10, "bold")).pack(anchor="w", pady=(14, 4))
        lp = tk.Frame(self.corpo, bg=C["painel"])
        lp.pack(fill="x")
        ttk.Entry(lp, textvariable=self.pasta).pack(side="left", fill="x", expand=True)
        Botao(lp, "Escolher…", self._escolher_pasta, "normal", pady=4).pack(side="left", padx=(8, 0))

        tk.Label(self.corpo, text="Baixe apenas conteúdo que você tem direito de usar "
                                  "(uso pessoal). Não redistribua conteúdo de terceiros.",
                 bg=C["painel"], fg=C["apagado"], font=(FONTE, 8)).pack(anchor="w", pady=(12, 0))

        # ---- rodapé: versão e atualização ----
        esq = tk.Frame(self.rodape, bg=C["painel"])
        esq.pack(side="left")
        self.lbl_versao = rotulo(esq, "", fraco=True, font=(FONTE, 8))
        self.lbl_versao.pack(anchor="w")
        acoes = tk.Frame(esq, bg=C["painel"])
        acoes.pack(anchor="w")
        self.btn_atualizar = Botao(acoes, "Verificar atualização", self._verificar, "fantasma",
                                   font=(FONTE, 8, "underline"), padx=0, pady=2)
        self.btn_atualizar.configure(fg=C["acento_hover"])
        self.btn_atualizar.pack(side="left")
        if not b.deno_instalado():
            self.btn_deno = Botao(acoes, "· Instalar componente do YouTube", self._instalar_deno,
                                  "fantasma", font=(FONTE, 8, "underline"), padx=6, pady=2)
            self.btn_deno.configure(fg=C["aviso"])
            self.btn_deno.pack(side="left")
        Botao(self.rodape, "Cancelar", self.destroy, "normal").pack(side="right")
        Botao(self.rodape, "📥  Adicionar à lista", self.confirmar, "acento").pack(side="right",
                                                                                padx=8)
        self._trocar_modo(modo)
        self.after(50, self._colar_automatico)
        self.after(100, self.txt.focus_set)
        threading.Thread(target=self._mostrar_versao, daemon=True).start()

    # ---- modos ----
    def _trocar_modo(self, modo):
        self.modo.set(modo)
        for chave, bt in self.botoes_modo.items():
            sel = chave == modo
            bt.configure(bg=C["acento"] if sel else C["card"], fg="#ffffff" if sel else C["fraco"])
        for w in self.area.winfo_children():
            w.destroy()
        grade = tk.Frame(self.area, bg=C["painel"])
        grade.pack(fill="x")
        for i in range(3):
            grade.columnconfigure(i, weight=1, uniform="c")

        if modo == "video":
            campo(grade, 0, 0, "Qualidade", ttk.Combobox(
                grade, textvariable=self.qualidade, values=list(b.QUALIDADES_VIDEO),
                state="readonly", width=24), "MP4 toca em quase tudo")
            convs = ["Não converter"] + [n for n, f in m.FORMATOS.items()
                                         if f["grupo"] == "Vídeo" and n not in ("MP4", "GIF")]
            campo(grade, 0, 1, "Depois de baixar, converter para", ttk.Combobox(
                grade, textvariable=self.converter, values=convs, state="readonly", width=20),
                "ex.: AVI para TV antiga")
            card = tk.Frame(self.area, bg=C["card"], padx=14, pady=10)
            card.pack(fill="x", pady=(14, 0))
            ttk.Checkbutton(card, text="Baixar legenda em português (quando o vídeo tiver)",
                            variable=self.legenda, style="Card.TCheckbutton",
                            command=self._ajustar_legenda).pack(anchor="w")
            self.chk_gravar = ttk.Checkbutton(
                card, text="Gravar a legenda na imagem (para TVs que não mostram legenda)",
                variable=self.legenda_gravar, style="Card.TCheckbutton")
            self.chk_gravar.pack(anchor="w", pady=(6, 0), padx=(22, 0))
            tk.Label(card, text="Desmarcado: a legenda fica como faixa que liga/desliga no "
                                "aparelho. Se não houver legenda feita por pessoas, usa a "
                                "automática do YouTube.", bg=C["card"], fg=C["fraco"],
                     font=(FONTE, 8), wraplength=620, justify="left").pack(anchor="w",
                                                                           padx=(22, 0))
            self._ajustar_legenda()
        else:
            cb = ttk.Combobox(grade, textvariable=self.formato_audio, values=list(b.FORMATOS_AUDIO),
                              state="readonly", width=22)
            cb.bind("<<ComboboxSelected>>", lambda e: self._ajustar_capa())
            campo(grade, 0, 0, "Formato", cb, "MP3 toca em qualquer aparelho")
            self.cb_bitrate = ttk.Combobox(grade, textvariable=self.bitrate,
                                           values=list(b.BITRATES), state="readonly", width=22)
            campo(grade, 0, 1, "Qualidade", self.cb_bitrate, "para MP3, M4A, OGG e OPUS")

            # a "caixa" perguntando se quer capa e informações
            card = tk.Frame(self.area, bg=C["card"], padx=14, pady=10)
            card.pack(fill="x", pady=(14, 0))
            tk.Label(card, text="Como você quer a música?", bg=C["card"], fg=C["texto"],
                     font=(FONTE, 10, "bold")).pack(anchor="w", pady=(0, 6))
            self.rb_capa = ttk.Radiobutton(card, text="Com capa e informações", value="sim",
                                           variable=self.capa, style="Card.TRadiobutton")
            self.rb_capa.pack(anchor="w")
            tk.Label(card, text="Mostra a capa, o título e o artista no celular, no som do "
                                "carro ou na TV.", bg=C["card"], fg=C["fraco"],
                     font=(FONTE, 9)).pack(anchor="w", padx=(22, 0))
            ttk.Radiobutton(card, text="Só o áudio", value="nao", variable=self.capa,
                            style="Card.TRadiobutton").pack(anchor="w", pady=(8, 0))
            tk.Label(card, text="Arquivo limpo, sem imagem e sem informações extras.",
                     bg=C["card"], fg=C["fraco"], font=(FONTE, 9)).pack(anchor="w", padx=(22, 0))
            self.lbl_capa = tk.Label(card, text="", bg=C["card"], fg=C["aviso"], font=(FONTE, 8))
            self.lbl_capa.pack(anchor="w", pady=(6, 0))
            tk.Label(self.area, text="💡 O áudio do YouTube já vem em ~128–160 kbps: 192 kbps "
                                     "mantém toda a qualidade; 320 kbps só deixa o arquivo maior.",
                     bg=C["painel"], fg=C["fraco"], font=(FONTE, 8)).pack(anchor="w", pady=(8, 0))
            self.chk_norm = ttk.Checkbutton(self.area, text="Normalizar volume (todas as músicas "
                                                            "no mesmo nível de som)",
                                            variable=self.normalizar)
            self.chk_norm.pack(anchor="w", pady=(10, 0))
            self._ajustar_capa()

        ttk.Checkbutton(self.area, text="Se o link for de uma playlist, baixar a playlist "
                                        "inteira (salva numa subpasta)",
                        variable=self.playlist).pack(anchor="w", pady=(12, 0))
        self.update_idletasks()

    def _ajustar_capa(self):
        fmt = self.formato_audio.get()
        if fmt in b.SEM_CAPA:
            self.capa.set("nao")
            self.rb_capa.state(["disabled"])
            self.lbl_capa.configure(text=f"O formato {fmt} não aceita capa nem informações.")
        else:
            self.rb_capa.state(["!disabled"])
            self.lbl_capa.configure(text="")
        sem_taxa = b.FORMATOS_AUDIO[fmt] not in ("mp3", "m4a", "vorbis", "opus")
        self.cb_bitrate.configure(state="disabled" if sem_taxa else "readonly")
        if b.FORMATOS_AUDIO[fmt] == "best":     # "Original" não converte: não dá para normalizar
            self.normalizar.set(False)
            self.chk_norm.state(["disabled"])
        else:
            self.chk_norm.state(["!disabled"])

    def _ajustar_legenda(self):
        self.chk_gravar.state(["!disabled"] if self.legenda.get() else ["disabled"])

    # ---- links ----
    def _colar(self):
        try:
            texto = self.clipboard_get()
        except tk.TclError:
            return
        atual = self.txt.get("1.0", "end").strip()
        self.txt.insert("end", ("\n" if atual else "") + texto.strip() + "\n")

    def _colar_automatico(self):
        """Se já houver um link copiado, cola sozinho para poupar um passo."""
        try:
            texto = self.clipboard_get().strip()
        except tk.TclError:
            return
        if texto.startswith(("http://", "https://")) and "\n" not in texto and len(texto) < 500:
            self.txt.insert("1.0", texto + "\n")

    def _escolher_pasta(self):
        pasta = filedialog.askdirectory(parent=self, title="Onde salvar os downloads?",
                                        initialdir=self.pasta.get())
        if pasta:
            self.pasta.set(os.path.normpath(pasta))

    # ---- versão / atualização ----
    def _seguro(self, func, *a):
        try:
            self.after(0, lambda: self.winfo_exists() and func(*a))
        except (RuntimeError, tk.TclError):
            pass

    def _mostrar_versao(self, verificar=True):
        v = b.versao_instalada()
        d = b.versao_deno_instalada()
        deno = f"Deno {d}" if d else "Deno: não instalado"
        self._seguro(self.lbl_versao.configure, {"text": f"yt-dlp {v or '?'}  ·  {deno}"})
        if verificar and self.cfg.get("ultima_verificacao") != hoje():   # automático: 1x por dia
            self._verificar_fundo(silencioso=True)

    def _verificar(self):
        self.btn_atualizar.configure(text="Verificando…")
        threading.Thread(target=self._verificar_fundo, daemon=True).start()

    def _verificar_fundo(self, silencioso=False):
        try:
            instaladas, pendentes = b.verificar_atualizacoes()
            self.cfg["ultima_verificacao"] = hoje()
        except Exception as e:
            if not silencioso:
                self._seguro(self._resultado_verificacao, None, None, str(e))
            else:
                self._seguro(self.btn_atualizar.configure, {"text": "Verificar atualização"})
            return
        self._seguro(self._resultado_verificacao, instaladas, pendentes, None, silencioso)

    def _resultado_verificacao(self, instaladas, pendentes, erro, silencioso=False):
        self.btn_atualizar.configure(text="Verificar atualização")
        if erro:
            messagebox.showwarning(NOME_APP, erro, parent=self)
        elif pendentes:
            nomes = " e ".join(p["nome"] for p in pendentes)
            self.btn_atualizar.configure(text=f"🔔 Atualização disponível ({nomes}) — atualizar",
                                         fg=C["aviso"])
            self.btn_atualizar.comando = lambda: self._atualizar(pendentes)
            if not silencioso:
                self._atualizar(pendentes)
        elif not silencioso:
            lista = "\n".join(f"•  {n}: {v}" for n, v in instaladas.items())
            messagebox.showinfo(NOME_APP, f"Tudo atualizado! Você já tem as versões mais novas:"
                                          f"\n\n{lista}", parent=self)

    def _atualizar(self, pendentes):
        lista = "\n".join(f"•  {p['nome']}:  {p['atual']}  →  {p['nova']}" for p in pendentes)
        if not messagebox.askyesno(NOME_APP, f"Atualizar agora?\n\n{lista}\n\nTudo será baixado "
                                             "do GitHub oficial e terá a impressão digital "
                                             "conferida.", parent=self):
            return
        passos = [(f"Baixando o {p['nome']} {p['nova']} (site oficial)…", p["instalar"])
                  for p in pendentes]
        if DialogoProgresso(self, "Atualizando componentes", passos).mostrar():
            self.btn_atualizar.configure(text="Verificar atualização", fg=C["acento_hover"])
            self.btn_atualizar.comando = self._verificar
            novas = ", ".join(f"{p['nome']} {p['nova']}" for p in pendentes)
            self.lbl_versao.configure(text=f"✔ Atualizado: {novas}")
            threading.Thread(target=self._mostrar_versao, args=(False,), daemon=True).start()
            messagebox.showinfo(NOME_APP, "Componentes atualizados!", parent=self)

    def _instalar_deno(self):
        if DialogoComponentes(self, so_deno=True).mostrar() is None:
            return
        if DialogoProgresso(self, "Instalando componente do YouTube",
                            [("Baixando o Deno (site oficial)…", b.instalar_deno)]).mostrar():
            if getattr(self, "btn_deno", None):
                self.btn_deno.pack_forget()
            threading.Thread(target=self._mostrar_versao, args=(False,), daemon=True).start()

    # ---- confirmar ----
    def confirmar(self):
        linhas = [l.strip() for l in self.txt.get("1.0", "end").splitlines() if l.strip()]
        links, invalidos = [], []
        for l in linhas:
            (links if l.startswith(("http://", "https://")) else invalidos).append(l)
        links = list(dict.fromkeys(links))
        if not links:
            messagebox.showinfo(NOME_APP, "Cole pelo menos um link (começando com https://).",
                                parent=self)
            return
        if invalidos and not messagebox.askyesno(
                NOME_APP, f"{len(invalidos)} linha(s) não parecem links e serão ignoradas:\n\n"
                          + "\n".join(invalidos[:5]) + "\n\nContinuar?", parent=self):
            return
        pasta = self.pasta.get().strip()
        try:
            os.makedirs(pasta, exist_ok=True)
        except OSError:
            messagebox.showerror(NOME_APP, "Não foi possível usar essa pasta de destino.",
                                 parent=self)
            return
        op = dict(modo=self.modo.get(), qualidade_video=self.qualidade.get(),
                  converter_para=None if self.converter.get() == "Não converter"
                  else self.converter.get(),
                  formato_audio=self.formato_audio.get(), bitrate=self.bitrate.get(),
                  capa=self.capa.get() == "sim", playlist=self.playlist.get(),
                  legenda=self.legenda.get() and self.modo.get() == "video",
                  legenda_gravar=self.legenda_gravar.get(),
                  normalizar=self.normalizar.get() and self.modo.get() == "audio",
                  pasta=os.path.normpath(pasta))
        self.cfg.update(pasta_downloads=op["pasta"], dl_qualidade=op["qualidade_video"],
                        dl_formato_audio=op["formato_audio"], dl_capa=self.capa.get())
        self.resultado = (links, op)
        self.destroy()

# ---------------------------------------------------------------------------
# CD e DVD
# ---------------------------------------------------------------------------

def _pasta_padrao(tipo):
    nome = "Music" if tipo == "musica" else "Videos"
    pasta = os.path.join(os.path.expanduser("~"), nome)
    return pasta if os.path.isdir(pasta) else os.path.join(os.path.expanduser("~"), "Downloads")


class _BaseDisco(Dialogo):
    """Parte comum: escolher a unidade (ou pasta) e ler o disco em segundo plano."""

    def _linha_origem(self, permite_pasta):
        linha = tk.Frame(self.corpo, bg=C["painel"])
        linha.pack(fill="x")
        rotulo(linha, "Unidade:").pack(side="left")
        self.unidades = dk.unidades_opticas()
        opcoes = [f"{l}:  {n or '(sem nome)'}" for l, n in self.unidades]
        self.var_origem = tk.StringVar(value=opcoes[0] if opcoes else "")
        self.cb_origem = ttk.Combobox(linha, textvariable=self.var_origem, values=opcoes,
                                      state="readonly", width=30)
        self.cb_origem.pack(side="left", padx=8)
        Botao(linha, "🔄  Ler disco", self.ler, "acento", pady=4).pack(side="left")
        if permite_pasta:
            Botao(linha, "📂  Abrir pasta VIDEO_TS…", self._escolher_pasta_origem, "normal",
                  pady=4).pack(side="left", padx=8)
        self.lbl_estado = rotulo(self.corpo, "" if opcoes else
                                 "Nenhum leitor de CD/DVD encontrado neste computador.",
                                 fraco=True, anchor="w", justify="left", wraplength=640)
        self.lbl_estado.pack(fill="x", pady=(8, 0))
        self.pasta_origem = None

    def _escolher_pasta_origem(self):
        pasta = filedialog.askdirectory(parent=self, title="Escolha a pasta do DVD (VIDEO_TS)")
        if pasta:
            self.pasta_origem = os.path.normpath(pasta)
            self.var_origem.set(self.pasta_origem)
            self.ler()

    def _origem(self):
        valor = self.var_origem.get()
        if self.pasta_origem and valor == self.pasta_origem:
            return self.pasta_origem
        return valor[:1] if valor else None

    def _seguro(self, func, *a):
        try:
            self.after(0, lambda: self.winfo_exists() and func(*a))
        except (RuntimeError, tk.TclError):
            pass

    def _linha_destino(self, tipo):
        rotulo(self.corpo, "Salvar em", font=(FONTE, 10, "bold")).pack(anchor="w", pady=(14, 4))
        lp = tk.Frame(self.corpo, bg=C["painel"])
        lp.pack(fill="x")
        self.pasta = tk.StringVar(value=_pasta_padrao(tipo))
        ttk.Entry(lp, textvariable=self.pasta).pack(side="left", fill="x", expand=True)
        Botao(lp, "Escolher…", self._escolher_destino, "normal", pady=4).pack(side="left",
                                                                            padx=(8, 0))

    def _escolher_destino(self):
        pasta = filedialog.askdirectory(parent=self, title="Onde salvar?",
                                        initialdir=self.pasta.get())
        if pasta:
            self.pasta.set(os.path.normpath(pasta))

    def _lista(self, altura=8):
        caixa = tk.Frame(self.corpo, bg=C["borda"], padx=1, pady=1)
        caixa.pack(fill="both", expand=True, pady=(10, 0))
        lb = tk.Listbox(caixa, height=altura, width=70, bg=C["card"], fg=C["texto"],
                        selectbackground=C["selecao"], selectforeground="#ffffff",
                        activestyle="none", bd=0, highlightthickness=0, font=(FONTE, 10),
                        selectmode="multiple", exportselection=False)
        lb.pack(fill="both", expand=True)
        return lb


class DialogoDVD(_BaseDisco):
    def __init__(self, pai):
        super().__init__(pai, "Copiar DVD", "Transforma os vídeos do DVD em arquivos que tocam "
                                            "em qualquer aparelho.", "#f59e0b")
        self.titulos = []
        self._linha_origem(permite_pasta=True)
        rotulo(self.corpo, "Títulos do DVD  (clique para marcar/desmarcar)",
               font=(FONTE, 10, "bold")).pack(anchor="w", pady=(12, 0))
        self.lb = self._lista()

        self.formato = tk.StringVar(value="MP4")
        self.qualidade = tk.StringVar(value="Média")
        self.resolucao = tk.StringVar(value="Original")
        self.desentrelacar = tk.BooleanVar(value=True)
        self.nome = tk.StringVar(value="DVD")
        grade = tk.Frame(self.corpo, bg=C["painel"])
        grade.pack(fill="x", pady=(10, 0))
        for i in range(4):
            grade.columnconfigure(i, weight=1, uniform="c")
        formatos = [n for n, f in m.FORMATOS.items() if f["grupo"] == "Vídeo" and n != "GIF"]
        campo(grade, 0, 0, "Nome dos arquivos", ttk.Entry(grade, textvariable=self.nome, width=16))
        campo(grade, 0, 1, "Formato", ttk.Combobox(grade, textvariable=self.formato,
                                                   values=formatos, state="readonly", width=12))
        campo(grade, 0, 2, "Qualidade", ttk.Combobox(grade, textvariable=self.qualidade,
                                                     values=list(m.QUALIDADES), state="readonly",
                                                     width=10))
        campo(grade, 0, 3, "Resolução", ttk.Combobox(grade, textvariable=self.resolucao,
                                                     values=list(m.RESOLUCOES), state="readonly",
                                                     width=14))
        ttk.Checkbutton(self.corpo, text="Corrigir as linhas tremidas do DVD (desentrelaçar) — "
                                         "recomendado", variable=self.desentrelacar).pack(
            anchor="w", pady=(10, 0))
        self._linha_destino("video")
        tk.Label(self.corpo, text="DVDs de filmes comprados têm proteção contra cópia e não são "
                                  "suportados (a lei proíbe quebrar essa proteção).",
                 bg=C["painel"], fg=C["apagado"], font=(FONTE, 8)).pack(anchor="w", pady=(10, 0))
        Botao(self.rodape, "Cancelar", self.destroy, "normal").pack(side="right")
        Botao(self.rodape, "✓  Adicionar à lista", self.confirmar, "acento").pack(side="right",
                                                                                padx=8)
        if self.unidades:
            self.after(200, self.ler)

    def ler(self):
        origem = self._origem()
        if not origem:
            return
        self.lbl_estado.configure(text="Lendo o disco…", fg=C["fraco"])
        self.lb.delete(0, "end")
        raiz = origem if os.path.isdir(origem) and len(origem) > 1 else f"{origem}:\\"
        threading.Thread(target=self._ler_fundo, args=(raiz,), daemon=True).start()

    def _ler_fundo(self, raiz):
        try:
            titulos = dk.titulos_dvd(raiz)
            protegido = dk.dvd_protegido(titulos[0]["vobs"][0])
            nome = os.path.basename(os.path.normpath(raiz)) if len(raiz) > 3 else ""
            if not nome or nome.upper() == "VIDEO_TS":
                letra = raiz[:1]
                nome = next((n for l, n in self.unidades if l == letra and n), "") or \
                    os.path.basename(os.path.dirname(os.path.normpath(raiz))) or "DVD"
            self._seguro(self._mostrar, titulos, protegido, nome, None)
        except Exception as e:
            self._seguro(self._mostrar, [], False, "", str(e))

    def _mostrar(self, titulos, protegido, nome, erro):
        if erro:
            self.lbl_estado.configure(text=erro, fg=C["erro"])
            return
        if protegido:
            self.lbl_estado.configure(text="🔒 Este DVD tem proteção contra cópia (é um DVD "
                                           "comercial). Não é possível copiá-lo.", fg=C["erro"])
            return
        self.titulos = titulos
        self.nome.set(nome or "DVD")
        for i, t in enumerate(titulos):
            extra = "   ← provavelmente o vídeo principal" if i == 0 else ""
            self.lb.insert("end", f"  Título {t['numero']:02d}   ·   "
                                  f"{m.tamanho_legivel(t['tamanho'])}{extra}")
        self.lb.selection_set(0)
        self.lbl_estado.configure(text=f"✔ {len(titulos)} título(s) encontrado(s).",
                                  fg=C["ok"])

    def confirmar(self):
        sel = list(self.lb.curselection())
        if not sel:
            messagebox.showinfo(NOME_APP, "Leia o disco e marque pelo menos um título.",
                                parent=self)
            return
        nome = "".join(ch for ch in self.nome.get().strip() if ch not in '\\/:*?"<>|') or "DVD"
        escolhidos = [self.titulos[i] for i in sel]
        itens = []
        for t in escolhidos:
            sufixo = f" - Título {t['numero']:02d}" if len(escolhidos) > 1 or t is not \
                self.titulos[0] else ""
            op = dict(m.opcoes_padrao(), qualidade=self.qualidade.get(),
                      resolucao=self.resolucao.get(), dvd=True,
                      desentrelacar=self.desentrelacar.get(), nome=nome + sufixo,
                      pasta=self.pasta.get().strip())
            itens.append((t["vobs"], op, t["tamanho"]))
        self.resultado = (self.formato.get(), itens)
        self.destroy()


class DialogoCD(_BaseDisco):
    def __init__(self, pai):
        super().__init__(pai, "Copiar CD de música", "Copia as faixas do CD para o computador.",
                         "#ec4899")
        self.faixas = []
        self._linha_origem(permite_pasta=False)
        rotulo(self.corpo, "Faixas  (clique para marcar/desmarcar)",
               font=(FONTE, 10, "bold")).pack(anchor="w", pady=(12, 0))
        self.lb = self._lista(altura=10)
        sel = tk.Frame(self.corpo, bg=C["painel"])
        sel.pack(fill="x", pady=(6, 0))
        Botao(sel, "Marcar todas", lambda: self.lb.selection_set(0, "end"), "normal",
              pady=3).pack(side="left")
        Botao(sel, "Desmarcar", lambda: self.lb.selection_clear(0, "end"), "normal",
              pady=3).pack(side="left", padx=6)

        self.formato = tk.StringVar(value="MP3")
        self.qualidade = tk.StringVar(value="Alta")
        self.album = tk.StringVar(value="CD de música")
        self.artista = tk.StringVar(value="")
        self.normalizar = tk.BooleanVar(value=False)
        grade = tk.Frame(self.corpo, bg=C["painel"])
        grade.pack(fill="x", pady=(10, 0))
        for i in range(4):
            grade.columnconfigure(i, weight=1, uniform="c")
        campo(grade, 0, 0, "Nome do álbum", ttk.Entry(grade, textvariable=self.album, width=18))
        campo(grade, 0, 1, "Artista (opcional)", ttk.Entry(grade, textvariable=self.artista,
                                                           width=16))
        formatos = [n for n, f in m.FORMATOS.items() if f["grupo"] == "Áudio"]
        campo(grade, 0, 2, "Formato", ttk.Combobox(grade, textvariable=self.formato,
                                                   values=formatos, state="readonly", width=10))
        campo(grade, 0, 3, "Qualidade", ttk.Combobox(grade, textvariable=self.qualidade,
                                                     values=list(m.QUALIDADES), state="readonly",
                                                     width=10), "Alta = 320 kbps")
        ttk.Checkbutton(self.corpo, text="Normalizar volume (todas as faixas no mesmo nível de "
                                         "som)", variable=self.normalizar).pack(anchor="w",
                                                                               pady=(10, 0))
        self._linha_destino("musica")
        rotulo(self.corpo, "Os arquivos ficam numa subpasta com o nome do álbum.", fraco=True,
               font=(FONTE, 8)).pack(anchor="w", pady=(4, 0))
        Botao(self.rodape, "Cancelar", self.destroy, "normal").pack(side="right")
        Botao(self.rodape, "✓  Adicionar à lista", self.confirmar, "acento").pack(side="right",
                                                                                padx=8)
        if self.unidades:
            self.after(200, self.ler)

    def ler(self):
        letra = self._origem()
        if not letra:
            return
        self.lbl_estado.configure(text="Lendo o CD…", fg=C["fraco"])
        self.lb.delete(0, "end")
        threading.Thread(target=self._ler_fundo, args=(letra,), daemon=True).start()

    def _ler_fundo(self, letra):
        try:
            with dk.LeitorCD(letra) as leitor:
                faixas = leitor.faixas()
            rotulo_disco = next((n for l, n in self.unidades if l == letra and n), "")
            self._seguro(self._mostrar, faixas, rotulo_disco, None)
        except Exception as e:
            self._seguro(self._mostrar, [], "", str(e))

    def _mostrar(self, faixas, rotulo_disco, erro):
        if erro:
            self.lbl_estado.configure(text=erro, fg=C["erro"])
            return
        self.faixas = faixas
        if rotulo_disco and rotulo_disco.lower() not in ("audio cd", "cd de áudio"):
            self.album.set(rotulo_disco)
        total = sum(f["segundos"] for f in faixas)
        for f in faixas:
            self.lb.insert("end", f"  Faixa {f['numero']:02d}    {m.seg_para_tempo(f['segundos'])}")
        self.lb.selection_set(0, "end")
        self.lbl_estado.configure(text=f"✔ {len(faixas)} faixa(s), {m.seg_para_tempo(total)} "
                                       "no total.", fg=C["ok"])

    def confirmar(self):
        sel = list(self.lb.curselection())
        if not sel:
            messagebox.showinfo(NOME_APP, "Leia o CD e marque pelo menos uma faixa.", parent=self)
            return
        album = "".join(ch for ch in self.album.get().strip() if ch not in '\\/:*?"<>|') or \
            "CD de música"
        pasta = os.path.join(self.pasta.get().strip(), album)
        itens = []
        for i in sel:
            f = self.faixas[i]
            op = dict(m.opcoes_padrao(), qualidade=self.qualidade.get(),
                      normalizar=self.normalizar.get(), unidade=self._origem(), faixa=f,
                      pasta=pasta, nome=f"{f['numero']:02d} - Faixa {f['numero']:02d}",
                      title=f"Faixa {f['numero']:02d}", album=album,
                      artist=self.artista.get().strip(), track=f"{f['numero']}/{len(self.faixas)}")
            itens.append(op)
        self.resultado = (self.formato.get(), itens)
        self.destroy()

# ---------------------------------------------------------------------------
# Configurações e Sobre
# ---------------------------------------------------------------------------

class DialogoConfig(Dialogo):
    def __init__(self, pai):
        super().__init__(pai, "Configurações", "Ajustes do programa neste computador.")
        self.app = pai
        self.menu = tk.BooleanVar(value=integracao.registrado())

        def card(titulo, var, detalhe, ativo=True):
            c = tk.Frame(self.corpo, bg=C["card"], padx=14, pady=10)
            c.pack(fill="x", pady=(0, 10))
            chk = ttk.Checkbutton(c, text=titulo, variable=var, style="Card.TCheckbutton")
            chk.pack(anchor="w")
            if not ativo:
                chk.state(["disabled"])
            tk.Label(c, text=detalhe, bg=C["card"], fg=C["fraco"], font=(FONTE, 9),
                     justify="left", wraplength=560).pack(anchor="w", padx=(22, 0), pady=(2, 0))

        card("Mostrar \"Converter com Conversor de Vídeo\" no botão direito do Windows",
             self.menu, "Clique com o botão direito em um vídeo, música ou imagem no Explorador "
                        "de Arquivos para abrir direto aqui.\nNo Windows 11, a opção aparece em "
                        "\"Mostrar mais opções\".")
        gpu = pai.gpu
        texto_gpu = f"Detectada: {m.GPUS[gpu]}. Converte MP4, MKV, MOV e H.265 mais rápido." \
            if gpu else ("Nenhuma placa compatível funcionou neste PC (às vezes, atualizar o "
                         "driver da placa de vídeo resolve). O modo normal continua funcionando.")
        card("Usar a placa de vídeo para converter mais rápido", pai.var_gpu, texto_gpu,
             ativo=bool(gpu))

        Botao(self.rodape, "ℹ  Sobre o programa", lambda: DialogoSobre(self).mostrar(),
              "fantasma").pack(side="left")
        Botao(self.rodape, "Fechar", self.aplicar, "acento").pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self.aplicar)

    def aplicar(self):
        try:
            if self.menu.get() and not integracao.registrado():
                integracao.registrar()
            elif not self.menu.get() and integracao.registrado():
                integracao.remover()
            self.app.cfg["menu_contexto"] = self.menu.get()
        except OSError as e:
            messagebox.showerror(NOME_APP, f"Não foi possível alterar o menu do Windows:\n{e}",
                                 parent=self)
        self.app._salvar_cfg()
        self.destroy()


class DialogoSobre(Dialogo):
    CREDITOS = [
        ("FFmpeg", "Conversão de vídeo, áudio e imagem.",
         "Licença LGPL/GPL · código-fonte em ffmpeg.org · versão para Windows de gyan.dev"),
        ("yt-dlp", "Download de vídeos e músicas (instalado só se você usar a aba Baixar).",
         "Licença Unlicense (domínio público) · github.com/yt-dlp/yt-dlp"),
        ("Deno", "Necessário para o YouTube (instalado só se você aceitar).",
         "Licença MIT · github.com/denoland/deno"),
        ("Python e Tk", "Linguagem e janelas do programa.", "Licença PSF · python.org"),
        ("tkinterdnd2", "Arrastar e soltar arquivos.", "Licença MIT · pypi.org/project/tkinterdnd2"),
    ]

    def __init__(self, pai):
        super().__init__(pai, f"{NOME_APP}  v{VERSAO}",
                         "Converte, baixa e copia vídeos, músicas e imagens.")
        rotulo(self.corpo, "Este programa é feito com estas ferramentas gratuitas e de código "
                           "aberto:", justify="left").pack(anchor="w", pady=(0, 8))
        for nome, papel, licenca in self.CREDITOS:
            c = tk.Frame(self.corpo, bg=C["card"], padx=14, pady=8)
            c.pack(fill="x", pady=(0, 6))
            tk.Label(c, text=nome, bg=C["card"], fg=C["texto"],
                     font=(FONTE, 10, "bold")).pack(anchor="w")
            tk.Label(c, text=papel, bg=C["card"], fg=C["fraco"], font=(FONTE, 9)).pack(anchor="w")
            tk.Label(c, text=licenca, bg=C["card"], fg=C["acento_hover"],
                     font=(FONTE, 8)).pack(anchor="w")
        rotulo(self.corpo, "O FFmpeg incluído usa componentes GPL (como o x264). Se você "
                           "distribuir este programa, o código-fonte do FFmpeg pode ser obtido "
                           "em ffmpeg.org.", fraco=True, font=(FONTE, 8), justify="left",
               wraplength=560).pack(anchor="w", pady=(6, 0))
        Botao(self.rodape, "Fechar", self.destroy, "acento").pack(side="right")

# ---------------------------------------------------------------------------
# Tarefas
# ---------------------------------------------------------------------------

class Tarefa:
    def __init__(self, tipo, entradas, formato, op):
        self.tipo = tipo                  # "converter" ou "juntar"
        self.entradas = entradas
        self.formato = formato
        self.op = op
        self.status = "Aguardando"
        self.progresso = 0.0
        self.saida = None
        self.saidas = []
        self.erro = ""
        self.aviso = ""
        self.titulo = ""
        self.velocidade = ""
        self.execucao = None
        try:
            self.tamanho = sum(os.path.getsize(e) for e in entradas)
        except OSError:
            self.tamanho = 0

    @property
    def nome(self):
        if self.tipo == "baixar":
            return "⬇  " + (self.titulo or self.entradas[0])
        if self.tipo == "juntar":
            return f"🔗  Juntar {len(self.entradas)} arquivos  ({os.path.basename(self.entradas[0])}, …)"
        if self.tipo in ("dvd", "cd"):
            return ("📀  " if self.tipo == "dvd" else "💿  ") + self.op["nome"]
        return os.path.basename(self.entradas[0])

    @property
    def resumo_op(self):
        o, partes = self.op, []
        if self.tipo == "baixar":
            if o["modo"] == "video":
                q = o["qualidade_video"]
                if b.QUALIDADES_VIDEO.get(q) not in (None, "max"):
                    partes.append(q)
                if o.get("converter_para"):
                    partes.append(f"→ {o['converter_para']}")
            elif o.get("capa") and o["formato_audio"] not in b.SEM_CAPA:
                partes.append("+capa")
            if o.get("playlist"):
                partes.append("playlist")
            if o.get("legenda"):
                partes.append("+legenda")
            if o.get("normalizar"):
                partes.append("vol=")
            return " ".join(partes)
        if o.get("inicio") or o.get("fim"):
            partes.append(f"✂ {o.get('inicio') or '0'}–{o.get('fim') or 'fim'}")
        if m.RESOLUCOES.get(o.get("resolucao")):
            partes.append(o["resolucao"].split()[0])
        if o.get("tamanho_mb"):
            partes.append(f"≤{o['tamanho_mb']:g}MB")
        if o.get("sem_audio"):
            partes.append("mudo")
        if m.ROTACOES.get(o.get("girar")):
            partes.append("↻")
        if m.fator_velocidade(o) != 1.0:
            partes.append(o["velocidade"].split()[0])
        if o.get("atraso_som"):
            partes.append(f"som {o['atraso_som']:+g}s")
        if o.get("legenda"):
            partes.append("+legenda")
        if o.get("normalizar"):
            partes.append("vol=")
        return " ".join(partes)

# ---------------------------------------------------------------------------
# Janela principal
# ---------------------------------------------------------------------------

class _FFmpegFechou(Exception):
    pass


class App(BaseTk):
    def __init__(self, cfg=None, arquivos=(), recebidos=None):
        super().__init__()
        self.title(NOME_APP)
        self.configure(bg=C["fundo"])
        self.cfg = cfg if cfg is not None else carregar_config()
        self.geometry(self.cfg.get("geometria", "1180x760"))
        self.minsize(1000, 680)
        icone = os.path.join(m.pasta_recursos(), "icone.ico")
        if os.path.isfile(icone):
            try:
                self.iconbitmap(icone)
            except tk.TclError:
                pass
        self._modo_escuro_titulo()
        aplicar_tema(self)

        self.tarefas = {}
        self.convertendo = False
        self.parar = False
        self.trava = threading.Lock()
        self.travas_cd = {}            # uma leitura por vez em cada unidade de CD
        self.grupo_atual = tk.StringVar(value="Vídeo")
        self.gpu = None                # codificador da placa de vídeo que funciona neste PC
        self.var_gpu = tk.BooleanVar(value=self.cfg.get("usar_gpu", True))

        self._cabecalho()
        self._rodape()
        corpo = tk.Frame(self, bg=C["fundo"])
        corpo.pack(fill="both", expand=True)
        self._lateral(corpo)
        self._principal(corpo)
        self._mostrar_grupo("Vídeo")
        self._atualizar_vazio()
        self.protocol("WM_DELETE_WINDOW", self.fechar)

        if not m.FFMPEG:
            messagebox.showerror(NOME_APP, "O componente de conversão (FFmpeg) não foi "
                                           "encontrado.")
        threading.Thread(target=self._detectar_gpu, daemon=True).start()
        if self.cfg.get("menu_contexto"):          # mantém o atalho certo se o .exe mudou de lugar
            threading.Thread(target=integracao.atualizar_se_preciso, daemon=True).start()
        # arquivos vindos do botão direito do Windows
        self.recebidos = recebidos
        self.pendentes = list(arquivos)
        self.after(400, self._verificar_recebidos)

    def _modo_escuro_titulo(self):
        """Barra de título escura no Windows 10/11."""
        if sys.platform != "win32":
            return
        try:
            self.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            valor = ctypes.c_int(1)
            for atributo in (20, 19):
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, atributo, ctypes.byref(valor),
                                                           ctypes.sizeof(valor))
        except Exception:
            pass

    # ------------------------------------------------------------------ layout
    def _cabecalho(self):
        topo = tk.Frame(self, bg=C["painel"], height=64)
        topo.pack(fill="x")
        topo.pack_propagate(False)
        logo = tk.Label(topo, text="▶", bg=C["acento"], fg="#ffffff", font=(FONTE, 14, "bold"),
                        width=2)
        logo.pack(side="left", padx=(18, 10), pady=14)
        caixa = tk.Frame(topo, bg=C["painel"])
        caixa.pack(side="left")
        tk.Label(caixa, text=NOME_APP, bg=C["painel"], fg=C["texto"],
                 font=(FONTE, 13, "bold")).pack(anchor="w")
        tk.Label(caixa, text="Vídeo · Áudio · Imagem · Downloads — conversão 100% no seu PC",
                 bg=C["painel"], fg=C["fraco"], font=(FONTE, 8)).pack(anchor="w")

        direita = tk.Frame(topo, bg=C["painel"])
        direita.pack(side="right", padx=14)
        Botao(direita, "⚙", self.configuracoes, "fantasma", font=("Segoe UI Emoji", 12),
              padx=10).pack(side="right", padx=(2, 0))
        self.btn_pasta = Botao(direita, "📂  Pasta de saída", self.abrir_pasta_saida, "fantasma")
        self.btn_pasta.pack(side="right", padx=2)
        self.btn_limpar = Botao(direita, "Limpar concluídos", self.limpar_concluidos, "fantasma")
        self.btn_limpar.pack(side="right", padx=2)
        self.btn_remover = Botao(direita, "Remover", self.remover, "fantasma")
        self.btn_remover.pack(side="right", padx=2)
        tk.Frame(direita, bg=C["borda"], width=1, height=26).pack(side="right", padx=10)
        self.btn_parar = Botao(direita, "■  Parar", self.cancelar, "perigo")
        self.btn_parar.pack(side="right", padx=4)
        self.btn_parar.habilitar(False)
        self.btn_iniciar = Botao(direita, "▶  Iniciar", self.iniciar, "acento", padx=22)
        self.btn_iniciar.pack(side="right", padx=4)
        tk.Frame(self, bg=C["borda"], height=1).pack(fill="x")

    def _lateral(self, pai):
        lado = tk.Frame(pai, bg=C["painel"], width=300)
        lado.pack(side="left", fill="y")
        lado.pack_propagate(False)

        abas = tk.Frame(lado, bg=C["painel"])
        abas.pack(fill="x", padx=12, pady=(14, 6))
        self.abas = {}
        for i, g in enumerate(("Vídeo", "Áudio", "Imagem", "Baixar", "Disco", "Ferramentas")):
            aba = tk.Frame(abas, bg=C["painel"], cursor="hand2", pady=6)
            aba.grid(row=0, column=i, sticky="ew", padx=1)
            abas.columnconfigure(i, weight=1, uniform="a")
            icone = tk.Label(aba, text=ICONES_GRUPO[g], bg=C["painel"], fg=C["fraco"],
                             font=("Segoe UI Emoji", 13), cursor="hand2")
            nome = tk.Label(aba, text="Extras" if g == "Ferramentas" else g, bg=C["painel"],
                            fg=C["fraco"], font=(FONTE, 8), cursor="hand2")
            icone.pack()
            nome.pack()
            for w in (aba, icone, nome):
                w.bind("<Button-1>", lambda e, g=g: self._mostrar_grupo(g))
            self.abas[g] = (aba, icone, nome)

        self.area_blocos = tk.Frame(lado, bg=C["painel"])
        self.area_blocos.pack(fill="both", expand=True, padx=12, pady=6)
        rotulo(lado, f"v{VERSAO}", fraco=True, font=(FONTE, 8)).pack(side="bottom", pady=8)
        tk.Frame(pai, bg=C["borda"], width=1).pack(side="left", fill="y")

    def _mostrar_grupo(self, grupo):
        for g, (aba, icone, nome) in self.abas.items():
            sel = g == grupo
            fundo = C["card"] if sel else C["painel"]
            aba.configure(bg=fundo)
            icone.configure(bg=fundo, fg=C["acento"] if sel else C["fraco"])
            nome.configure(bg=fundo, fg=C["texto"] if sel else C["fraco"],
                           font=(FONTE, 8, "bold" if sel else "normal"))
        for w in self.area_blocos.winfo_children():
            w.destroy()
        titulo_grupo = {"Ferramentas": "Ferramentas", "Baixar": "Baixar da internet",
                        "Disco": "Copiar CD e DVD"}
        rotulo(self.area_blocos, titulo_grupo.get(grupo, "Converter para…"), fraco=True,
               font=(FONTE, 9, "bold")).pack(anchor="w", pady=(4, 8))
        listas = {"Ferramentas": FERRAMENTAS, "Baixar": DOWNLOADS, "Disco": DISCOS}
        if grupo in listas:
            itens = [(t, d, c, lambda a=a: self.ferramenta(a)) for t, d, c, a in listas[grupo]]
        else:
            itens = [(n, f["dica"], f["cor"], lambda n=n: self.adicionar(n))
                     for n, f in m.FORMATOS.items() if f["grupo"] == grupo]
        colunas = 1 if grupo in listas else 2
        grade = tk.Frame(self.area_blocos, bg=C["painel"])
        grade.pack(fill="x")
        for c in range(colunas):
            grade.columnconfigure(c, weight=1, uniform="b")
        for i, (titulo, dica, cor, cmd) in enumerate(itens):
            Bloco(grade, titulo, dica, cor, cmd, altura=54 if grupo == "Ferramentas" else 62).grid(
                row=i // colunas, column=i % colunas, sticky="ew", padx=3, pady=3)
        if grupo == "Baixar":
            dica = ("Cole um ou vários links, escolha vídeo ou música e o formato.\n\n"
                    "Na primeira vez, o programa instala os componentes de download "
                    "direto do GitHub oficial, com verificação de segurança.\n\n"
                    "Também dá para baixar e já converter (ex.: para AVI, para a TV antiga).")
        elif grupo == "Disco":
            dica = ("Coloque o disco no leitor e escolha o que copiar.\n\n"
                    "DVD: funciona com DVDs sem proteção contra cópia (gravados em casa, "
                    "de festas, de filmadora). DVDs de filmes comprados são protegidos e não "
                    "são suportados.\n\n"
                    "Também dá para abrir uma pasta VIDEO_TS ou uma imagem .ISO "
                    "(clique duas vezes no .ISO para o Windows abrir como disco).")
        if grupo in ("Baixar", "Disco"):
            tk.Label(self.area_blocos, text=dica, bg=C["painel"], fg=C["fraco"],
                     font=(FONTE, 9), justify="left", wraplength=260).pack(anchor="w",
                                                                          pady=(14, 0))

    def _principal(self, pai):
        area = tk.Frame(pai, bg=C["fundo"])
        area.pack(side="left", fill="both", expand=True, padx=16, pady=14)

        # opções gerais
        opc = tk.Frame(area, bg=C["painel"], padx=14, pady=10)
        opc.pack(side="bottom", fill="x", pady=(12, 0))
        self.var_modo = tk.StringVar(value=self.cfg.get("modo", MODO_MANTER))
        self.pasta_outra = self.cfg.get("pasta_outra", "")
        destinos = [DESTINO_SUBPASTA, DESTINO_MESMA] + ([self.pasta_outra] if self.pasta_outra
                                                        else []) + [DESTINO_OUTRA]
        self.var_destino = tk.StringVar(value=self.cfg.get("destino", DESTINO_SUBPASTA))
        if self.var_destino.get() not in destinos:
            self.var_destino.set(DESTINO_SUBPASTA)
        self.var_fim = tk.StringVar(value=self.cfg.get("ao_terminar", FIM_NADA))
        self.var_simult = tk.StringVar(value=str(self.cfg.get("simultaneas", 1)))
        for i, peso in enumerate((3, 3, 2, 1, 2)):
            opc.columnconfigure(i, weight=peso)

        def op(col, texto, widget):
            rotulo(opc, texto, fraco=True, font=(FONTE, 8)).grid(row=0, column=col, sticky="w")
            widget.grid(row=1, column=col, sticky="ew", padx=(0, 10))
            return widget

        op(0, "MODO", ttk.Combobox(opc, textvariable=self.var_modo, state="readonly",
                                   values=[MODO_MANTER, MODO_SUBSTITUIR]))
        self.cb_destino = op(1, "SALVAR EM", ttk.Combobox(opc, textvariable=self.var_destino,
                                                          state="readonly", values=destinos))
        self.cb_destino.bind("<<ComboboxSelected>>", self._destino_mudou)
        op(2, "AO TERMINAR", ttk.Combobox(opc, textvariable=self.var_fim, state="readonly",
                                          values=[FIM_NADA, FIM_PASTA, FIM_DESLIGAR]))
        op(3, "AO MESMO TEMPO", ttk.Combobox(opc, textvariable=self.var_simult, state="readonly",
                                             values=["1", "2", "3", "4"], width=4))
        self.chk_gpu = op(4, "ACELERAR", ttk.Checkbutton(opc, text="⚡ Placa de vídeo",
                                                         variable=self.var_gpu))
        self.chk_gpu.state(["disabled"])
        self.lbl_gpu = rotulo(opc, "verificando…", fraco=True, font=(FONTE, 7))
        self.lbl_gpu.grid(row=2, column=4, sticky="w")

        # tabela de tarefas
        quadro = tk.Frame(area, bg=C["painel"])
        quadro.pack(fill="both", expand=True)
        colunas = ("arquivo", "tamanho", "para", "estado", "saida")
        self.tabela = ttk.Treeview(quadro, columns=colunas, show="headings",
                                   selectmode="extended")
        for col, titulo, larg, anc, est in (
                ("arquivo", "ARQUIVO", 240, "w", True), ("tamanho", "TAMANHO", 80, "e", False),
                ("para", "PARA", 120, "w", False), ("estado", "ESTADO", 200, "w", False),
                ("saida", "RESULTADO", 180, "w", True)):
            self.tabela.heading(col, text=titulo, anchor=anc)
            self.tabela.column(col, width=larg, anchor=anc, stretch=est, minwidth=60)
        self.tabela.tag_configure("ok", foreground=C["ok"])
        self.tabela.tag_configure("erro", foreground=C["erro"])
        self.tabela.tag_configure("rodando", foreground=C["rodando"])
        self.tabela.tag_configure("parado", foreground=C["aviso"])
        rol = ttk.Scrollbar(quadro, orient="vertical", command=self.tabela.yview)
        self.tabela.configure(yscrollcommand=rol.set)
        rol.pack(side="right", fill="y")
        self.tabela.pack(side="left", fill="both", expand=True)
        self.tabela.bind("<Delete>", lambda e: self.remover())
        self.tabela.bind("<Double-1>", self._duplo_clique)
        self.tabela.bind("<Button-3>", self._menu_contexto)

        # tela vazia
        self.vazio = tk.Frame(quadro, bg=C["painel"])
        tk.Label(self.vazio, text="⇩", bg=C["painel"], fg=C["acento"],
                 font=(FONTE, 40)).pack()
        tk.Label(self.vazio, text="Arraste vídeos, músicas ou imagens para cá" if TEM_DND
                 else "Nenhum arquivo na lista", bg=C["painel"], fg=C["texto"],
                 font=(FONTE, 13, "bold")).pack()
        tk.Label(self.vazio, text="ou escolha um formato na barra da esquerda",
                 bg=C["painel"], fg=C["fraco"], font=(FONTE, 10)).pack(pady=(4, 0))

        if TEM_DND:
            for w in (self.tabela, self.vazio, quadro):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._soltou)
            for w in self.vazio.winfo_children():
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._soltou)

        self.menu = tk.Menu(self, tearoff=0, bg=C["card"], fg=C["texto"], bd=0,
                            activebackground=C["acento"], activeforeground="#ffffff",
                            font=(FONTE, 10))
        self.menu.add_command(label="Abrir arquivo convertido", command=self._abrir_saida)
        self.menu.add_command(label="Mostrar na pasta", command=self.abrir_pasta_saida)
        self.menu.add_command(label="Informações da mídia (original)", command=self._info_sel)
        self.menu.add_command(label="Ver erro", command=self._ver_erro)
        self.menu.add_separator()
        self.menu.add_command(label="Converter de novo", command=self._repetir)
        self.menu.add_command(label="Mover para cima", command=lambda: self._mover(-1))
        self.menu.add_command(label="Mover para baixo", command=lambda: self._mover(1))
        self.menu.add_separator()
        self.menu.add_command(label="Remover", command=self.remover)

    def _rodape(self):
        rod = tk.Frame(self, bg=C["painel"], height=34)
        rod.pack(side="bottom", fill="x")
        rod.pack_propagate(False)
        tk.Frame(self, bg=C["borda"], height=1).pack(side="bottom", fill="x")
        self.lbl_status = tk.Label(rod, text="Pronto.", bg=C["painel"], fg=C["fraco"],
                                   font=(FONTE, 9), anchor="w")
        self.lbl_status.pack(side="left", padx=16)
        self.barra_total = ttk.Progressbar(rod, style="Total.Horizontal.TProgressbar",
                                           maximum=100, length=260)
        self.lbl_pct = tk.Label(rod, text="", bg=C["painel"], fg=C["texto"], font=(FONTE, 9, "bold"))
        self.lbl_pct.pack(side="right", padx=(6, 16))
        self.barra_total.pack(side="right", pady=13)

    # ------------------------------------------------------------------ tabela
    def _atualizar_vazio(self):
        if self.tarefas:
            self.vazio.place_forget()
        else:
            self.vazio.place(relx=0.5, rely=0.45, anchor="center")

    def _valores(self, t):
        if t.status == "Convertendo" and t.tipo == "baixar" and t.progresso < 0.1:
            estado = "🌐 Conectando…"
        elif t.status == "Convertendo":
            n = int(t.progresso // 8)
            vel = f"  {t.velocidade}" if t.tipo == "baixar" and t.velocidade and \
                "Unknown" not in t.velocidade else ""
            estado = f"{'█' * n}{'░' * (12 - n)}  {int(t.progresso)}%{vel}"
        else:
            estado = {"Aguardando": "⏳ Aguardando", "Concluído": "✔ Concluído",
                      "Erro": "✖ Erro — clique 2x", "Parado": "■ Parado"}.get(t.status, t.status)
            if t.status == "Concluído" and t.aviso:
                estado += "  ⚠"
        para = t.formato + (f"  {t.resumo_op}" if t.resumo_op else "")
        saidas = getattr(t, "saidas", None) or []
        if len(saidas) > 1:
            saida = f"{len(saidas)} arquivos"
        else:
            saida = os.path.basename(t.saida) if t.saida else ""
        tamanho = m.tamanho_legivel(t.tamanho) if t.tamanho else "—"
        return (t.nome, tamanho, para, estado, saida)

    def _redesenhar(self, iid):
        t = self.tarefas.get(iid)
        if not t or not self.tabela.exists(iid):
            return
        tag = {"Concluído": "ok", "Erro": "erro", "Convertendo": "rodando",
               "Parado": "parado"}.get(t.status, "")
        self.tabela.item(iid, values=self._valores(t), tags=(tag,))

    def _nova_tarefa(self, t):
        iid = self.tabela.insert("", "end", values=self._valores(t))
        self.tarefas[iid] = t
        self._atualizar_vazio()
        return iid

    def _selecionadas(self):
        return [i for i in self.tabela.selection() if i in self.tarefas]

    # ------------------------------------------------------------------ ações
    def adicionar(self, formato, arquivos=(), foco=None, op_extra=None):
        dlg = DialogoAdicionar(self, formato, arquivos, foco)
        if op_extra:
            for k, v in op_extra.items():
                dlg.v[k].set(v)
        r = dlg.mostrar()
        if not r:
            return
        formato, arquivos, op = r
        for a in arquivos:
            self._nova_tarefa(Tarefa("converter", [a], formato, dict(op)))
        self._status(f"{len(self.tarefas)} tarefa(s) na lista. Clique em ▶ Iniciar.")

    def ferramenta(self, acao):
        if acao in ("juntar_video", "juntar_audio"):
            r = DialogoJuntar(self, audio=acao == "juntar_audio").mostrar()
            if r:
                formato, arquivos, op = r
                self._nova_tarefa(Tarefa("juntar", arquivos, formato, op))
                self._status("Tarefa de juntar adicionada. Clique em ▶ Iniciar.")
        elif acao == "comprimir":
            self.adicionar("MP4", foco="tamanho_mb", op_extra={"tamanho_mb": "25"})
        elif acao == "cortar":
            self.adicionar("MP4", foco="inicio")
        elif acao == "extrair":
            self.adicionar("MP3")
        elif acao == "gif":
            self.adicionar("GIF", op_extra={"fim": "00:00:10"})
        elif acao in ("baixar_video", "baixar_musica"):
            self.baixar("video" if acao == "baixar_video" else "audio")
        elif acao == "dvd":
            r = DialogoDVD(self).mostrar()
            if r:
                formato, itens = r
                for vobs, op, _ in itens:
                    self._nova_tarefa(Tarefa("dvd", vobs, formato, op))
                self._status(f"{len(itens)} título(s) do DVD na lista. Clique em ▶ Iniciar.")
        elif acao == "cd":
            r = DialogoCD(self).mostrar()
            if r:
                formato, itens = r
                for op in itens:
                    self._nova_tarefa(Tarefa("cd", [op["unidade"] + ":"], formato, op))
                self._status(f"{len(itens)} faixa(s) do CD na lista. Clique em ▶ Iniciar.")
        elif acao == "info":
            arq = filedialog.askopenfilename(title="Escolha um arquivo",
                                             filetypes=tipos_arquivo())
            if arq:
                DialogoInfo(self, arq).mostrar()

    def configuracoes(self):
        DialogoConfig(self).mostrar()

    def _detectar_gpu(self):
        gpu = m.detectar_gpu()

        def mostrar():
            self.gpu = gpu
            if gpu:
                self.chk_gpu.state(["!disabled"])
                self.lbl_gpu.configure(text=m.GPUS[gpu])
            else:
                self.var_gpu.set(False)
                self.lbl_gpu.configure(text="não disponível neste PC")
        self._ui(mostrar)

    def _verificar_recebidos(self):
        """Arquivos enviados pelo botão direito do Windows (com o programa já aberto)."""
        if self.recebidos is not None:
            try:
                while True:
                    self.pendentes += self.recebidos.get_nowait()
                    self._trazer_para_frente()
            except queue.Empty:
                pass
        livre = self.grab_current() is None and not self.convertendo
        if self.pendentes and livre:
            # espera um instante para juntar vários arquivos selecionados de uma vez
            if getattr(self, "_esperando", False):
                arquivos = [os.path.normpath(a) for a in dict.fromkeys(self.pendentes)
                            if os.path.isfile(a)]
                self.pendentes, self._esperando = [], False
                if arquivos:
                    self.adicionar(formato_sugerido(arquivos), arquivos)
            else:
                self._esperando = True
                self.after(600, self._verificar_recebidos)
                return
        self.after(300, self._verificar_recebidos)

    def _trazer_para_frente(self):
        try:
            self.deiconify()
            self.lift()
            self.attributes("-topmost", True)
            self.after(200, lambda: self.attributes("-topmost", False))
            self.focus_force()
        except tk.TclError:
            pass

    def _soltou(self, evento):
        arquivos = [os.path.normpath(c) for c in self.tk.splitlist(evento.data)
                    if os.path.isfile(c)]
        if arquivos and not self.convertendo:
            self.after(10, lambda: self.adicionar(formato_sugerido(arquivos), arquivos))
        return evento.action

    def remover(self):
        for iid in self._selecionadas():
            if self.tarefas[iid].status == "Convertendo":
                continue
            self.tabela.delete(iid)
            del self.tarefas[iid]
        self._atualizar_vazio()

    def limpar_concluidos(self):
        alvo = [i for i, t in self.tarefas.items() if t.status == "Concluído"]
        if not alvo and not self.convertendo:
            alvo = [i for i, t in self.tarefas.items() if t.status != "Convertendo"]
            if alvo and not messagebox.askyesno(NOME_APP, "Nenhuma tarefa concluída. "
                                                          "Limpar a lista inteira?"):
                return
        for iid in alvo:
            self.tabela.delete(iid)
            del self.tarefas[iid]
        self._atualizar_vazio()

    def _mover(self, delta):
        for iid in self._selecionadas()[:1]:
            self.tabela.move(iid, "", self.tabela.index(iid) + delta)

    def _repetir(self):
        for iid in self._selecionadas():
            t = self.tarefas[iid]
            if t.status != "Convertendo":
                t.status, t.progresso, t.erro, t.saida, t.saidas = "Aguardando", 0, "", None, []
                self._redesenhar(iid)

    def _menu_contexto(self, ev):
        iid = self.tabela.identify_row(ev.y)
        if iid:
            if iid not in self.tabela.selection():
                self.tabela.selection_set(iid)
            self.menu.tk_popup(ev.x_root, ev.y_root)

    def _duplo_clique(self, ev):
        iid = self.tabela.identify_row(ev.y)
        t = self.tarefas.get(iid)
        if not t:
            return
        if t.status == "Erro":
            self._ver_erro()
        elif t.status == "Concluído":
            self._abrir_saida()

    def _abrir_saida(self):
        for iid in self._selecionadas():
            t = self.tarefas[iid]
            if t.saida and os.path.exists(t.saida):
                os.startfile(t.saida)
                return

    def _ver_erro(self):
        for iid in self._selecionadas():
            t = self.tarefas[iid]
            if t.erro:
                DialogoTexto(self, "O que deu errado", t.erro[-3000:]).mostrar()
                return

    def _info_sel(self):
        for iid in self._selecionadas():
            t = self.tarefas[iid]
            arq = t.entradas[0] if os.path.isfile(t.entradas[0]) else t.saida
            if arq and os.path.isfile(arq):
                DialogoInfo(self, arq).mostrar()
            return

    # ------------------------------------------------------------------ download
    def baixar(self, modo):
        if not b.instalado():
            r = DialogoComponentes(self).mostrar()
            if not r:
                return
            passos = [("Baixando o yt-dlp do GitHub oficial…", b.instalar_ytdlp)]
            if r["deno"] and not b.deno_instalado():
                passos.append(("Baixando o Deno do GitHub oficial…", b.instalar_deno))
            if not DialogoProgresso(self, "Instalando componentes", passos).mostrar():
                return
            self.cfg["ultima_verificacao"] = hoje()
        r = DialogoBaixar(self, modo, self.cfg).mostrar()
        self._salvar_cfg()
        if not r:
            return
        links, op = r
        if op["modo"] == "video":
            rotulo_fmt = "⬇ MKV" if b.QUALIDADES_VIDEO[op["qualidade_video"]] == "max" else "⬇ MP4"
        else:
            rotulo_fmt = "⬇ " + op["formato_audio"].split()[0]
        for link in links:
            self._nova_tarefa(Tarefa("baixar", [link], rotulo_fmt, dict(op)))
        self._status(f"{len(links)} download(s) na lista. Clique em ▶ Iniciar.")

    def _executar_download(self, iid, t):
        t.status, t.progresso, t.velocidade, t.aviso = "Convertendo", 0.0, "", ""
        self._ui(self._redesenhar, iid)

        def progresso(pct, vel):
            t.progresso, t.velocidade = pct, vel
            self._ui(self._redesenhar, iid)

        def titulo(nome, item, total):
            t.titulo = nome if total <= 1 else f"{nome}   ({item} de {total})"
            self._ui(self._redesenhar, iid)

        t.execucao = b.Download(t.entradas[0], t.op, progresso, titulo)
        ok, msg = t.execucao.rodar()
        arquivos = [a for a in t.execucao.arquivos if os.path.isfile(a)]
        t.execucao = None
        if self.parar:
            t.status = "Parado"
            self._ui(self._redesenhar, iid)
            return False
        if not ok:
            t.status, t.erro = "Erro", msg
            self._ui(self._redesenhar, iid)
            return False
        t.saidas = arquivos
        t.saida = arquivos[-1] if arquivos else None
        t.tamanho = sum(os.path.getsize(a) for a in arquivos)
        t.aviso = t.erro = msg
        if len(arquivos) > 1:
            t.titulo = f"Playlist: {os.path.basename(os.path.dirname(arquivos[0]))} " \
                       f"({len(arquivos)} itens)"
        gravar = t.op.get("legenda") and t.op.get("legenda_gravar")
        t.status, t.progresso = "Concluído", 100.0
        self._ui(self._redesenhar, iid)
        if gravar and arquivos:
            # grava a legenda na imagem: converte (para o formato escolhido ou MP4)
            com_leg = [a for a in arquivos if m.legendas_do_video(a)]
            sem_leg = [a for a in arquivos if a not in com_leg]
            extra = dict(legenda="auto", legenda_modo="gravar", apagar_legenda=True)
            if com_leg:
                self._encadear(com_leg, t.op.get("converter_para") or "MP4", extra)
            if sem_leg and t.op.get("converter_para"):
                self._encadear(sem_leg, t.op["converter_para"])
        elif t.op.get("converter_para") and arquivos:
            self._encadear(arquivos, t.op["converter_para"])
        return True

    def _encadear(self, arquivos, formato, extra=None):
        """Cria tarefas de conversão para os arquivos baixados e põe na fila atual."""
        pronto = threading.Event()

        def criar():
            try:
                for a in arquivos:
                    op = dict(m.opcoes_padrao(), pasta=os.path.dirname(a), apagar_origem=True,
                              **(extra or {}))
                    iid = self._nova_tarefa(Tarefa("converter", [a], formato, op))
                    with self.trava:
                        self.fila.append(iid)
                        self.lote.append(iid)
            finally:
                pronto.set()

        self._ui(criar)
        pronto.wait(timeout=10)

    def abrir_pasta_saida(self):
        ids = self._selecionadas() or list(self.tabela.get_children())
        for iid in ids:
            t = self.tarefas.get(iid)
            if t and t.saida and os.path.exists(t.saida):
                abrir_no_explorer(t.saida)
                return
        for iid in ids:
            t = self.tarefas.get(iid)
            if t and t.tipo == "baixar":
                abrir_no_explorer(t.op["pasta"], selecionar=False)
                return
            if t:
                pasta = self._pasta_destino(t.entradas[0], self.var_destino.get())
                abrir_no_explorer(pasta if os.path.isdir(pasta) else
                                  os.path.dirname(t.entradas[0]), selecionar=False)
                return
        messagebox.showinfo(NOME_APP, "A lista está vazia.")

    def _destino_mudou(self, _=None):
        if self.var_destino.get() != DESTINO_OUTRA:
            return
        pasta = filedialog.askdirectory(title="Onde salvar os arquivos convertidos?")
        if pasta:
            self.pasta_outra = os.path.normpath(pasta)
            self.cb_destino.configure(values=[DESTINO_SUBPASTA, DESTINO_MESMA, self.pasta_outra,
                                              DESTINO_OUTRA])
            self.var_destino.set(self.pasta_outra)
        else:
            self.var_destino.set(DESTINO_SUBPASTA)

    @staticmethod
    def _pasta_destino(entrada, destino):
        origem = os.path.dirname(entrada)
        if destino == DESTINO_SUBPASTA:
            return os.path.join(origem, "Convertidos")
        if destino in (DESTINO_MESMA, DESTINO_OUTRA):
            return origem
        return destino

    def _status(self, texto):
        self.lbl_status.configure(text=texto)

    # ------------------------------------------------------------------ conversão
    def _ui(self, func, *args):
        self.after(0, lambda: func(*args))

    def iniciar(self):
        if self.convertendo:
            return
        if not m.FFMPEG:
            messagebox.showerror(NOME_APP, "FFmpeg não encontrado.")
            return
        fila = [iid for iid in self.tabela.get_children()
                if self.tarefas[iid].status in ("Aguardando", "Erro", "Parado")]
        if not fila:
            messagebox.showinfo(NOME_APP, "Não há nada para converter.\n\nEscolha um formato à "
                                          "esquerda ou arraste arquivos para a lista.")
            return
        modo = self.var_modo.get()
        if modo == MODO_SUBSTITUIR and any(self.tarefas[i].tipo == "converter" for i in fila):
            if not messagebox.askyesno("Substituir originais?",
                                       "Depois de convertidos, os arquivos originais serão "
                                       "enviados para a Lixeira.\n\nDeseja continuar?"):
                return
        self._salvar_cfg()
        self.parar = False
        self.convertendo = True
        self.btn_iniciar.habilitar(False)
        self.btn_parar.habilitar(True)
        for iid in fila:
            t = self.tarefas[iid]
            t.status, t.progresso, t.erro = "Aguardando", 0.0, ""
            self._redesenhar(iid)

        self.fila = list(fila)
        self.lote = list(fila)
        self.resultados = {"ok": 0, "erro": 0}
        n = min(int(self.var_simult.get() or 1), len(fila))
        self.trabalhando = n
        opcoes = (modo, self.var_destino.get())
        for _ in range(n):
            threading.Thread(target=self._trabalhador, args=opcoes, daemon=True).start()
        self._tique()

    def _trabalhador(self, modo, destino):
        while not self.parar:
            with self.trava:
                if not self.fila:
                    break
                iid = self.fila.pop(0)
            t = self.tarefas.get(iid)
            if t is None:
                continue
            ok = self._executar(iid, t, modo, destino)
            with self.trava:
                if ok:
                    self.resultados["ok"] += 1
                elif t.status == "Erro":
                    self.resultados["erro"] += 1
        with self.trava:
            self.trabalhando -= 1
            ultimo = self.trabalhando == 0
        if ultimo:
            self._ui(self._terminou)

    def _executar(self, iid, t, modo, destino):
        if t.tipo == "baixar":
            return self._executar_download(iid, t)
        t.status, t.progresso, t.aviso, t.erro = "Convertendo", 0.0, "", ""
        self._ui(self._redesenhar, iid)
        temp = None
        pasta_leg = None
        try:
            if t.tipo != "cd":
                for e in t.entradas:
                    if not os.path.exists(e):
                        raise ValueError(f"O arquivo não existe mais:\n{e}")
            fmt = m.FORMATOS[t.formato]
            pasta = t.op.get("pasta") or self._pasta_destino(t.entradas[0], destino)
            os.makedirs(pasta, exist_ok=True)
            base = t.op.get("nome") if t.tipo in ("juntar", "dvd", "cd") else \
                os.path.splitext(os.path.basename(t.entradas[0]))[0]
            with self.trava:     # reserva um nome temporário único
                temp = m.nome_livre(pasta, base + ".convertendo", fmt["ext"])
                open(temp, "wb").close()

            op = dict(t.op)
            usar_gpu = bool(self.gpu and self.var_gpu.get() and fmt.get("gpu_codec"))
            if usar_gpu:
                op["gpu"] = self.gpu
            cwd, alimentar = None, None
            legenda_usada = None
            if t.tipo == "converter" and op.get("legenda"):
                leg = m.achar_legenda(t.entradas[0]) if op["legenda"] == "auto" else op["legenda"]
                if leg and os.path.isfile(leg):
                    pasta_leg = tempfile.mkdtemp(prefix="legenda_")
                    op["legenda_local"] = m.preparar_legenda(leg, pasta_leg)
                    cwd = pasta_leg
                    legenda_usada = leg
                elif op["legenda"] == "auto":
                    self._avisar(t, "Não encontrei uma legenda com o mesmo nome do vídeo "
                                    "(ex.: filme.srt). O vídeo foi convertido sem legenda.")
                else:
                    raise ValueError(f"O arquivo de legenda não existe mais:\n{op['legenda']}")

            def montar(op):
                if t.tipo == "juntar":
                    return m.comando_juntar(t.entradas, temp, t.formato, op)
                if t.tipo == "cd":
                    return m.comando_cd(temp, t.formato, op, op["faixa"]["segundos"])
                if t.tipo == "dvd":
                    if not hasattr(t, "info_dvd"):
                        t.info_dvd = dk.info_dvd(t.entradas)
                    return m.comando_converter(dk.entrada_dvd(t.entradas), temp, t.formato, op,
                                               t.info_dvd)
                return m.comando_converter(t.entradas[0], temp, t.formato, op)

            if t.tipo == "cd":
                alimentar = self._alimentador_cd(t)

            def progresso(pct, vel):
                t.progresso = pct
                self._ui(self._redesenhar, iid)

            def rodar(op):
                cmd, dur = montar(op)
                t.execucao = m.Execucao(cmd, dur, progresso, cwd=cwd, alimentar=alimentar)
                resultado = t.execucao.rodar()
                t.execucao = None
                return resultado

            ok, erro = rodar(op)
            if not ok and usar_gpu and not self.parar:
                # a placa de vídeo falhou com este arquivo: tenta de novo no modo normal
                op.pop("gpu", None)
                t.progresso = 0.0
                ok, erro = rodar(op)
                if ok:
                    self._avisar(t, "A placa de vídeo não conseguiu converter este arquivo; "
                                    "foi convertido no modo normal.")
            if self.parar:
                m.apagar(temp)
                t.status = "Parado"
                self._ui(self._redesenhar, iid)
                return False
            if not ok:
                raise RuntimeError(erro)
            if t.tipo == "cd" and getattr(t, "setores_ruins", 0):
                self._avisar(t, f"O CD tinha {t.setores_ruins} trecho(s) ilegível(is) (riscos); "
                                "eles ficaram em silêncio.")
            if t.op.get("apagar_origem"):          # arquivo baixado só para ser convertido
                os.remove(t.entradas[0])
                if t.op.get("apagar_legenda") and legenda_usada:
                    for arq in m.legendas_do_video(t.entradas[0]):
                        m.apagar(arq)
            elif modo == MODO_SUBSTITUIR and t.tipo == "converter":
                m.mandar_para_lixeira(t.entradas[0])
            with self.trava:
                final = m.nome_livre(pasta, base, fmt["ext"])
                os.replace(temp, final)
            t.saida, t.status, t.progresso = final, "Concluído", 100.0
            self._ui(self._redesenhar, iid)
            return True
        except Exception as e:
            m.apagar(temp)
            t.status, t.erro = "Erro", str(e) or e.__class__.__name__
            self._ui(self._redesenhar, iid)
            return False
        finally:
            if pasta_leg:
                shutil.rmtree(pasta_leg, ignore_errors=True)

    @staticmethod
    def _avisar(t, texto):
        t.aviso = "\n".join(x for x in (t.aviso, texto) if x)
        t.erro = t.aviso            # o "ver detalhes" mostra os avisos

    def _alimentador_cd(self, t):
        """Lê a faixa do CD e entrega o áudio ao FFmpeg (um leitor de cada vez por unidade)."""
        letra = t.op["unidade"]
        with self.trava:
            trava = self.travas_cd.setdefault(letra, threading.Lock())

        def alimentar(processo):
            with trava:
                with dk.LeitorCD(letra) as leitor:
                    destino = processo.stdin.buffer if hasattr(processo.stdin, "buffer") \
                        else processo.stdin

                    def escrever(dados):
                        try:
                            destino.write(dados)
                        except (BrokenPipeError, OSError, ValueError):
                            raise _FFmpegFechou()

                    try:
                        dk.copiar_faixa(leitor, t.op["faixa"], escrever,
                                        cancelado=lambda: self.parar or processo.poll() is not None)
                        destino.flush()
                    except _FFmpegFechou:
                        return            # o FFmpeg parou; o erro dele é que vale
                    t.setores_ruins = getattr(leitor, "setores_com_erro", 0)
        return alimentar

    def _tique(self):
        """Atualiza a barra de progresso geral enquanto converte."""
        if not self.convertendo:
            return
        tarefas = [self.tarefas[i] for i in self.lote if i in self.tarefas]
        if tarefas:
            pct = sum(100 if t.status == "Concluído" else t.progresso for t in tarefas) / len(tarefas)
            self.barra_total.configure(value=pct)
            self.lbl_pct.configure(text=f"{int(pct)}%")
            feitas = sum(t.status in ("Concluído", "Erro") for t in tarefas)
            rodando = [t for t in tarefas if t.status == "Convertendo"]
            nome = f" — {rodando[0].nome}" if len(rodando) == 1 else \
                (f" — {len(rodando)} ao mesmo tempo" if rodando else "")
            self._status(f"Processando {feitas + 1 if rodando else feitas} de {len(tarefas)}{nome}")
        self.after(300, self._tique)

    def _terminou(self):
        self.convertendo = False
        self.btn_iniciar.habilitar(True)
        self.btn_parar.habilitar(False)
        ok, erro = self.resultados["ok"], self.resultados["erro"]
        if self.parar:
            self.barra_total.configure(value=0)
            self.lbl_pct.configure(text="")
            self._status(f"Parado. {ok} concluída(s).")
            return
        self.barra_total.configure(value=100)
        self.lbl_pct.configure(text="100%")
        msg = f"Pronto! {ok} concluída(s)" + (f", {erro} com erro." if erro else ".")
        self._status(msg)
        self.bell()

        acao = self.var_fim.get()
        if acao == FIM_DESLIGAR and ok:
            self._desligar()
            return
        if acao == FIM_PASTA and ok:
            self.abrir_pasta_saida()
        if erro:
            messagebox.showwarning(NOME_APP, msg + "\n\nDê um clique duplo na linha vermelha "
                                                   "para ver o motivo.")

    def _desligar(self):
        subprocess.run(["shutdown", "/s", "/t", "60", "/c",
                        "Conversões concluídas. O computador será desligado em 1 minuto."],
                       creationflags=m.SEM_JANELA)
        if messagebox.askyesno(NOME_APP, "Tudo convertido! O computador vai desligar em "
                                         "1 minuto.\n\nDeseja CANCELAR o desligamento?"):
            subprocess.run(["shutdown", "/a"], creationflags=m.SEM_JANELA)
            self._status("Desligamento cancelado.")

    def cancelar(self):
        if not self.convertendo:
            return
        self.parar = True
        for t in list(self.tarefas.values()):
            if t.execucao:
                t.execucao.cancelar()
        self._status("Parando…")

    # ------------------------------------------------------------------ fechar
    def _salvar_cfg(self):
        self.cfg.update(modo=self.var_modo.get(), destino=self.var_destino.get(),
                        pasta_outra=self.pasta_outra, ao_terminar=self.var_fim.get(),
                        simultaneas=int(self.var_simult.get() or 1),
                        usar_gpu=self.var_gpu.get())
        if self.state() == "normal":
            self.cfg["geometria"] = self.geometry()
        salvar_config(self.cfg)

    def fechar(self):
        if self.convertendo and not messagebox.askyesno(
                "Sair?", "Ainda há conversões em andamento. Deseja parar e sair?"):
            return
        self.cancelar()
        self._salvar_cfg()
        self.destroy()


if __name__ == "__main__":
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    config = carregar_config()
    abertos = [a for a in sys.argv[1:] if os.path.isfile(a)]
    if abertos and integracao.enviar_para_aberto(abertos, config):
        sys.exit(0)                      # já estava aberto: os arquivos foram para lá
    fila_recebidos = queue.Queue()
    if integracao.escutar(config, fila_recebidos.put) is None and abertos:
        # outro está abrindo agora mesmo (vários arquivos no botão direito): tenta entregar
        import time
        for _ in range(20):
            time.sleep(0.25)
            if integracao.enviar_para_aberto(abertos, config):
                sys.exit(0)
    salvar_config(config)                # guarda a chave de comunicação entre janelas
    App(config, abertos, fila_recebidos).mainloop()
