import streamlit as st
import requests
import pandas as pd
import s3fs
import os

# --- 1. CONFIGURATION DE LA PAGE ---
if "set_page_config" not in st.session_state:
    st.set_page_config(layout="wide", page_title="Business Risk Simulator", page_icon="📈")
    st.session_state["set_page_config"] = True

# URL de l'API
API_URL = "https://djohell-api-business-risk.hf.space/predict"

# --- UTILITAIRE DE CHARGEMENT SÉCURISÉ ---
def get_config(key):
    """Récupère une config depuis l'environnement ou les secrets sans planter."""
    if os.environ.get(key):
        return os.environ.get(key)
    try:
        return st.secrets.get(key)
    except:
        return None

@st.cache_data(show_spinner=False)
def load_data_from_s3():
    aws_key = get_config("AWS_ACCESS_KEY_ID")
    aws_secret = get_config("AWS_SECRET_ACCESS_KEY")
    bucket = get_config("AWS_BUCKET_NAME")
    file_path = get_config("AWS_FILE_PATH")
    
    if not all([aws_key, aws_secret, bucket, file_path]):
        st.error("Configuration manquante (Vérifiez les Secrets/Variables dans Settings).")
        return None

    fs = s3fs.S3FileSystem(key=aws_key, secret=aws_secret, anon=False)
    with fs.open(f"s3://{bucket}/{file_path}", mode='rb') as f:
        return pd.read_parquet(f)

def render_simulation_page():
    st.title("7. 🧪 Projection Personnalisée de Résilience")
    
    # --- 2. RÉCUPÉRATION DES DONNÉES ---
    if 'df' not in st.session_state or st.session_state['df'] is None:
        with st.spinner("Chargement des données de référence..."):
            st.session_state['df'] = load_data_from_s3()

    df = st.session_state['df']
    if df is None:
        st.stop()

    # Identification intelligente des colonnes
    col_dept = next((c for c in df.columns if "dept" in c.lower() or "département" in c.lower()), None)
    col_ape_code = next((c for c in df.columns if "code_ape" in c.lower() or "ape" in c.lower()), None)
    col_ape_label = next((c for c in df.columns if "libelle" in c.lower() and "ape" in c.lower()), col_ape_code)

    if not col_dept or not col_ape_code:
        st.error("❌ Structure de données source incompatible.")
        return

    try:
        series_deps = df[col_dept].dropna().astype(str)
        liste_deps = sorted([d.split('.')[0].zfill(2) if d.replace('.0','').isdigit() else d.upper() for d in series_deps.unique()])
        
        df_ape = df[[col_ape_code, col_ape_label]].drop_duplicates().dropna()
        df_ape['display'] = df_ape[col_ape_label].astype(str) + " (" + df_ape[col_ape_code].astype(str) + ")"
        dict_ape = pd.Series(df_ape[col_ape_code].values, index=df_ape['display']).to_dict()
        liste_labels_ape = sorted(list(dict_ape.keys()))
    except Exception as e:
        st.error(f"💥 Erreur lors de la préparation : {e}")
        return

    # --- 3. FORMULAIRE ---
    with st.container(border=True):
        with st.form("simulation_form"):
            col1, col2 = st.columns(2)
            with col1:
                age = st.slider("Âge de l'entreprise (années)", 0.0, 8.0, 0.0, 0.5)
                effectif = st.selectbox("Tranche d'effectif", options=[0, 1, 2, 3, 11, 12], 
                                        format_func=lambda x: {0:"0 sal", 1:"1-2 sal", 2:"3-5 sal", 3:"6-9 sal", 11:"10-19 sal", 12:"20-49 sal"}.get(x, f"Code {x}"))
                is_ess = st.selectbox("Structure ESS", options=[0, 1], format_func=lambda x: "Oui" if x == 1 else "Non")
            with col2:
                dep_choisi = st.selectbox("Département", options=liste_deps, index=liste_deps.index("13") if "13" in liste_deps else 0)
                ape_label = st.selectbox("Secteur (APE)", options=liste_labels_ape)
                ape_code = str(dict_ape[ape_label]).zfill(2)[:2]
                juridique = st.selectbox("Forme Juridique", options=["5499", "5710"], format_func=lambda x: "SARL / EURL" if x == "5499" else "SAS / SASU")
            
            submit = st.form_submit_button("Lancer le diagnostic 🚀", use_container_width=True)

    # --- 4. TRAITEMENT ---
    if submit:
        hf_token = get_config('HF_TOKEN')
        headers = {"Authorization": f"Bearer {hf_token}", "Content-Type": "application/json"} if hf_token else {"Content-Type": "application/json"}
        payload = {
            "age_estime": float(age),
            "Tranche_effectif_num": int(effectif),
            "code_departement": str(dep_choisi),
            "code_ape": ape_code,
            "categorie_juridique": str(juridique),
            "is_ess": int(is_ess)
        }

        try:
            with st.spinner("Analyse par l'IA..."):
                response = requests.post(API_URL, json=payload, headers=headers, timeout=15)
                
            if response.status_code == 200:
                res = response.json()
                diag = res.get("diagnostic", {})
                profil = str(diag.get("profil_global", "INCONNU")).upper().strip()
                
                if "SAIN" in profil:
                    st.balloons()
                elif "CRITIQUE" in profil:
                    st.snow()

                st.markdown(f"### 🎯 Diagnostic : {profil}")
                
                probs = res.get("probabilites_fermeture", {})
                m1, m2, m3 = st.columns(3)
                m1.metric("Risque 1 an", probs.get("1_an", "N/A"))
                m2.metric("Risque 2 ans", probs.get("2_ans", "N/A"))
                m3.metric("Risque 3 ans", probs.get("3_ans", "N/A"))
            else:
                st.error(f"Erreur API ({response.status_code})")
        except Exception as e:
            st.error(f"Erreur technique : {e}")

if __name__ == "__main__":
    render_simulation_page()