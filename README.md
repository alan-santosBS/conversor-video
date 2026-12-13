# 🎬 Conversor de Vídeo

Programa para Windows que **converte vídeos, músicas e imagens**, **baixa vídeos e músicas da internet** e **copia CDs e DVDs**, tudo no seu próprio computador, sem sites de conversão duvidosos.

Inspirado no antigo **FormatFactory**, com visual moderno (tema escuro) e pensado para quem baixa vídeos, coloca no pen drive e quer assistir em qualquer aparelho (TV, celular, carro, DVD player…).

> ✅ 100% offline para converter · ✅ não precisa instalar · ✅ não precisa de administrador · ✅ não envia nenhum dado seu

---

## ✨ O que ele faz

### Converter
| Tipo | Formatos |
|---|---|
| **Vídeo** | MP4, MKV, MP4 H.265 (arquivo menor), AVI, MOV, WMV, WEBM, 3GP, GIF |
| **Áudio** | MP3, M4A, WAV, FLAC, OGG, WMA |
| **Imagem** | JPG, PNG, WEBP, BMP, ICO, TIFF |

- **Copiar e converter** (o original fica intacto) ou **converter e substituir** (o original vai para a Lixeira).
- Vários arquivos de uma vez, arrastando para a janela, com até 4 conversões ao mesmo tempo.
- Ajustes opcionais: qualidade, resolução, cortar trecho, girar, volume, remover o som, tamanho máximo em MB.
- **Legendas** (`.srt`, `.ass`, `.vtt`): gravadas na imagem (aparecem em qualquer TV) ou como faixa que liga/desliga.
- **Normalizar volume**: deixa tudo no mesmo nível de som.
- **Velocidade**: de 0,25x (câmera lenta) a 4x, e **sincronizar o som** quando ele está adiantado ou atrasado.
- **Placa de vídeo** ⚡: usa a GPU (NVIDIA, Intel, AMD ou pelo Windows) para converter mais rápido; se falhar, volta sozinho para o modo normal.

### Ferramentas
Juntar vídeos/áudios, comprimir, cortar, extrair áudio, vídeo → GIF e ver informações da mídia.

### Baixar da internet
- Cole links do YouTube, Instagram, TikTok, X e [outros sites suportados pelo yt-dlp](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md).
- **Vídeo** (escolhendo a qualidade, com opção de já converter, ex.: para AVI) ou **música** (MP3, M4A, FLAC…, com ou sem capa e informações).
- Playlists inteiras e legenda em português (quando o vídeo tiver).

### Copiar CD e DVD
- **DVD → MP4/MKV/…**: lê o disco, uma pasta `VIDEO_TS` ou um `.ISO` montado. Só DVDs **sem proteção contra cópia** (gravados em casa, de festas, filmadoras). DVDs comerciais protegidos não são suportados.
- **CD de música → MP3/FLAC/…**: copia as faixas com nome do álbum, artista e número da faixa.

### Integração com o Windows
- Opção **"Converter com Conversor de Vídeo"** no botão direito do Explorador de Arquivos (liga/desliga em ⚙ Configurações).

---

## 🚀 Como usar (para quem só quer o programa)

1. Baixe o `ConversorDeVideo.exe` na página de [Releases](../../releases) do repositório.
2. Dê dois cliques. Pronto: o FFmpeg já vem dentro do `.exe`, não precisa instalar nada.

> O Windows pode mostrar o aviso "O Windows protegeu o computador" por ser um programa sem assinatura digital. Clique em **Mais informações → Executar assim mesmo**.

Na primeira vez que usar a aba **Baixar**, o programa pergunta se pode instalar os componentes de download (yt-dlp e Deno). Eles vêm **somente do GitHub oficial** de cada projeto, com verificação de integridade (SHA-256), e só são atualizados quando você clica em atualizar.

---

## 🛠️ Como rodar pelo código-fonte

### Requisitos
- Windows 10 ou 11
- [Python 3.10 ou mais novo](https://www.python.org/downloads/) (marque **"Add Python to PATH"** na instalação)

### Passo a passo
```powershell
git clone https://github.com/alan-santosBS/conversor-video.git
cd conversor-video
python -m pip install imageio-ffmpeg tkinterdnd2
python conversor.pyw
```

- `imageio-ffmpeg` traz o FFmpeg (obrigatório). Se você já tem o `ffmpeg` no PATH, ele também funciona.
- `tkinterdnd2` habilita o arrastar e soltar (opcional: sem ele, o programa abre normalmente, só sem essa função).

### Gerar o `.exe`
```powershell
powershell -ExecutionPolicy Bypass -File .\gerar_exe.ps1
```
O script instala o que falta (PyInstaller, Pillow…), cria o ícone e gera `dist\ConversorDeVideo.exe` (~55 MB, com o FFmpeg embutido). As pastas `build\` e `dist\` não vão para o Git.

---

## 📁 Estrutura do projeto

| Arquivo | O que tem |
|---|---|
| `conversor.pyw` | Janela principal e todas as telas (Tkinter) |
| `motor.py` | Conversão com FFmpeg: formatos, comandos, legendas, placa de vídeo, progresso |
| `baixador.py` | Downloads com yt-dlp, instalação e atualização segura dos componentes |
| `disco.py` | Leitura de DVD (VIDEO_TS) e de CD de música (acesso direto pelo Windows) |
| `integracao.py` | Menu do botão direito do Windows e "instância única" (arquivos vão para a janela aberta) |
| `gerar_exe.ps1` | Gera o `.exe` portátil com o PyInstaller |
| `requirements.txt` | Dependências do Python |

Onde o programa guarda as coisas no seu PC:
- Configurações: `%APPDATA%\ConversorDeVideo\config.json`
- Componentes de download (yt-dlp, Deno): `%LOCALAPPDATA%\ConversorDeVideo\componentes`

---

## ⚖️ Uso responsável

Baixe apenas conteúdo que você tem direito de usar (uso pessoal) e não redistribua conteúdo de terceiros. A cópia de DVD funciona somente com discos sem proteção: este projeto não quebra proteções contra cópia.

## 🙏 Créditos

Este programa é feito com estas ferramentas gratuitas e de código aberto:

- [FFmpeg](https://ffmpeg.org) — conversão (LGPL/GPL; versão para Windows de [gyan.dev](https://www.gyan.dev/ffmpeg/builds/), via [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg))
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) — downloads (Unlicense)
- [Deno](https://github.com/denoland/deno) — necessário para o YouTube (MIT)
- [Python](https://www.python.org) e Tk — linguagem e janelas (PSF)
- [tkinterdnd2](https://pypi.org/project/tkinterdnd2/) — arrastar e soltar (MIT)

> O `.exe` inclui o FFmpeg com componentes GPL (como o x264). Ao distribuir o `.exe`, o código-fonte do FFmpeg fica disponível em [ffmpeg.org](https://ffmpeg.org/download.html).

## 📄 Licença

Este projeto está sob a licença **GNU General Public License v3.0 (GPL-3.0)**. Veja o arquivo [LICENSE](LICENSE).

Em resumo: você pode usar, estudar, modificar e distribuir este programa, desde que versões modificadas também sejam distribuídas com o código aberto, sob a mesma licença e mantendo os créditos.
