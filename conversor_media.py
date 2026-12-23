"""Módulo adicional do Media Studio: conversão local de áudio e vídeo."""
import json
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
import streamlit as st

VIDEO = {
    'MP4': ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac'],
    'MKV': ['-c:v', 'libx264', '-c:a', 'aac'],
    'AVI': ['-c:v', 'mpeg4', '-c:a', 'libmp3lame'],
    'MOV': ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac'],
    'WEBM': ['-c:v', 'libvpx-vp9', '-c:a', 'libopus'],
}

AUDIO = {
    'MP3': ['-vn', '-c:a', 'libmp3lame'],
    'WAV': ['-vn', '-c:a', 'pcm_s16le'],
    'FLAC': ['-vn', '-c:a', 'flac'],
    'AAC': ['-vn', '-c:a', 'aac'],
    'OGG': ['-vn', '-c:a', 'libvorbis'],
}

MIMES = {
    'MP4': 'video/mp4',
    'MKV': 'video/x-matroska',
    'AVI': 'video/x-msvideo',
    'MOV': 'video/quicktime',
    'WEBM': 'video/webm',
    'MP3': 'audio/mpeg',
    'WAV': 'audio/wav',
    'FLAC': 'audio/flac',
    'AAC': 'audio/aac',
    'OGG': 'audio/ogg',
}


def duracao_segundos(arquivo: Path) -> float:
    try:
        resultado = subprocess.run(
            [
                'ffprobe', '-v', 'error',
                '-show_entries', 'format=duration',
                '-of', 'json', str(arquivo),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=20,
        )
        return max(0.0, float(json.loads(resultado.stdout)['format']['duration']))
    except (ValueError, KeyError, subprocess.SubprocessError, OSError):
        return 0.0


def _coletar_stderr(pipe, destino: list[str]) -> None:
    try:
        for linha in pipe:
            destino.append(linha)
            if len(destino) > 120:
                del destino[:60]
    finally:
        pipe.close()


def converter(entrada: Path, saida: Path, formato: str, qualidade: str, barra) -> None:
    formato_upper = formato.upper()
    is_video = formato_upper in VIDEO
    opcoes = (VIDEO if is_video else AUDIO)[formato_upper].copy()

    if is_video:
        if formato_upper in ('MP4', 'MKV', 'MOV'):
            crf = {'Alta': 18, 'Equilibrada': 23, 'Compacta': 28}[qualidade]
            opcoes += ['-preset', 'medium', '-crf', str(crf)]
        elif formato_upper == 'WEBM':
            crf = {'Alta': 25, 'Equilibrada': 32, 'Compacta': 38}[qualidade]
            opcoes += ['-b:v', '0', '-crf', str(crf)]
        else:
            qv = {'Alta': 2, 'Equilibrada': 5, 'Compacta': 8}[qualidade]
            opcoes += ['-q:v', str(qv)]
        mapeamento = ['-map', '0:v:0?', '-map', '0:a:0?']
    else:
        if formato_upper in ('MP3', 'OGG'):
            qa = {'Alta': 2, 'Equilibrada': 4, 'Compacta': 6}[qualidade]
            opcoes += ['-q:a', str(qa)]
        elif formato_upper == 'AAC':
            bitrate = {'Alta': '256k', 'Equilibrada': '192k', 'Compacta': '128k'}[qualidade]
            opcoes += ['-b:a', bitrate]
        mapeamento = ['-map', '0:a:0?']

    cmd = [
        'ffmpeg', '-hide_banner', '-nostdin', '-y',
        '-i', str(entrada),
        *mapeamento,
        *opcoes,
        '-progress', 'pipe:1', '-nostats',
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

    try:
        assert processo.stdout is not None
        for linha in processo.stdout:
            linha = linha.strip()
            if linha.startswith(('out_time_ms=', 'out_time_us=')) and duracao > 0:
                try:
                    tempo = int(linha.split('=', 1)[1]) / 1_000_000
                    pct = min(99, max(0, int(100 * tempo / duracao)))
                    barra.progress(pct, text=f'A converter: {pct}%')
                except ValueError:
                    pass
    finally:
        codigo = processo.wait()
        leitor_err.join(timeout=2)

    erro_texto = ''.join(linhas_erro).strip()[-400:]
    if codigo != 0 or not saida.exists() or saida.stat().st_size == 0:
        detalhe = f' Detalhes: {erro_texto}' if erro_texto else ''
        raise RuntimeError(
            f'Falha na conversão para {formato_upper} (código {codigo}).{detalhe}'
        )

    barra.progress(100, text='Conversão concluída!')


def exibir_conversor() -> None:
    st.divider()
    st.header('🔄 Conversor de áudio e vídeo')
    st.caption('Converta ficheiros locais e extraia áudio de vídeos, sem precisar de uma URL.')

    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        st.error('FFmpeg e FFprobe não foram encontrados no PATH do computador.')
        return

    categoria = st.radio(
        'Tipo de conversão',
        ['🎬 Vídeo', '🎵 Áudio'],
        horizontal=True,
        key='conv_categoria',
    )
    formatos = VIDEO if 'Vídeo' in categoria else AUDIO
    formato = st.selectbox('Formato de saída', list(formatos), key='conv_formato')
    qualidade = st.select_slider(
        'Qualidade',
        options=['Compacta', 'Equilibrada', 'Alta'],
        value='Equilibrada',
        key='conv_qualidade',
    )

    buffer_estudio = st.session_state.get('conv_buffer')
    if buffer_estudio:
        nome_buf, _ = buffer_estudio
        st.info(f'Ficheiro carregado do estúdio: **{nome_buf}**')
        usar_buffer = st.checkbox('Usar ficheiro enviado pelo estúdio', value=True, key='conv_usar_buffer')
        if st.button('Limpar ficheiro do estúdio', key='conv_limpar_buffer'):
            st.session_state.pop('conv_buffer', None)
            st.rerun()
    else:
        usar_buffer = False

    enviado = st.file_uploader(
        'Selecione um ficheiro',
        type=['mp4', 'mkv', 'avi', 'mov', 'webm', 'mp3', 'wav', 'flac', 'aac', 'ogg', 'm4a', 'wma'],
        key='conv_arquivo',
    )

    if st.button('🔄 Converter ficheiro', type='primary', use_container_width=True, key='conv_botao'):
        origem_dados = None
        if usar_buffer and buffer_estudio:
            nome_origem, bytes_origem = buffer_estudio
            origem_dados = (Path(nome_origem).suffix.lower() or '.mp4', bytes_origem)
        elif enviado is not None:
            origem_dados = (Path(enviado.name).suffix.lower(), enviado.getvalue())

        if origem_dados is None:
            st.warning('Selecione um ficheiro para converter.')
        else:
            sufixo, bytes_origem = origem_dados
            barra = st.progress(0, text='A preparar ficheiro...')
            try:
                with tempfile.TemporaryDirectory(prefix='conversor_') as tmp:
                    pasta = Path(tmp)
                    entrada = pasta / f'entrada{sufixo}'
                    entrada.write_bytes(bytes_origem)
                    saida = pasta / f'convertido.{formato.lower()}'
                    converter(entrada, saida, formato, qualidade, barra)
                    st.session_state['conv_resultado'] = (
                        saida.name,
                        saida.read_bytes(),
                        MIMES.get(formato.upper(), 'application/octet-stream'),
                    )
                st.success('Ficheiro convertido com sucesso!')
            except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
                st.error(f'Não foi possível converter: {exc}')

    if st.session_state.get('conv_resultado'):
        nome, dados, mime = st.session_state['conv_resultado']
        st.download_button(
            '⬇️ Baixar ficheiro convertido',
            data=dados,
            file_name=nome,
            mime=mime,
            use_container_width=True,
            key='conv_download',
        )
