import streamlit as st
from conversor_media import exibir_conversor
from nucleo_media import exibir_estudio

st.set_page_config(page_title='Media Studio Salesópolis', page_icon='🎬', layout='centered')
st.markdown(
    '''<style>
    .stApp{background:linear-gradient(135deg,#101a30,#0a2530);color:#edf5ff}
    .block-container{max-width:900px;padding-top:2rem}
    div[data-testid="stVerticalBlockBorderWrapper"]{border-radius:18px}
    .stButton button[kind="primary"],.stDownloadButton button{
        background:#27c9b1;color:#071a24;border-radius:12px;font-weight:700;min-height:48px
    }
    </style>''',
    unsafe_allow_html=True,
)

exibir_estudio()
exibir_conversor()
