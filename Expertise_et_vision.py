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

# CSS personnalisé pour garantir le contraste et le design pro
st.markdown("""
    <style>
    /* Style pour les titres et sous-titres */
    .main-title {
        color: #FFFFFF; 
        text-shadow: 2px 2px 4px rgba(0,0,0,0.3);
        margin-top: 0;
    }
    /* Texte de présentation agrandi */
    .intro-text {
        font-size: 1.25rem; 
        line-height: 1.6; 
        color: #E0E7FF; 
        margin-bottom: 25px;
    }
    /* Style pour les tuiles de vision */
    .card-pilier {
        background-color: #ffffff; 
        padding: 20px; 
        border-radius: 10px; 
        border-left: 5px solid #1E3A8A; 
        height: 180px;
        box-shadow: 2px 2px 10px rgba(0,0,0,0.1);
    }
    .card-title {
        color: #1E3A8A; 
        font-size: 0.85rem; 
        font-weight: bold; 
        margin-bottom: 5px;
        text-transform: uppercase;
    }
    .card-value {
        color: #000000; 
        font-size: 1.2rem; 
        font-weight: bold; 
        margin-bottom: 10px;
    }
    .card-desc {
        color: #444444; 
        font-size: 0.85rem; 
        line-height: 1.3;
    }
    </style>
    """, unsafe_allow_html=True)

# --- 2. FONCTIONS DE CHARGEMENT & INFRASTRUCTURE ---
def check_or_wakeup_space(space_id, token):
    """Vérifie le statut d'un Space HF et tente de le réveiller si nécessaire"""
    if not space_id or not token:
        return "CONFIG_MISSING"
    
    # 1. On interroge d'abord l'API de statut général pour éviter la fausse 404 du /wakeup
    status_url = f"https://huggingface.co/api/spaces/{space_id}"
    headers = {"Authorization": f"Bearer {token}"}
    
    try:
        response = requests.get(status_url, headers=headers, timeout=5)
        if response.status_code == 200:
            stage = response.json().get("runtime", {}).get("stage", "UNKNOWN")
            
            # Si le space dort (PAUSED ou SLEEPING), on envoie l'ordre de réveil
            if stage in ["PAUSED", "SLEEPING", "STOPPED"]:
                wakeup_url = f"https://huggingface.co/api/spaces/{space_id}/wakeup"
                requests.post(wakeup_url, headers=headers, timeout=5)
                return "INITIALIZING"
                
            return stage
        elif response.status_code == 404:
            return "NOT_FOUND"
        else:
            return f"STATUS_{response.status_code}"
    except Exception:
        return "OFFLINE"

@st.cache_data(show_spinner=False)
def get_s3_row_count(file_key_name):
    """Récupère le nombre de lignes du Parquet sans charger le fichier en RAM"""
    keys = ["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_BUCKET_NAME"]
    creds = {k: os.environ.get(k) or st.secrets.get(k) for k in keys}
    file_path = os.environ.get(file_key_name) or st.secrets.get(file_key_name)
    if not creds["AWS_ACCESS_KEY_ID"]: return 5816238  # Fallback de secours
    try:
        fs = s3fs.S3FileSystem(key=creds["AWS_ACCESS_KEY_ID"], secret=creds["AWS_SECRET_ACCESS_KEY"], anon=False)
        s3_path = f"s3://{creds['AWS_BUCKET_NAME']}/{file_path}"
        with fs.open(s3_path, mode='rb') as f:
            metadata = pq.read_metadata(f)
            return metadata.num_rows
    except Exception:
        return 5816238

@st.cache_data(show_spinner=False)
def load_s3_image(file_key_name):
    keys = ["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_BUCKET_NAME"]
    creds = {k: os.environ.get(k) or st.secrets.get(k) for k in keys}
    file_path = os.environ.get(file_key_name) or st.secrets.get(file_key_name)
    try:
        fs = s3fs.S3FileSystem(key=creds["AWS_ACCESS_KEY_ID"], secret=creds["AWS_SECRET_ACCESS_KEY"], anon=False)
        s3_path = f"s3://{creds['AWS_BUCKET_NAME']}/{file_path}"
        with fs.open(s3_path, mode='rb') as f:
            return Image.open(io.BytesIO(f.read()))
    except Exception: 
        return None

# --- 3. INITIALISATION & DIAGNOSTIC ---
if 'total_rows' not in st.session_state:
    with st.status("🔮 Initialisation de l'intelligence économique...", expanded=False) as status:
        # Récupération des secrets pour les requêtes HF
        hf_token = os.environ.get("HF_TOKEN") or st.secrets.get("HF_TOKEN")
        api_space = os.environ.get("SPACE_API_ID") or st.secrets.get("SPACE_API_ID")
        mlflow_space = os.environ.get("SPACE_MLFLOW_ID") or st.secrets.get("SPACE_MLFLOW_ID")
        
        # Diagnostic propre des statuts
        st.session_state['status_api'] = check_or_wakeup_space(api_space, hf_token)
        st.session_state['status_mlflow'] = check_or_wakeup_space(mlflow_space, hf_token)
        
        # Chargement des métadonnées S3
        row_count = get_s3_row_count("AWS_FILE_PATH")
        st.session_state['total_rows'] = row_count
        st.session_state['user_photo'] = load_s3_image("AWS_MY_PHOTO_PATH")
        
        status.update(label=f"Système prêt : {row_count:,}".replace(",", " ") + " entreprises indexées", state="complete")

# --- 4. BARRE LATÉRALE ---
with st.sidebar:
    st.image("https://img.icons8.com/fluency/96/artificial-intelligence.png", width=50)
    st.title("Framework")
    
    with st.container(border=True):
        st.markdown("**Périmètre d'analyse**")
        st.caption(f"• {st.session_state['total_rows']:,}".replace(",", " ") + " Sociétés (SAS/SARL)\n• Données structurelles Insee\n• Historique 1975-2026")
    
    # Bloc de visualisation mis à jour
    with st.container(border=True):
        st.markdown("**Infrastructures distantes**")
        
        # Statut API Scoring
        status_api = str(st.session_state.get('status_api', 'UNKNOWN')).upper()
        if "RUNNING" in status_api or "STATUS_200" in status_api:
            st.caption("🟢 **API :** Prête")
        elif any(x in status_api for x in ["BUILDING", "INITIALIZING"]):
            st.caption("🟡 **API :** Démarrage...")
        else:
            st.caption(f"🔴 **API :** Hors ligne ({status_api})")
            
        # Statut Serveur MLflow
        status_mlflow = str(st.session_state.get('status_mlflow', 'UNKNOWN')).upper()
        if "RUNNING" in status_mlflow or "STATUS_200" in status_mlflow:
            st.caption("🟢 **MLflow :** Connecté")
        elif any(x in status_mlflow for x in ["BUILDING", "INITIALIZING"]):
            st.caption("🟡 **MLflow :** Initialisation...")
        else:
            st.caption(f"🔴 **MLflow :** Hors ligne ({status_mlflow})")

    st.divider()
    st.info("Mise à jour automatique via Airflow.")

# --- 5. HEADER & PROFIL ---
with st.container(border=True):
    c1, c2 = st.columns([1, 3], gap="large")
    
    with c1:
        if st.session_state.get('user_photo'):
            st.image(st.session_state['user_photo'], use_container_width=True)
        st.markdown("### Joël TERMONDJIAN")
        st.caption("🚀 Expert Banque & Data Scientist")
        st.markdown("---")
        st.markdown("📍 Arles, France")
        st.markdown("💼 20 ans d'Expertise Bancaire")

    with c2:
        st.markdown("<h1 class='main-title'>🛡️ Projet Égide : le carnet de santé économique au service du développement</h1>", unsafe_allow_html=True)
        
        st.markdown("""
            <p class='intro-text'>
            <strong>Égide</strong> agit comme un <strong>carnet de santé prédictif</strong> pour l'entreprise. 
            L'intelligence artificielle analyse les indicateurs structurels pour établir un diagnostic des besoins 
            nécessaires à 1, 2 et 3 ans afin de garantir une croissance pérenne.
            </p>
            """, unsafe_allow_html=True)

        # --- SECTION AMBITION ---
        st.markdown("#### 🎯 Ambitions : Planification des leviers de soutien")
        a1, a2 = st.columns(2)
        with a1:
            st.markdown("""
            - **Anticipation de Trésorerie :** Identifier les cycles nécessitant un renforcement des lignes de court terme (indice de besoin financier).
            - **Soutien Social & Fiscal :** Planifier les moments clés pour solliciter des dispositifs d'aide ou d'étalement (ex: URSSAF).
            """)
        with a2:
            st.markdown("""
            - **Conseil Stratégique :** Apporter aux experts-comptables une vision prospective pour un accompagnement adapté et cadencé.
            - **Facilitation d'Investissement :** Détecter les fenêtres d'opportunité pour le financement d'actifs et l'accès aux aides publiques.
            """)

        st.write("") 
        p1, p2, p3 = st.columns(3)
        p1.info("**🏦 Banques**\n\nPasser d'une analyse de risque à une approche de conseil en financement proactif.")
        p2.success("**📊 Experts-comptables**\n\nÉtablir une feuille de route stratégique basée sur les besoins réels de l'entreprise.")
        p3.warning("**🏛️ Institutions**\n\nPiloter la vitalité du tissu local en ciblant les leviers de soutien.")

st.divider()

# --- 6. VISION STRATÉGIQUE ---
st.markdown("### 🎯 Ma Vision de l'Analyse")
st.write("L'analyse ne se limite pas aux chiffres, elle décrypte l'ADN profond de l'entreprise.")

st.write("")
v1, v2, v3, v4 = st.columns(4)

def render_pilier(titre, valeur, desc):
    st.markdown(f"""
    <div class="card-pilier">
        <div class="card-title">{titre}</div>
        <div class="card-value">{valeur}</div>
        <div class="card-desc">{desc}</div>
    </div>
    """, unsafe_allow_html=True)

with v1: render_pilier("⏳ MATURITÉ", "Survie critique", "Analyse des cycles de vie post-création.")
with v2: render_pilier("🏭 SECTEURS", "Tensions Métiers", "Identification des risques systémiques.")
with v3: render_pilier("⚖️ STRUCTURE", "Résilience", "Impact de la forme juridique et des effectifs.")
with v4: render_pilier("📍 TERRITOIRE", "Effet Cluster", "Dynamiques de l'écosystème local.")

st.write("")
st.info("""
**En bref :** Cette méthode combine analyse sectorielle et indicateurs structurels pour une vision préventive du risque. 
L'objectif est de comprendre la mécanique de l'entreprise pour mieux protéger son avenir.
""")

st.caption("✨ Application conçue pour l'aide à la décision et le pilotage des risques d'entreprises.")