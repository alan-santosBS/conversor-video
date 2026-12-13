# Gera o ConversorDeVideo.exe (um arquivo só, com o FFmpeg embutido).
# Uso: abra o PowerShell nesta pasta e rode:  .\gerar_exe.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

python -m pip install --quiet --upgrade pyinstaller imageio-ffmpeg pillow tkinterdnd2

New-Item -ItemType Directory -Force build | Out-Null
$ffmpeg = python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
Copy-Item $ffmpeg build\ffmpeg.exe -Force

# Ícone simples gerado na hora
python -c @"
from PIL import Image, ImageDraw
img = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((8, 8, 248, 248), 48, fill=(91, 140, 255))
d.polygon([(96, 64), (96, 192), (196, 128)], fill='white')
img.save('build/icone.ico', sizes=[(256, 256), (64, 64), (48, 48), (32, 32), (16, 16)])
"@

python -m PyInstaller --noconfirm --onefile --windowed `
    --name ConversorDeVideo `
    --icon build\icone.ico `
    --add-binary "build\ffmpeg.exe;." `
    --add-data "build\icone.ico;." `
    --exclude-module imageio_ffmpeg `
    --collect-all tkinterdnd2 `
    conversor.pyw

Write-Host "`nPronto! O programa foi gerado em: $PSScriptRoot\dist\ConversorDeVideo.exe"
