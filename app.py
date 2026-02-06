import streamlit as st
import pandas as pd
import s3fs

st.set_page_config(page_title="Observatoire Entreprises", layout="wide")

@st.cache_data
def load_data():
    fs = s3fs.S3FileSystem(
        key = st.secrets["AWS_ACCESS_KEY_ID"],
        secret = st.secrets["AWS_SECRET_ACCESS_KEY"],
        anon = False
    )
    
    # On récupère le nom du bucket et le chemin depuis les secrets
    bucket_name = st.secrets["AWS_BUCKET_NAME"]
    file_path = st.secrets["AWS_FILE_PATH"]
    
    s3_path = f"s3://{bucket_name}/{file_path}"
    
    with fs.open(s3_path, mode='rb') as f:
        df = pd.read_parquet(f)
        
    df["Date_fermeture_finale"] = pd.to_datetime(df["Date_fermeture_finale"])
    return df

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