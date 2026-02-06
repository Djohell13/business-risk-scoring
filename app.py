import streamlit as st
import pandas as pd
import s3fs
import os

st.set_page_config(page_title="Observatoire Entreprises", layout="wide")

@st.cache_data
def load_data():
    # On essaie de récupérer les clés soit dans st.secrets, soit dans l'OS (Docker)
    try:
        aws_key = st.secrets.get("AWS_ACCESS_KEY_ID") or os.environ.get("AWS_ACCESS_KEY_ID")
        aws_secret = st.secrets.get("AWS_SECRET_ACCESS_KEY") or os.environ.get("AWS_SECRET_ACCESS_KEY")
        bucket_name = st.secrets.get("AWS_BUCKET_NAME") or os.environ.get("AWS_BUCKET_NAME")
        file_path = st.secrets.get("AWS_FILE_PATH") or os.environ.get("AWS_FILE_PATH")
    except Exception:
        # Fallback pour certains environnements Docker
        aws_key = os.environ.get("AWS_ACCESS_KEY_ID")
        aws_secret = os.environ.get("AWS_SECRET_ACCESS_KEY")
        bucket_name = os.environ.get("AWS_BUCKET_NAME")
        file_path = os.environ.get("AWS_FILE_PATH")

    if not aws_key or not aws_secret:
        st.error("Les identifiants AWS sont introuvables !")
        st.stop()

    fs = s3fs.S3FileSystem(key=aws_key, secret=aws_secret, anon=False)
    
    s3_path = f"s3://{bucket_name}/{file_path}"
    
    with fs.open(s3_path, mode='rb') as f:
        df = pd.read_parquet(f)

# Chargement
if 'df' not in st.session_state:
    try:
        st.session_state['df'] = load_data()
    except Exception as e:
        st.error(f"Erreur de connexion S3 : {e}")
        st.stop()

st.title("🚀 Bienvenue sur l'Observatoire des Défaillances")
st.write("""
Cette application permet d'analyser la santé économique des entreprises françaises.
Utilisez le menu à gauche pour naviguer entre les différentes analyses.
""")