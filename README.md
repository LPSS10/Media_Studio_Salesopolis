# Media Studio Salesópolis

Aplicação em Streamlit para download de mídia (quando permitido), extração de legendas, transcrição integral com `faster-whisper` e conversão local com `ffmpeg`.

## Como executar
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app_conversor.py
```

## Variáveis opcionais do yt-dlp
- `YTDLP_PLAYER_CLIENTS` (ex.: `web,mweb`)
- `YTDLP_USER_AGENT`
- `YTDLP_COOKIES_BROWSER` (ex.: `firefox`, `edge`, `chrome`)
- `YTDLP_JS_RUNTIMES`

## Observações sobre YouTube
- O `nucleo_media.py` valida se `cookies.txt` possui chaves de sessão (`SID`, `SSID`, `__Secure-3PSID`, etc.) para evitar falso positivo de "ativo".
- Em caso de bloqueio anti-bot por IP/sessão (`Sign in to confirm you're not a bot`), use um `cookies.txt` válido fora do Git ou processe via **Ficheiro local**.
