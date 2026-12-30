"""Núcleo de download, legendas e transcrição do Media Studio."""
from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from urllib.parse import urlparse

import streamlit as st
import yt_dlp
from faster_whisper import WhisperModel

SAIDAS_DIR = Path(tempfile.gettempdir()) / "media_studio_saidas"
SAIDAS_DIR.mkdir(parents=True, exist_ok=True)
RAIZ_PROJETO = Path(__file__).resolve().parent
COOKIES_ARQUIVO = RAIZ_PROJETO / "cookies.txt"

COOKIES_SESSAO_CHAVES = {
    "SID", "HSID", "SSID", "APISID", "SAPISID",
    "__Secure-1PSID", "__Secure-3PSID",
    "__Secure-1PAPISID", "__Secure-3PAPISID",
    "LOGIN_INFO",
}


@st.cache_resource(show_spinner=False)
def modelo(nome: str) -> WhisperModel:
    return WhisperModel(nome, device="cpu", compute_type="int8")


def url_valida(url: str) -> bool:
    p = urlparse(url)
    return p.scheme in ("http", "https") and bool(p.hostname) and not p.username and not p.password


def _salvar_upload_em_disco(enviado, destino: Path) -> None:
    enviado.seek(0)
    with open(destino, "wb") as fh:
        shutil.copyfileobj(enviado, fh, length=1024 * 1024)


def _limpar_ansi(texto: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", texto)


def _detectar_js_runtimes() -> dict | None:
    """Detecta runtime JS disponível (deno, node, bun) para desafios EJS do YouTube."""
    configurado = os.environ.get("YTDLP_JS_RUNTIMES", "").strip()
    if configurado:
        runtimes = {}
        for item in configurado.split(","):
            item = item.strip()
            if not item:
                continue
            if ":" in item:
                nome, caminho = item.split(":", 1)
                runtimes[nome.strip()] = {"paths": [caminho.strip()]}
            else:
                runtimes[item] = {}
        if runtimes:
            return runtimes

    runtimes = {}
    for runtime in ("deno", "node", "bun"):
        caminho = shutil.which(runtime)
        if caminho:
            runtimes[runtime] = {"paths": [caminho]}

    if "deno" not in runtimes and os.name == "nt":
        winget_dir = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
        if winget_dir.exists():
            candidatos = list(winget_dir.glob("DenoLand.Deno*/**/deno.exe"))
            if candidatos:
                runtimes["deno"] = {"paths": [str(candidatos[0])]}

    return runtimes or None


def _inspecionar_cookies_netscape(caminho: Path) -> tuple[int, bool]:
    """Retorna (total_linhas_validas, possui_cookie_de_sessao)."""
    try:
        linhas = caminho.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return 0, False

    validas = 0
    tem_sessao = False
    for linha in linhas:
        s = linha.strip()
        if not s or (s.startswith("#") and not s.startswith("#HttpOnly_")):
            continue
        colunas = linha.split("\t")
        if len(colunas) >= 7:
            validas += 1
            nome_cookie = colunas[5].strip()
            if nome_cookie in COOKIES_SESSAO_CHAVES:
                tem_sessao = True
    return validas, tem_sessao


def _status_cookies() -> dict:
    """Informa se cookies.txt está válido, se tem sessão autenticada ou se há navegador via env."""
    if COOKIES_ARQUIVO.is_file():
        tamanho = COOKIES_ARQUIVO.stat().st_size
        if tamanho == 0:
            return {
                "modo": "arquivo_vazio",
                "ok": False,
                "tem_sessao": False,
                "mensagem": f"cookies.txt está vazio (0 bytes) em {COOKIES_ARQUIVO}. Será ignorado.",
            }
        try:
            cabecalho = COOKIES_ARQUIVO.read_text(encoding="utf-8", errors="replace")[:300]
        except OSError as exc:
            return {
                "modo": "erro_leitura",
                "ok": False,
                "tem_sessao": False,
                "mensagem": f"Não foi possível ler cookies.txt: {exc}",
            }
        netscape_ok = ("Netscape HTTP Cookie File" in cabecalho) or ("HTTP Cookie File" in cabecalho) or ("\t" in cabecalho)
        linhas_validas, tem_sessao = _inspecionar_cookies_netscape(COOKIES_ARQUIVO)
        if netscape_ok and linhas_validas > 0:
            if tem_sessao:
                return {
                    "modo": "arquivo",
                    "ok": True,
                    "tem_sessao": True,
                    "mensagem": f"cookies.txt ativo com sessão ({linhas_validas} cookies, {tamanho} bytes).",
                }
            return {
                "modo": "arquivo_sem_sessao",
                "ok": True,
                "tem_sessao": False,
                "mensagem": (
                    f"cookies.txt tem {linhas_validas} cookies, mas sem chaves de sessão logada "
                    "(SID/SSID/__Secure-3PSID). O YouTube pode continuar bloqueando."
                ),
            }
        return {
            "modo": "arquivo_invalido",
            "ok": False,
            "tem_sessao": False,
            "mensagem": (
                "cookies.txt sem linhas Netscape válidas (apenas cabeçalho ou formato inválido). "
                "Será ignorado automaticamente para não quebrar o app."
            ),
        }

    navegador = os.environ.get("YTDLP_COOKIES_BROWSER", "").strip().lower()
    if navegador in ("edge", "chrome", "firefox", "brave", "opera", "vivaldi"):
        return {
            "modo": "navegador",
            "ok": True,
            "tem_sessao": False,
            "mensagem": f"Sem cookies.txt; usando YTDLP_COOKIES_BROWSER={navegador} (com fallback automático).",
        }

    return {
        "modo": "ausente",
        "ok": False,
        "tem_sessao": False,
        "mensagem": "cookies.txt não encontrado. Vídeos públicos sem bloqueio funcionam; restritos podem exigir cookies.",
    }


def _aplicar_opcoes_extrator(op: dict, usar_cookies: bool = True, player_clients: str | None = None) -> None:
    runtimes = _detectar_js_runtimes()
    if runtimes:
        op["js_runtimes"] = runtimes

    user_agent = os.environ.get("YTDLP_USER_AGENT", "").strip()
    if user_agent:
        headers = dict(op.get("http_headers") or {})
        headers["User-Agent"] = user_agent
        op["http_headers"] = headers

    clientes = (player_clients or os.environ.get("YTDLP_PLAYER_CLIENTS", "")).strip()
    if clientes:
        ext_args = dict(op.get("extractor_args") or {})
        yt_args = dict(ext_args.get("youtube") or {})
        yt_args["player_client"] = [c.strip() for c in clientes.split(",") if c.strip()]
        ext_args["youtube"] = yt_args
        op["extractor_args"] = ext_args

    if not usar_cookies:
        op.pop("cookiefile", None)
        op.pop("cookiesfrombrowser", None)
        return

    status = _status_cookies()
    if status["modo"] in ("arquivo", "arquivo_sem_sessao") and status["ok"]:
        op["cookiefile"] = str(COOKIES_ARQUIVO)
        return

    navegador = os.environ.get("YTDLP_COOKIES_BROWSER", "").strip().lower()
    if navegador in ("edge", "chrome", "firefox", "brave", "opera", "vivaldi"):
        op["cookiesfrombrowser"] = (navegador,)


def _eh_erro_bot_ou_403(msg_lower: str) -> bool:
    return any(
        trecho in msg_lower
        for trecho in (
            "confirm you’re not a bot",
            "confirm you're not a bot",
            "faça login para confirmar",
            "sign in to confirm",
            "http error 403",
            "forbidden",
        )
    )


def _executar_ytdlp(op: dict, url: str, registrar_log: list[str] | None = None) -> None:
    status_cookie = _status_cookies()
    clientes_env = os.environ.get("YTDLP_PLAYER_CLIENTS", "").strip()
    perfis: list[tuple[bool, str | None]] = []

    if clientes_env:
        perfis.append((True, clientes_env))
    else:
        perfis.append((True, None))
        perfis.append((True, "web,mweb"))

    # Se o arquivo de cookies não tem sessão autenticada, tenta também sem cookies em caso de bloqueio
    if status_cookie["modo"] == "arquivo_sem_sessao":
        perfis.append((False, "web,mweb"))

    ultimo_exc: Exception | None = None
    for idx, (usar_cookies, clientes) in enumerate(perfis):
        cfg = dict(op)
        _aplicar_opcoes_extrator(cfg, usar_cookies=usar_cookies, player_clients=clientes)
        rotulo = f"tentativa {idx + 1} (cookies={usar_cookies}, clientes={clientes or 'padrao'})"
        try:
            with yt_dlp.YoutubeDL(cfg) as ydl:
                ydl.download([url])
            if registrar_log is not None:
                registrar_log.append(f"OK em {rotulo}")
            return
        except Exception as exc:
            ultimo_exc = exc
            msg = _limpar_ansi(str(exc))
            msg_lower = msg.lower()
            if registrar_log is not None:
                registrar_log.append(f"FALHA em {rotulo}: {msg[:240]}")

            deve_fallback_cookies = any(
                trecho in msg_lower
                for trecho in (
                    "netscape",
                    "cookiesfrombrowser",
                    "banco de dados",
                    "database",
                    "permission denied",
                    "could not copy",
                )
            )
            if deve_fallback_cookies and usar_cookies:
                cfg_sem = dict(op)
                _aplicar_opcoes_extrator(cfg_sem, usar_cookies=False, player_clients=clientes)
                try:
                    with yt_dlp.YoutubeDL(cfg_sem) as ydl:
                        ydl.download([url])
                    if registrar_log is not None:
                        registrar_log.append(f"OK após fallback sem cookies em {rotulo}")
                    return
                except Exception as exc2:
                    ultimo_exc = exc2

            if not _eh_erro_bot_ou_403(msg_lower) and not deve_fallback_cookies:
                break

    assert ultimo_exc is not None
    raise ultimo_exc


def baixar(
    url: str,
    pasta: Path,
    formato: str,
    progresso=None,
    status=None,
    log_diagnostico: list[str] | None = None,
) -> Path:
    def atualizar(info):
        if progresso is None or status is None:
            return
        if info.get("status") == "downloading":
            total = info.get("total_bytes") or info.get("total_bytes_estimate")
            atual = info.get("downloaded_bytes", 0)
            if total:
                pct = min(99, max(0, int(atual / total * 100)))
                progresso.progress(pct, text=f"Download: {pct}%")
            velocidade = info.get("speed")
            status.caption(
                f"Recebidos: {atual / (1024 * 1024):.1f} MB"
                + (f" | Velocidade: {velocidade / (1024 * 1024):.1f} MB/s" if velocidade else "")
            )
        elif info.get("status") == "finished":
            progresso.progress(100, text="Download concluído. Finalizando arquivo...")

    base_op = {
        "outtmpl": str(pasta / "midia.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_color": True,
        "retries": 4,
        "fragment_retries": 4,
        "http_chunk_size": 10485760,
        "progress_hooks": [atualizar],
    }

    if formato == "MP4":
        # Prioriza H.264 + M4A; utiliza outras fontes se necessário.
        # A saída é normalizada para MP4 antes de ser entregue.
        tentativas = [
            {**base_op, "format": "bv*[vcodec^=avc1]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
             "merge_output_format": "mp4"},
        ]
    else:
        tentativas = [
            {**base_op, "format": "bestaudio/best",
             "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
                                 "preferredquality": "192"}]},
        ]

    ultimo_erro: Exception | None = None
    for op in tentativas:
        try:
            for antigo in pasta.glob("midia.*"):
                if antigo.is_file():
                    antigo.unlink()
            _executar_ytdlp(op, url, registrar_log=log_diagnostico)
            alvo = pasta / f"midia.{formato.lower()}"
            if alvo.is_file() and alvo.stat().st_size > 0:
                return alvo
            # Não devolver arquivos de extensão diferente como se fossem MP4/MP3.
            candidatos = [p for p in pasta.glob("midia.*") if p.is_file()
                          and not p.name.endswith((".part", ".ytdl"))]
            if formato == "MP4" and candidatos:
                _converter_local(candidatos[0], alvo, "MP4")
                if alvo.is_file() and alvo.stat().st_size > 0:
                    return alvo
            ultimo_erro = RuntimeError(f"Não foi produzido um arquivo {formato} válido.")
        except Exception as exc:
            ultimo_erro = exc
            if _eh_erro_bot_ou_403(_limpar_ansi(str(exc)).lower()):
                break

    mensagem = _limpar_ansi(str(ultimo_erro or "O arquivo não foi gerado."))
    msg = mensagem.lower()
    if "not a bot" in msg or "sign in to confirm" in msg:
        raise RuntimeError(
            "O YouTube exigiu autenticação/verificação neste ambiente. "
            "Não é possível garantir o download por URL; utilize um arquivo local."
        ) from ultimo_erro
    if "requested format is not available" in msg:
        raise RuntimeError(
            "O YouTube não disponibilizou um formato compatível nesta tentativa. "
            "Verifique os formatos e tente novamente ou utilize um arquivo local."
        ) from ultimo_erro
    raise RuntimeError(mensagem) from ultimo_erro


def legendas(url: str, pasta: Path, idioma, progresso=None, log_diagnostico: list[str] | None = None) -> str:
    if idioma:
        langs = [idioma, f"{idioma}-orig", f"{idioma}-BR"] if idioma == "pt" else [idioma]
    else:
        langs = ["pt", "en", "es"]

    op = {
        "skip_download": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": langs,
        "subtitlesformat": "vtt/srt/best",
        "outtmpl": str(pasta / "legenda.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_color": True,
        "ignoreerrors": True,
    }
    if progresso:
        progresso.progress(15, text="A consultar legendas disponíveis...")

    erro_ytdlp: Exception | None = None
    try:
        _executar_ytdlp(op, url, registrar_log=log_diagnostico)
    except Exception as exc:
        erro_ytdlp = exc

    for arq in pasta.glob("legenda.*"):
        if arq.suffix not in (".vtt", ".srt"):
            continue
        linhas = []
        for linha in arq.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            linha = linha.strip()
            if (
                not linha
                or "-->" in linha
                or linha.isdigit()
                or linha.startswith(("WEBVTT", "NOTE", "STYLE", "REGION"))
                or re.match(r"^\d\d:\d\d", linha)
            ):
                continue
            linha = html.unescape(re.sub(r"<[^>]*>", "", linha))
            if linha and (not linhas or linha != linhas[-1]):
                linhas.append(linha)
        if linhas:
            if progresso:
                progresso.progress(100, text="Legendas recebidas.")
            return "\n".join(linhas)

    if erro_ytdlp is not None:
        raise RuntimeError(_limpar_ansi(str(erro_ytdlp)))
    raise RuntimeError("Nenhuma legenda acessível foi encontrada.")


def transcrever(arquivo: Path, tamanho: str, idioma, integral: bool = False, progresso=None) -> str:
    if progresso:
        progresso.progress(2, text="A carregar modelo Whisper...")
    segmentos, info = modelo(tamanho).transcribe(str(arquivo), language=idioma, vad_filter=not integral)
    partes = []
    duracao = getattr(info, "duration", 0) or 0
    for segmento in segmentos:
        if segmento.text.strip():
            partes.append(segmento.text.strip())
        if progresso and duracao:
            percentual = min(99, max(2, int(segmento.end / duracao * 100)))
            progresso.progress(percentual, text=f"A transcrever áudio: {percentual}%")
    if progresso:
        progresso.progress(100, text="Transcrição concluída.")
    texto = "\n".join(partes)
    if not texto:
        raise RuntimeError("Não foram identificadas falas.")
    return texto


def _converter_local(entrada: Path, destino: Path, formato: str) -> None:
    if formato == "MP4":
        cmd = [
            "ffmpeg", "-y", "-i", str(entrada),
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", str(destino),
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-i", str(entrada),
            "-vn", "-c:a", "libmp3lame", "-q:a", "2",
            str(destino),
        ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-600:] or f"Falha ao converter para {formato}.")


def _exibir_status_ambiente() -> None:
    info_cookies = _status_cookies()
    runtimes = _detectar_js_runtimes()

    col_status, col_acao = st.columns([4, 1])
    with col_status:
        if info_cookies["modo"] == "arquivo" and info_cookies["tem_sessao"]:
            st.success(f"🍪 {info_cookies['mensagem']}")
        elif info_cookies["modo"] == "arquivo_sem_sessao":
            st.warning(f"🍪 {info_cookies['mensagem']}")
        elif info_cookies["modo"] == "navegador":
            st.info(f"🍪 {info_cookies['mensagem']}")
        else:
            st.warning(f"🍪 {info_cookies['mensagem']}")

        if runtimes:
            st.caption(f"Runtime JS detectado para yt-dlp: {', '.join(runtimes.keys())}")
        else:
            st.caption("Runtime JS não detectado (instale Deno ou Node.js para melhor compatibilidade com o YouTube).")
    with col_acao:
        if st.button("Verificar", use_container_width=True, key="estudio_verificar_cookies"):
            st.rerun()


def exibir_estudio() -> None:
    st.title("🎬 Media Studio Salesópolis")
    st.caption("Descarregue MP4, MP3 ou gere a transcrição integral em TXT.")
    st.info("Utilize apenas materiais para os quais tenha permissão de descarga ou transcrição.")
    _exibir_status_ambiente()

    st.subheader("1. Origem")
    origem = st.radio("Selecione a origem", ["🔗 URL", "📁 Ficheiro local"], horizontal=True, key="estudio_origem")
    url = ""
    enviado = None
    if origem == "🔗 URL":
        url = st.text_input("Ligação do vídeo", placeholder="https://...", key="estudio_url").strip()
    else:
        enviado = st.file_uploader(
            "Ficheiro de áudio ou vídeo",
            type=["mp4", "mp3", "m4a", "wav", "webm", "mov", "mkv"],
            key="estudio_arquivo",
        )

    st.subheader("2. Resultado pretendido")
    tipo = st.radio("Formato", ["🎬 MP4", "🎵 MP3", "📝 TXT integral"], horizontal=True, key="estudio_tipo")
    formato = "MP4" if "MP4" in tipo else "MP3" if "MP3" in tipo else "TXT"

    tamanho = "base"
    integral = True
    lingua = "pt"
    metodo = "Automático: legendas e depois IA"

    if formato == "TXT":
        metodo = st.radio(
            "Método",
            ["Automático: legendas e depois IA", "Apenas legendas", "Apenas IA"],
            key="estudio_metodo",
        )
        tamanho = st.selectbox(
            "Modelo Whisper",
            ["tiny", "base", "small", "medium", "large-v3"],
            index=1,
            key="estudio_whisper",
        )
        integral = st.checkbox(
            "Transcrição integral (sem filtro de silêncio)",
            value=True,
            help="Analisa o áudio completo. Pode incluir ruídos ou trechos sem fala.",
            key="estudio_integral",
        )
        idioma = st.selectbox(
            "Idioma",
            ["Português", "Automático", "Inglês", "Espanhol"],
            key="estudio_idioma",
        )
        lingua = {"Português": "pt", "Automático": None, "Inglês": "en", "Espanhol": "es"}[idioma]

    if st.button("✨ Processar", type="primary", use_container_width=True, key="estudio_processar"):
        valido = url_valida(url) if origem == "🔗 URL" else enviado is not None
        if not valido:
            st.error("Indique um URL válido ou selecione um ficheiro.")
        else:
            log_diagnostico: list[str] = []
            st.session_state.pop("saida", None)
            try:
                barra = st.progress(0, text="A iniciar processamento...")
                status = st.empty()
                with st.spinner("A preparar o ficheiro..."):
                    with tempfile.TemporaryDirectory(prefix="media_") as d:
                        pasta = Path(d)
                        texto = None
                        arquivo = None
                        if origem == "📁 Ficheiro local":
                            arquivo = pasta / ("entrada" + Path(enviado.name).suffix.lower())
                            _salvar_upload_em_disco(enviado, arquivo)

                        if formato == "TXT":
                            if origem == "🔗 URL" and metodo != "Apenas IA":
                                try:
                                    texto = legendas(url, pasta, lingua, barra, log_diagnostico=log_diagnostico)
                                except Exception:
                                    if metodo == "Apenas legendas":
                                        raise
                                    texto = None
                            if texto is None:
                                if arquivo is None:
                                    arquivo = baixar(url, pasta, "MP3", barra, status, log_diagnostico=log_diagnostico)
                                texto = transcrever(arquivo, tamanho, lingua, integral, barra)
                            barra.progress(100, text="TXT integral pronto!")
                            st.session_state["saida"] = ("transcricao_integral.txt", None, texto)
                        else:
                            if arquivo is None:
                                arquivo = baixar(url, pasta, formato, barra, status, log_diagnostico=log_diagnostico)
                            elif arquivo.suffix.lower() != ("." + formato.lower()):
                                convertido = pasta / ("video.mp4" if formato == "MP4" else "audio.mp3")
                                _converter_local(arquivo, convertido, formato)
                                arquivo = convertido

                            ext = ".mp4" if formato == "MP4" else ".mp3"
                            nome = "video.mp4" if formato == "MP4" else "audio.mp3"
                            destino_final = SAIDAS_DIR / f"{uuid.uuid4().hex}{ext}"
                            shutil.copy2(str(arquivo), str(destino_final))
                            barra.progress(100, text="Ficheiro preparado!")
                            st.session_state["saida"] = (nome, str(destino_final), None)
                st.success("Processamento concluído!")
            except Exception as e:
                msg = _limpar_ansi(str(e))
                st.error(f"Não foi possível concluir: {msg}")
                if _eh_erro_bot_ou_403(msg.lower()) or "robô" in msg.lower() or "bot" in msg.lower():
                    st.warning(
                        "O YouTube pediu autenticação de sessão para este vídeo/IP. "
                        "Exporte um cookies.txt com sessão logada (SID/SSID/__Secure-3PSID, fora do Git) "
                        "ou use **Ficheiro local**."
                    )
                else:
                    st.info(
                        "Se ocorrer HTTP 403 no YouTube, utilize cookies.txt válido ou teste Apenas IA / ficheiro local."
                    )
                if log_diagnostico:
                    with st.expander("Detalhes do diagnóstico yt-dlp"):
                        for item in log_diagnostico:
                            st.code(item, language="text")

    if st.session_state.get("saida"):
        nome, caminho_str, texto = st.session_state["saida"]
        st.subheader("✅ Resultado")
        if texto is not None:
            st.text_area("Transcrição integral", texto, height=300, key="estudio_texto_saida")
            st.download_button(
                "⬇️ Descarregar " + nome,
                data=texto.encode("utf-8"),
                file_name=nome,
                mime="text/plain",
                use_container_width=True,
                key="estudio_download_txt",
            )
        elif caminho_str and Path(caminho_str).exists():
            mime = "audio/mpeg" if nome.endswith(".mp3") else "video/mp4"
            with open(caminho_str, "rb") as fh:
                st.download_button(
                    "⬇️ Descarregar " + nome,
                    data=fh.read(),
                    file_name=nome,
                    mime=mime,
                    use_container_width=True,
                    key="estudio_download_midia",
                )
            if nome.endswith((".mp4", ".mp3")) and st.button(
                "🔄 Enviar este ficheiro para o conversor",
                use_container_width=True,
                key="estudio_enviar_conv",
            ):
                st.session_state["conv_buffer"] = (nome, caminho_str)
                st.rerun()
        else:
            st.warning("O ficheiro temporário já não está disponível. Processe novamente.")
