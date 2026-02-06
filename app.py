import streamlit as st
import pandas as pd
import s3fs
import os

st.set_page_config(page_title="Observatoire Entreprises", layout="wide")

@st.cache_data
def load_data():
    # 1. On cherche d'abord dans les variables d'environnement (Docker / Hugging Face)
    aws_key = os.environ.get("AWS_ACCESS_KEY_ID")
    aws_secret = os.environ.get("AWS_SECRET_ACCESS_KEY")
    bucket_name = os.environ.get("AWS_BUCKET_NAME")
    file_path = os.environ.get("AWS_FILE_PATH")

    # 2. Si non trouvé (on est en local), on cherche dans st.secrets
    if not aws_key:
        try:
            aws_key = st.secrets["AWS_ACCESS_KEY_ID"]
            aws_secret = st.secrets["AWS_SECRET_ACCESS_KEY"]
            bucket_name = st.secrets["AWS_BUCKET_NAME"]
            file_path = st.secrets["AWS_FILE_PATH"]
        except Exception:
            st.error("Identifiants AWS introuvables (Environnement et Secrets).")
            st.stop()

    # 3. Connexion S3
    try:
        fs = s3fs.S3FileSystem(key=aws_key, secret=aws_secret, anon=False)
        s3_path = f"s3://{bucket_name}/{file_path}"
        
        with fs.open(s3_path, mode='rb') as f:
            return pd.read_parquet(f)
    except Exception as e:
        st.error(f"Erreur lors de la lecture du fichier S3 : {e}")
        st.stop()

# --- LOGIQUE DE SESSION STATE ---
if 'df' not in st.session_state:
    with st.spinner("Chargement des données depuis S3..."):
        st.session_state['df'] = load_data()

# Affichage Accueil
st.title("🚀 Bienvenue sur l'Observatoire des Défaillances")
st.write("""
Cette application permet d'analyser la santé économique des entreprises françaises.
Utilisez le menu à gauche pour naviguer entre les différentes analyses.
""")