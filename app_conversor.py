"""Entrada do Media Studio Salesópolis com tela inicial e áreas separadas."""
import streamlit as st
from conversor_media import exibir_conversor
from nucleo_media import exibir_estudio

st.set_page_config(page_title="Media Studio Salesópolis", page_icon="🎬", layout="wide", initial_sidebar_state="collapsed")

st.markdown("""
<style>
.stApp { background: linear-gradient(145deg, #0c1528 0%, #102a35 100%); color: #eef6ff; }
.block-container { max-width: 1100px; padding: 1.7rem 1.5rem 3rem; }
[data-testid="stSidebar"] { background: #0d1b2c; }
div[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 16px; }
.stButton button[kind="primary"] { background: #26d3b2; color: #071b25; border-radius: 12px; font-weight: 700; min-height: 48px; }
.stButton button { border-radius: 12px; min-height: 46px; white-space: normal; }
.stDownloadButton button { min-height: 46px; white-space: normal; }
/* Mobile: padding compacto, botões fáceis de tocar e cartões empilhados. */
@media (max-width: 640px) {
  .block-container { padding: 0.8rem 0.8rem 2.5rem; }
  h1 { font-size: clamp(1.6rem, 7vw, 2rem) !important; line-height: 1.2 !important; }
  h2 { font-size: 1.3rem !important; }
  h3 { font-size: 1.1rem !important; }
  [data-testid="stHorizontalBlock"] { flex-wrap: wrap; gap: 0.8rem; }
  [data-testid="column"] { min-width: min(100%, 280px) !important; flex: 1 1 100% !important; }
  .stButton button, .stDownloadButton button { width: 100%; min-height: 48px; }
  [data-testid="stFileUploader"] { max-width: 100%; }
  [data-testid="stRadio"] div[role="radiogroup"] { flex-wrap: wrap; }
  [data-testid="stVerticalBlockBorderWrapper"] { padding: 0.2rem; }
}
.hero-box { padding: 2rem 2.1rem; border-radius: 22px; border: 1px solid #236c74; background: linear-gradient(115deg, #123e52, #12293c 65%, #1b3045); margin: 0.5rem 0 1.6rem; }
.hero-eyebrow { color: #66e9d5; font-weight: 700; letter-spacing: .12em; font-size: .8rem; text-transform: uppercase; }
.hero-title { color: #fff; font-size: clamp(1.8rem, 5vw, 3rem); line-height: 1.15; font-weight: 800; margin: .6rem 0; }
.hero-desc { color: #d4e6f1; font-size: 1.04rem; max-width: 670px; }
.badge { display: inline-block; border: 1px solid #2b8c8b; border-radius: 20px; padding: .3rem .75rem; color: #c7fff2; margin: .3rem .3rem .2rem 0; font-size: .85rem; }
@media(max-width:640px) { .hero-box { padding: 1.2rem; } .hero-desc { font-size: .96rem; } }
</style>
""", unsafe_allow_html=True)

PAGINAS = ("🏠 Início", "🎬 Downloads e transcrição", "🔄 Conversor", "👨‍💻 Sobre o desenvolvedor")
if st.session_state.get("pagina_atual") not in PAGINAS:
    st.session_state["pagina_atual"] = PAGINAS[0]


def navegar(destino: str) -> None:
    st.session_state["pagina_atual"] = destino
    st.session_state["navegacao_rapida"] = destino


def navegar_pelo_seletor() -> None:
    st.session_state["pagina_atual"] = st.session_state["navegacao_rapida"]


with st.sidebar:
    st.title("🎬 Media Studio")
    st.caption("Salesópolis • Central de mídia")
    st.divider()
    for pagina in PAGINAS:
        st.button(pagina, key=f"menu_{pagina}", use_container_width=True,
                  type="primary" if st.session_state["pagina_atual"] == pagina else "secondary",
                  on_click=navegar, args=(pagina,))
    st.divider()
    st.caption("Use apenas mídias que você tem autorização para processar.")

# Navegação visível mesmo com a barra lateral recolhida no celular.
if st.session_state.get("navegacao_rapida") not in PAGINAS:
    st.session_state["navegacao_rapida"] = st.session_state["pagina_atual"]
st.selectbox("📍 Ir para", PAGINAS, key="navegacao_rapida", on_change=navegar_pelo_seletor)

pagina = st.session_state["pagina_atual"]
if pagina == PAGINAS[0]:
    st.markdown("""
    <section class="hero-box">
      <div class="hero-eyebrow">MEDIA STUDIO • SALESÓPOLIS</div>
      <div class="hero-title">Sua mídia. Suas possibilidades.</div>
      <p class="hero-desc">Baixe mídias autorizadas, transforme arquivos e converta fala em texto.
      Tudo em um só lugar, com ferramentas simples para o seu dia a dia.</p>
      <span class="badge">🎬 Vídeo</span><span class="badge">🎵 Áudio</span>
      <span class="badge">📝 Transcrição</span><span class="badge">🔄 Conversão</span>
    </section>
    """, unsafe_allow_html=True)
    st.subheader("O que você deseja fazer hoje?")
    col1, col2 = st.columns(2, gap="large")
    with col1:
        with st.container(border=True):
            st.header("🎬 Downloads e transcrição")
            st.write("Salve vídeos em MP4, extraia áudio em MP3 e crie transcrições TXT com legendas ou IA.")
            st.caption("Também aceita arquivos locais para processamento.")
            st.button("Abrir ferramentas de mídia →", type="primary", use_container_width=True,
                      key="inicio_download", on_click=navegar, args=(PAGINAS[1],))
    with col2:
        with st.container(border=True):
            st.header("🔄 Conversor de arquivos")
            st.write("Converta áudio e vídeo em diversos formatos e ajuste a qualidade do resultado.")
            st.caption("Envie um arquivo do seu dispositivo.")
            st.button("Abrir conversor →", type="primary", use_container_width=True,
                      key="inicio_conversor", on_click=navegar, args=(PAGINAS[2],))
    st.divider()
    st.subheader("👨‍💻 Conheça quem desenvolveu")
    st.write("O Media Studio Salesópolis é um projeto de desenvolvimento de software de Luís Paulo da Silva de Siqueira.")
    st.button("Conhecer o desenvolvedor →", use_container_width=True,
              key="inicio_sobre", on_click=navegar, args=(PAGINAS[3],))
    st.info("Downloads por URL dependem da disponibilidade e das permissões do serviço de origem. "
            "Se necessário, utilize arquivos locais.")
elif pagina == PAGINAS[1]:
    st.caption("Início / Downloads e transcrição")
    exibir_estudio()
elif pagina == PAGINAS[2]:
    st.caption("Início / Conversor")
    exibir_conversor()
else:
    st.caption("Início / Sobre o desenvolvedor")
    st.title("👨‍💻 Sobre o desenvolvedor")
    with st.container(border=True):
        st.header("Luís Paulo da Silva de Siqueira")
        st.caption("GitHub: LPSS10 • Salesópolis, São Paulo")
        st.write("Engenharia da Computação | Dados, Machine Learning, IA Generativa e Desenvolvimento Web")
        st.write("Olá! Sou Luís Paulo. Trabalho com projetos de programação, análise de dados, "
                 "inteligência artificial e aplicações web, buscando transformar ideias em soluções úteis.")
        st.link_button("🔗 Visitar meu GitHub", "https://github.com/LPSS10", use_container_width=True)
    st.subheader("🧰 Tecnologias e interesses")
    t1, t2 = st.columns(2)
    with t1:
        with st.container(border=True):
            st.markdown("**Dados, IA e backend**")
            st.write("Python • Pandas • NumPy • Scikit-learn • SQL Server • Jupyter • Docker")
    with t2:
        with st.container(border=True):
            st.markdown("**Frontend e ferramentas**")
            st.write("HTML • CSS • JavaScript • React • Vue • Vite • Git • GitHub • VS Code • Streamlit")
    st.subheader("📚 Projetos públicos no GitHub")
    with st.container(border=True):
        st.markdown("**Projeto de Machine Learning, aprendizado de máquina com árvore de decisão.**")
        st.write("Modelo de Machine Learning supervisionado (Decision Tree) para classificação de dispositivos móveis entre Smartphone e Tablet, com avaliação de métricas de desempenho e interface interativa em Streamlit.")
        st.link_button("Ver repositório", "https://github.com/LPSS10/Projeto-Machine-Learning-Aprendendo-a-identificar-se-Smartphone-ou-Tablet")
    with st.container(border=True):
        st.markdown("**Projeto de Machine Learning, com regressão linear desenvolvido em Python.**")
        st.write("O projeto utiliza um modelo de regressão linear em Python para prever o preço de venda de pizzas a partir do diâmetro (em centímetros). Os dados de treinamento são carregados de um arquivo CSV e utilizados para gerar estimativas de forma interativa em uma interface web construída com Streamlit.")
        st.link_button("Ver repositório", "https://github.com/LPSS10/Modelo-de-previsao-de-preco")
    with st.container(border=True):
        st.markdown("**Projeto: Jogo de corrida infinita, Super Mario a grande corrida.**")
        st.write("Jogo de corrida infinita estilo Super Mario feito em HTML, CSS e JavaScript puro, com dificuldades, áudio via Web Audio API e clima que muda a partir de 600 pontos, com interface web construída com Streamlit.")
        st.link_button("Ver repositório", "https://github.com/LPSS10/Jogo_Super_Mario_a_grande_corrida")
    with st.container(border=True):
        st.markdown("**Projeto: TrendsIA  P0 - Triagem Inteligente de Feedbacks.**")
        st.write("TrendsIA - Projeto P0. Aplicação web em Flask e Python para triagem inteligente e análise automatizada de sentimentos em feedbacks de e-commerce, integrada a LLM para otimizar o suporte ao cliente..")
        st.link_button("Ver repositório", "https://github.com/LPSS10/trends-ia-projeto-p0")
   
    with st.container(border=True):
        st.markdown("**Projeto: Jogo da Memória do Rick e Morty**")
        st.write("Jogo da memória baseado no universo do Rick e Morty, desenvolvido em HTML, CSS e JavaScript puro,  em uma interface web construída com Streamlit.")
        st.link_button("Ver repositório", "https://github.com/LPSS10/jogo_da_memoria_do_Rick_e_Morty")
       
    with st.container(border=True):
        st.markdown("**Projeto: Fluxo Data Labeler de Análise de Dados.**")
        st.write("Fluxo de rotulagem de dados (Data Labeling) e análise de sentimentos em feedbacks de clientes com Python e Pandas.")
        st.link_button("Ver repositório", "https://github.com/LPSS10/Projeto_Fluxo_Data-Labeler_Analista_de_Dados")

        
        st.caption("Informações de apresentação adaptadas do perfil público mostrado pelo desenvolvedor. "
               "Esta seção não depende de conexão com a API do GitHub.")
     