# 🎬 Media Studio Salesópolis

Aplicação em **Streamlit** para descarregar vídeos e áudios (**MP4** e **MP3**), extrair legendas, gerar transcrições integrais em **TXT** (via legendas ou `faster-whisper`) e converter ficheiros locais de áudio e vídeo com **FFmpeg / FFprobe**.

> ⚠️ **Aviso de utilização:** Utilize este projeto apenas com materiais para os quais tenha permissão de descarga, transcrição ou conversão. Reveja sempre o texto transcrito, pois podem ocorrer falhas no reconhecimento automático.

---

## ✨ Funcionalidades

* **Descarga por URL (`yt-dlp`):** gera **MP4** (com junção/conversão) ou **MP3** (192 kbps).
* **Transcrição em TXT:** modos *Automático: legendas e depois IA*, *Apenas legendas* ou *Apenas IA*, com modelos `faster-whisper` (`tiny`, `base`, `small`, `medium`, `large-v3`), opção de transcrição integral e seleção de idioma (`pt`, `en`, `es` ou automático).
* **Conversor local (`conversor_media.py`):** converte entre `MP4`, `MKV`, `AVI`, `MOV`, `WEBM` e extrai/converte `MP3`, `WAV`, `FLAC`, `AAC`, `OGG`, com envio direto do ficheiro gerado no estúdio.

---

## 🛠️ Instalação

### 1. Instalar o FFmpeg (obrigatório)

O **FFmpeg** (incluindo `ffprobe`) é necessário para conversão de formatos, extração de áudio e processamento de multimédia:

```bash
# Ubuntu / Debian
sudo apt update && sudo apt install -y ffmpeg

# macOS (Homebrew)
brew install ffmpeg

# Windows (winget)
winget install Gyan.FFmpeg
```

### 2. Clonar o repositório e instalar dependências Python

```bash
git clone https://github.com/LPSS10/Media_Studio_Salesopolis.git
cd Media_Studio_Salesopolis

python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows (PowerShell):
.venv\Scripts\Activate.ps1

pip install --upgrade pip
pip install streamlit yt-dlp faster-whisper
```

---

## ▶️ Como usar

### Iniciar a aplicação completa (Estúdio + Conversor)

```bash
streamlit run app_conversor.py
```

1. Escolha **URL** ou **Ficheiro local**.
2. Selecione **MP4**, **MP3** ou **TXT integral** e clique em **✨ Processar**.
3. Descarregue o resultado ou clique em **🔄 Enviar este ficheiro para o conversor** para recodificar/trocar de formato na secção **🔄 Conversor de áudio e vídeo**.

### Executar apenas o estúdio (compatibilidade)

```bash
streamlit run app_visual.py
```

---

## 📁 Estrutura dos ficheiros

* `app_conversor.py` — Ponto de entrada principal (tema, barra de acesso rápido, estúdio e conversor).
* `nucleo_media.py` — Descarga, legendas, transcrição (`faster-whisper`) e interface do estúdio.
* `conversor_media.py` — Conversão local com `ffmpeg` / `ffprobe`, progresso em tempo real e captura de erros.
* `app_visual.py` — Entrada de compatibilidade para executar o estúdio isolado.

---

## 🔧 Resolução de problemas

* **Erro 403 / falha em URLs:** atualize o `yt-dlp` (`pip install -U yt-dlp`).
* **FFmpeg não encontrado:** confirme `ffmpeg -version` e `ffprobe -version` no mesmo terminal onde o Streamlit é executado.
* **Transcrição lenta em CPU:** prefira os modelos `tiny` ou `base` e ajuste o filtro de silêncio conforme o áudio.

---

## 🙏 Créditos e referências

* Inspirado no projeto de **Estela Souza**: [estelasouza/transcricao-de-video-em-texto](https://github.com/estelasouza/transcricao-de-video-em-texto)
* [Python para transcrição de áudio e vídeos em português](https://mecls.medium.com/usando-python-para-transcri%C3%A7%C3%A3o-de-%C3%A1udio-e-v%C3%ADdeos-em-portugu%C3%AAs-4f40a12aaf93)
* [Python para cortar áudio](https://blog.karatos.in/a?ID=01550-00e4160f-9685-4857-a21e-28e4fdca6dad)
