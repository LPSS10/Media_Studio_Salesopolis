"""Núcleo de download, legendas e transcrição do Media Studio."""
import html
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

SAIDAS_DIR = Path(tempfile.gettempdir()) / 'media_studio_saidas'
SAIDAS_DIR.mkdir(parents=True, exist_ok=True)


@st.cache_resource(show_spinner=False)
def modelo(nome: str) -> WhisperModel:
    return WhisperModel(nome, device='cpu', compute_type='int8')


def url_valida(url: str) -> bool:
    p = urlparse(url)
    return p.scheme in ('http', 'https') and bool(p.hostname) and not p.username and not p.password


def _salvar_upload_em_disco(enviado, destino: Path) -> None:
    enviado.seek(0)
    with open(destino, 'wb') as fh:
        shutil.copyfileobj(enviado, fh, length=1024 * 1024)


def baixar(url: str, pasta: Path, formato: str, progresso=None, status=None) -> Path:
    def atualizar(info):
        if progresso is None or status is None:
            return
        if info.get('status') == 'downloading':
            total = info.get('total_bytes') or info.get('total_bytes_estimate')
            atual = info.get('downloaded_bytes', 0)
            if total:
                pct = min(99, max(0, int(atual / total * 100)))
                progresso.progress(pct, text=f'Download: {pct}%')
            velocidade = info.get('speed')
            status.caption(
                f'Recebidos: {atual / (1024 * 1024):.1f} MB'
                + (f' | Velocidade: {velocidade / (1024 * 1024):.1f} MB/s' if velocidade else '')
            )
        elif info.get('status') == 'finished':
            progresso.progress(100, text='Download concluído. Finalizando arquivo...')

    op = {
        'outtmpl': str(pasta / 'midia.%(ext)s'),
        'noplaylist': True,
        'quiet': True,
        'progress_hooks': [atualizar],
        'extractor_args': {
            'youtube': {
                'player_client': ['android', 'web'],
            }
        },
    }
    if formato == 'MP4':
        op.update({
            'format': 'bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b',
            'merge_output_format': 'mp4',
        })
    else:
        op.update({
            'format': 'bestaudio/best',
            'postprocessors': [
                {'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': '192'}
            ],
        })

    with yt_dlp.YoutubeDL(op) as ydl:
        ydl.download([url])

    arquivos = list(pasta.glob('*.' + formato.lower()))
    if not arquivos:
        raise RuntimeError('O arquivo não foi gerado.')
    return arquivos[0]


def legendas(url: str, pasta: Path, idioma, progresso=None) -> str:
    op = {
        'skip_download': True,
        'writesubtitles': True,
        'writeautomaticsub': True,
        'subtitleslangs': [idioma] if idioma else ['pt.*', 'en.*'],
        'subtitlesformat': 'vtt/best',
        'outtmpl': str(pasta / 'legenda.%(ext)s'),
        'noplaylist': True,
        'quiet': True,
        'extractor_args': {
            'youtube': {
                'player_client': ['android', 'web'],
            }
        },
    }
    if progresso:
        progresso.progress(15, text='Consultando legendas disponíveis...')
    with yt_dlp.YoutubeDL(op) as ydl:
        ydl.download([url])
    if progresso:
        progresso.progress(100, text='Legendas recebidas.')

    for arq in pasta.glob('legenda.*'):
        if arq.suffix not in ('.vtt', '.srt'):
            continue
        linhas = []
        for linha in arq.read_text(encoding='utf-8-sig', errors='replace').splitlines():
            linha = linha.strip()
            if (
                not linha
                or '-->' in linha
                or linha.isdigit()
                or linha.startswith(('WEBVTT', 'NOTE', 'STYLE', 'REGION'))
                or re.match(r'^\d\d:\d\d', linha)
            ):
                continue
            linha = html.unescape(re.sub(r'<[^>]*>', '', linha))
            if linha and (not linhas or linha != linhas[-1]):
                linhas.append(linha)
        if linhas:
            return '\n'.join(linhas)
    raise RuntimeError('Nenhuma legenda acessível foi encontrada.')


def transcrever(arquivo: Path, tamanho: str, idioma, integral: bool = False, progresso=None) -> str:
    if progresso:
        progresso.progress(2, text='Carregando modelo Whisper...')
    segmentos, info = modelo(tamanho).transcribe(str(arquivo), language=idioma, vad_filter=not integral)
    partes = []
    duracao = getattr(info, 'duration', 0) or 0
    for segmento in segmentos:
        if segmento.text.strip():
            partes.append(segmento.text.strip())
        if progresso and duracao:
            percentual = min(99, max(2, int(segmento.end / duracao * 100)))
            progresso.progress(percentual, text=f'Transcrevendo áudio: {percentual}%')
    if progresso:
        progresso.progress(100, text='Transcrição concluída.')
    texto = '\n'.join(partes)
    if not texto:
        raise RuntimeError('Não foram identificadas falas.')
    return texto


def exibir_estudio() -> None:
    st.title('🎬 Media Studio Salesópolis')
    st.caption('Baixe MP4, MP3 ou gere a transcrição integral em TXT.')
    st.info('Use apenas materiais para os quais tem permissão de download ou transcrição.')

    st.subheader('1. Origem')
    origem = st.radio('Selecione a origem', ['🔗 URL', '📁 Arquivo local'], horizontal=True)
    url = ''
    enviado = None
    if origem == '🔗 URL':
        url = st.text_input('Link do vídeo', placeholder='https://...').strip()
    else:
        enviado = st.file_uploader(
            'Arquivo de áudio ou vídeo',
            type=['mp4', 'mp3', 'm4a', 'wav', 'webm', 'mov', 'mkv'],
        )

    st.subheader('2. Resultado pretendido')
    tipo = st.radio('Formato', ['🎬 MP4', '🎵 MP3', '📝 TXT integral'], horizontal=True)
    formato = 'MP4' if 'MP4' in tipo else 'MP3' if 'MP3' in tipo else 'TXT'

    tamanho = 'base'
    integral = True
    lingua = 'pt'
    metodo = 'Automático: legendas e depois IA'

    if formato == 'TXT':
        metodo = st.radio('Método', ['Automático: legendas e depois IA', 'Apenas legendas', 'Apenas IA'])
        tamanho = st.selectbox('Modelo Whisper', ['tiny', 'base', 'small', 'medium', 'large-v3'], index=1)
        integral = st.checkbox(
            'Transcrição integral (sem filtro de silêncio)',
            value=True,
            help='Analisa o áudio completo. Pode incluir ruídos ou trechos sem fala.',
        )
        idioma = st.selectbox('Idioma', ['Português', 'Automático', 'Inglês', 'Espanhol'])
        lingua = {'Português': 'pt', 'Automático': None, 'Inglês': 'en', 'Espanhol': 'es'}[idioma]

    if st.button('✨ Processar', type='primary', use_container_width=True):
        valido = url_valida(url) if origem == '🔗 URL' else enviado is not None
        if not valido:
            st.error('Indique uma URL válida ou selecione um arquivo.')
        else:
            try:
                barra = st.progress(0, text='Iniciando processamento...')
                status = st.empty()
                with st.spinner('Preparando o arquivo...'):
                    with tempfile.TemporaryDirectory(prefix='media_') as d:
                        pasta = Path(d)
                        texto = None
                        arquivo = None
                        if origem == '📁 Arquivo local':
                            arquivo = pasta / ('entrada' + Path(enviado.name).suffix.lower())
                            _salvar_upload_em_disco(enviado, arquivo)

                        if formato == 'TXT':
                            if origem == '🔗 URL' and metodo != 'Apenas IA':
                                try:
                                    texto = legendas(url, pasta, lingua, barra)
                                except Exception:
                                    if metodo == 'Apenas legendas':
                                        raise
                            if texto is None:
                                if arquivo is None:
                                    arquivo = baixar(url, pasta, 'MP3', barra, status)
                                texto = transcrever(arquivo, tamanho, lingua, integral, barra)
                            barra.progress(100, text='TXT integral pronto!')
                            nome = 'transcricao_integral.txt'
                            st.session_state['saida'] = (nome, None, texto)
                        else:
                            if arquivo is None:
                                arquivo = baixar(url, pasta, formato, barra, status)
                            elif arquivo.suffix.lower() != ('.' + formato.lower()):
                                if formato == 'MP4':
                                    convertido = pasta / 'video.mp4'
                                    proc = subprocess.run(
                                        [
                                            'ffmpeg', '-y', '-i', str(arquivo),
                                            '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
                                            '-c:a', 'aac', str(convertido),
                                        ],
                                        capture_output=True,
                                        text=True,
                                    )
                                    if proc.returncode != 0:
                                        raise RuntimeError(proc.stderr[-350:] or 'Falha ao converter para MP4.')
                                    arquivo = convertido
                                else:
                                    convertido = pasta / 'audio.mp3'
                                    proc = subprocess.run(
                                        [
                                            'ffmpeg', '-y', '-i', str(arquivo),
                                            '-vn', '-c:a', 'libmp3lame', '-q:a', '2',
                                            str(convertido),
                                        ],
                                        capture_output=True,
                                        text=True,
                                    )
                                    if proc.returncode != 0:
                                        raise RuntimeError(proc.stderr[-350:] or 'Falha ao extrair MP3.')
                                    arquivo = convertido

                            ext = '.mp4' if formato == 'MP4' else '.mp3'
                            nome = 'video.mp4' if formato == 'MP4' else 'audio.mp3'
                            destino_final = SAIDAS_DIR / f'{uuid.uuid4().hex}{ext}'
                            shutil.move(str(arquivo), str(destino_final))
                            barra.progress(100, text='Arquivo preparado!')
                            st.session_state['saida'] = (nome, str(destino_final), None)
                st.success('Processamento concluído!')
            except Exception as e:
                st.error(f'Não foi possível concluir: {e}')
                st.info('Em caso de erro 403, atualize o yt-dlp. Para TXT, tente Apenas legendas ou envie um arquivo local.')

    if st.session_state.get('saida'):
        nome, caminho_str, texto = st.session_state['saida']
        st.subheader('✅ Resultado')
        if texto is not None:
            st.text_area('Transcrição integral', texto, height=300)
            st.download_button(
                '⬇️ Baixar ' + nome,
                data=texto.encode('utf-8'),
                file_name=nome,
                mime='text/plain',
                use_container_width=True,
            )
        elif caminho_str and Path(caminho_str).exists():
            mime = 'audio/mpeg' if nome.endswith('.mp3') else 'video/mp4'
            with open(caminho_str, 'rb') as fh:
                st.download_button(
                    '⬇️ Baixar ' + nome,
                    data=fh,
                    file_name=nome,
                    mime=mime,
                    use_container_width=True,
                )
            if nome.endswith(('.mp4', '.mp3')) and st.button('🔄 Enviar este arquivo para o conversor', use_container_width=True):
                st.session_state['conv_buffer'] = (nome, caminho_str)
                st.rerun()
        else:
            st.warning('O arquivo temporário não está mais disponível. Processe novamente.')