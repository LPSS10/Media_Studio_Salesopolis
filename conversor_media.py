"""Módulo adicional do Media Studio: conversão local de áudio e vídeo."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path

import streamlit as st

SAIDAS_DIR = Path(tempfile.gettempdir()) / "media_studio_saidas"
SAIDAS_DIR.mkdir(parents=True, exist_ok=True)

VIDEO = {
    "MP4": ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"],
    "MKV": ["-c:v", "libx264", "-c:a", "aac"],
    "AVI": ["-c:v", "mpeg4", "-c:a", "libmp3lame"],
    "MOV": ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"],
    "WEBM": ["-c:v", "libvpx-vp9", "-c:a", "libopus"],
}

AUDIO = {
    "MP3": ["-vn", "-c:a", "libmp3lame"],
    "WAV": ["-vn", "-c:a", "pcm_s16le"],
    "FLAC": ["-vn", "-c:a", "flac"],
    "AAC": ["-vn", "-c:a", "aac"],
    "OGG": ["-vn", "-c:a", "libvorbis"],
}

MIMES = {
    "MP4": "video/mp4",
    "MKV": "video/x-matroska",
    "AVI": "video/x-msvideo",
    "MOV": "video/quicktime",
    "WEBM": "video/webm",
    "MP3": "audio/mpeg",
    "WAV": "audio/wav",
    "FLAC": "audio/flac",
    "AAC": "audio/aac",
    "OGG": "audio/ogg",
}


def duracao_segundos(arquivo: Path) -> float:
    try:
        resultado = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "json", str(arquivo),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=20,
        )
        return max(0.0, float(json.loads(resultado.stdout)["format"]["duration"]))
    except (ValueError, KeyError, subprocess.SubprocessError, OSError):
        return 0.0


def _coletar_stderr(pipe, destino: list[str]) -> None:
    try:
        for linha in pipe:
            destino.append(linha)
            if len(destino) > 200:
                del destino[:100]
    finally:
        pipe.close()


def _salvar_upload_em_disco(enviado, destino: Path) -> None:
    enviado.seek(0)
    with open(destino, "wb") as fh:
        shutil.copyfileobj(enviado, fh, length=1024 * 1024)


def converter(
    entrada: Path,
    saida: Path,
    formato: str,
    qualidade: str,
    barra,
    timeout_segundos: int = 3600,
) -> None:
    formato_upper = formato.upper()
    is_video = formato_upper in VIDEO
    opcoes = (VIDEO if is_video else AUDIO)[formato_upper].copy()

    if is_video:
        if formato_upper in ("MP4", "MKV", "MOV"):
            crf = {"Alta": 18, "Equilibrada": 23, "Compacta": 28}[qualidade]
            opcoes += ["-preset", "medium", "-crf", str(crf)]
        elif formato_upper == "WEBM":
            crf = {"Alta": 25, "Equilibrada": 32, "Compacta": 38}[qualidade]
            opcoes += ["-b:v", "0", "-crf", str(crf)]
        else:
            qv = {"Alta": 2, "Equilibrada": 5, "Compacta": 8}[qualidade]
            opcoes += ["-q:v", str(qv)]
        mapeamento = ["-map", "0:v:0?", "-map", "0:a:0?"]
    else:
        if formato_upper in ("MP3", "OGG"):
            qa = {"Alta": 2, "Equilibrada": 4, "Compacta": 6}[qualidade]
            opcoes += ["-q:a", str(qa)]
        elif formato_upper == "AAC":
            bitrate = {"Alta": "256k", "Equilibrada": "192k", "Compacta": "128k"}[qualidade]
            opcoes += ["-b:a", bitrate]
        mapeamento = ["-map", "0:a:0?"]

    cmd = [
        "ffmpeg", "-hide_banner", "-nostdin", "-y",
        "-i", str(entrada),
        *mapeamento,
        *opcoes,
        "-progress", "pipe:1", "-nostats",
        str(saida),
    ]

    duracao = duracao_segundos(entrada)
    linhas_erro: list[str] = []

    processo = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    leitor_err = threading.Thread(
        target=_coletar_stderr,
        args=(processo.stderr, linhas_erro),
        daemon=True,
    )
    leitor_err.start()

    estourou_tempo = False
    try:
        assert processo.stdout is not None
        for linha in processo.stdout:
            linha = linha.strip()
            if linha.startswith(("out_time_ms=", "out_time_us=")) and duracao > 0:
                try:
                    tempo = int(linha.split("=", 1)[1]) / 1_000_000
                    pct = min(99, max(0, int(100 * tempo / duracao)))
                    barra.progress(pct, text=f"A converter: {pct}%")
                except ValueError:
                    pass
        codigo = processo.wait(timeout=timeout_segundos)
    except subprocess.TimeoutExpired:
        estourou_tempo = True
        processo.kill()
        codigo = processo.wait()
    finally:
        leitor_err.join(timeout=2)

    erro_texto = "".join(linhas_erro).strip()[-1200:]
    if estourou_tempo:
        raise RuntimeError(f"Conversão excedeu o limite de {timeout_segundos}s.")
    if codigo != 0 or not saida.exists() or saida.stat().st_size == 0:
        detalhe = f" Detalhes: {erro_texto}" if erro_texto else ""
        raise RuntimeError(
            f"Falha na conversão para {formato_upper} (código {codigo}).{detalhe}"
        )

    barra.progress(100, text="Conversão concluída!")


def exibir_conversor() -> None:
    st.divider()
    st.header("🔄 Conversor de áudio e vídeo")
    st.caption("Converta ficheiros locais e extraia áudio de vídeos, sem precisar de uma URL.")

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        st.error("FFmpeg e FFprobe não foram encontrados no PATH do computador.")
        return

    categoria = st.radio(
        "Tipo de conversão",
        ["🎬 Vídeo", "🎵 Áudio"],
        horizontal=True,
        key="conv_categoria",
    )
    formatos = VIDEO if "Vídeo" in categoria else AUDIO
    formato = st.selectbox("Formato de saída", list(formatos), key="conv_formato")
    qualidade = st.select_slider(
        "Qualidade",
        options=["Compacta", "Equilibrada", "Alta"],
        value="Equilibrada",
        key="conv_qualidade",
    )

    buffer_estudio = st.session_state.get("conv_buffer")
    if buffer_estudio:
        nome_buf, caminho_buf = buffer_estudio
        if Path(caminho_buf).exists():
            st.info(f"Ficheiro carregado do estúdio: **{nome_buf}**")
            usar_buffer = st.checkbox("Utilizar ficheiro enviado pelo estúdio", value=True, key="conv_usar_buffer")
            if st.button("Limpar ficheiro do estúdio", key="conv_limpar_buffer"):
                st.session_state.pop("conv_buffer", None)
                st.rerun()
        else:
            st.session_state.pop("conv_buffer", None)
            usar_buffer = False
    else:
        usar_buffer = False

    enviado = st.file_uploader(
        "Selecione um ficheiro",
        type=["mp4", "mkv", "avi", "mov", "webm", "mp3", "wav", "flac", "aac", "ogg", "m4a", "wma"],
        key="conv_arquivo",
    )

    if st.button("🔄 Converter ficheiro", type="primary", use_container_width=True, key="conv_botao"):
        if not (usar_buffer and buffer_estudio) and enviado is None:
            st.warning("Selecione um ficheiro para converter.")
        else:
            barra = st.progress(0, text="A preparar ficheiro...")
            try:
                with tempfile.TemporaryDirectory(prefix="conversor_") as tmp:
                    pasta = Path(tmp)
                    if usar_buffer and buffer_estudio:
                        _, caminho_buf = buffer_estudio
                        entrada = Path(caminho_buf)
                    else:
                        sufixo = Path(enviado.name).suffix.lower() or ".mp4"
                        entrada = pasta / f"entrada{sufixo}"
                        _salvar_upload_em_disco(enviado, entrada)

                    ext_saida = formato.lower()
                    destino_final = SAIDAS_DIR / f"{uuid.uuid4().hex}.{ext_saida}"
                    converter(entrada, destino_final, formato, qualidade, barra)
                    st.session_state["conv_resultado"] = (
                        f"convertido.{ext_saida}",
                        str(destino_final),
                        MIMES.get(formato.upper(), "application/octet-stream"),
                    )
                st.success("Ficheiro convertido com sucesso!")
            except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
                st.error(f"Não foi possível converter: {exc}")

    if st.session_state.get("conv_resultado"):
        nome, caminho_str, mime = st.session_state["conv_resultado"]
        if Path(caminho_str).exists():
            with open(caminho_str, "rb") as fh:
                st.download_button(
                    "⬇️ Descarregar ficheiro convertido",
                    data=fh.read(),
                    file_name=nome,
                    mime=mime,
                    use_container_width=True,
                    key="conv_download",
                )
        else:
            st.warning("O ficheiro convertido temporário já não está disponível. Converta novamente.")
