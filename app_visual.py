"""Compatibilidade: executa o estúdio isolado."""
import streamlit as st
from nucleo_media import exibir_estudio

if __name__ == "__main__":
    st.set_page_config(
        page_title="Media Studio Salesópolis",
        page_icon="🎬",
        layout="centered",
    )
    exibir_estudio()
