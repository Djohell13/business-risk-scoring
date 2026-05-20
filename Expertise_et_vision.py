import streamlit as st
import pandas as pd
import pyarrow.parquet as pq
import s3fs
import os
import requests
from PIL import Image
import io

# --- 1. CONFIGURATION ---
st.set_page_config(page_title="Projet Égide | Expertise & Vision", layout="wide")

# CSS avec min-height pour empêcher le saut de mise en page
st.markdown("""
    <style>
    .card-pilier {
        background-color: #ffffff; 
        padding: 20px; 
        border-radius: 10px; 
        border-left: 5px solid #1E3A8A; 
        min-height: 180px; 
        box-shadow: 2px 2px 10px rgba(0,0,0,0.1);
        margin-bottom: 10px;
    }
    .main-title { color: #1E3A8A; }
    </style>
    """, unsafe_allow_html=True)

# --- 2. FONCTIONS DE CHARGEMENT ---

@st.cache_data(show_spinner=False)
def load_data():
    aws_key = os.environ.get("AWS_ACCESS_KEY_ID") or st.secrets.get("AWS_ACCESS_KEY_ID")
    aws_secret = os.environ.get("AWS_SECRET_ACCESS_KEY") or st.secrets.get("AWS_SECRET_ACCESS_KEY")
    bucket_name = os.environ.get("AWS_BUCKET_NAME") or st.secrets.get("AWS_BUCKET_NAME")
    file_path = os.environ.get("AWS_FILE_PATH") or st.secrets.get("AWS_FILE_PATH")
    
    fs = s3fs.S3FileSystem(key=aws_key, secret=aws_secret, anon=False)
    s3_path = f"s3://{bucket_name}/{file_path}"
    with fs.open(s3_path, mode='rb') as f:
        data = pd.read_parquet(f)
    return data

@st.cache_data(show_spinner=False)
def load_s3_image(file_key_name):
    aws_key = os.environ.get("AWS_ACCESS_KEY_ID") or st.secrets.get("AWS_ACCESS_KEY_ID")
    aws_secret = os.environ.get("AWS_SECRET_ACCESS_KEY") or st.secrets.get("AWS_SECRET_ACCESS_KEY")
    bucket = os.environ.get("AWS_BUCKET_NAME") or st.secrets.get("AWS_BUCKET_NAME")
    file_path = os.environ.get(file_key_name) or st.secrets.get(file_key_name)
    
    try:
        fs = s3fs.S3FileSystem(key=aws_key, secret=aws_secret, anon=False)
        with fs.open(f"s3://{bucket}/{file_path}", mode='rb') as f:
            return Image.open(io.BytesIO(f.read()))
    except Exception:
        return None

# --- 3. INITIALISATION STABLE ---
if 'initialized' not in st.session_state:
    with st.status("🔮 Initialisation des modules...", expanded=True) as status:
        st.session_state['df'] = load_data()
        st.session_state['user_photo'] = load_s3_image("AWS_MY_PHOTO_PATH")
        st.session_state['initialized'] = True
        status.update(label="Système opérationnel", state="complete")

# --- 4. HEADER & PROFIL (Stable) ---
with st.container():
    c1, c2 = st.columns([1, 3], gap="large")
    with c1:
        # Largeur fixe pour empêcher le mouvement
        if st.session_state.get('user_photo'):
            st.image(st.session_state['user_photo'], width=220)
        else:
            st.write("---")
                
    with c2:
        st.markdown("<h1 class='main-title'>🛡️ Projet Égide</h1>", unsafe_allow_html=True)
        st.write("Description ici...")

# --- 5. SECTION VISION (Fixe) ---
v1, v2, v3, v4 = st.columns(4)

def render_pilier(titre, valeur, desc):
    st.markdown(f"""
    <div class="card-pilier">
        <div style="font-weight:bold; color:#1E3A8A;">{titre}</div>
        <div style="font-size:1.2rem;">{valeur}</div>
        <div style="font-size:0.85rem;">{desc}</div>
    </div>
    """, unsafe_allow_html=True)

with v1: render_pilier("⏳ MATURITÉ", "Survie critique", "Analyse des cycles.")
with v2: render_pilier("🏭 SECTEURS", "Tensions Métiers", "Identification des risques systémiques.")
with v3: render_pilier("⚖️ STRUCTURE", "Résilience", "Impact de la forme juridique.")
with v4: render_pilier("📍 TERRITOIRE", "Effet Cluster", "Dynamiques de l'écosystème local.")

st.write("")
st.info("**En bref :** Cette méthode combine analyse sectorielle et indicateurs structurels pour une vision préventive du risque.")
st.caption("✨ Application conçue pour l'aide à la décision.")