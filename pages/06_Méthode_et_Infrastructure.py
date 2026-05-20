import streamlit as st
import s3fs
import os
import pandas as pd

# --- CONFIGURATION ---
st.set_page_config(page_title="Audit & Méthodologie", layout="wide")

# --- CHARGEMENT AUTOMATIQUE (POUR ÉVITER LE KEYERROR) ---
@st.cache_data(show_spinner=False)
def load_data_from_s3():
    aws_key = os.environ.get("AWS_ACCESS_KEY_ID") or st.secrets.get("AWS_ACCESS_KEY_ID")
    aws_secret = os.environ.get("AWS_SECRET_ACCESS_KEY") or st.secrets.get("AWS_SECRET_ACCESS_KEY")
    bucket = os.environ.get("AWS_BUCKET_NAME") or st.secrets.get("AWS_BUCKET_NAME")
    file_path = st.secrets.get("AWS_FILE_PATH") 
    
    fs = s3fs.S3FileSystem(key=aws_key, secret=aws_secret, anon=False)
    with fs.open(f"s3://{bucket}/{file_path}", mode='rb') as f:
        return pd.read_parquet(f)

# Initialisation sécurisée
if 'df_preds' not in st.session_state or st.session_state['df_preds'] is None:
    with st.spinner("Chargement des données de référence..."):
        st.session_state['df_preds'] = load_data_from_s3()

# --- TITRE ---
st.title("⚙️ 6. Infrastructure & Ingénierie des Données")
st.markdown("""
Analyse de la chaîne de valeur : du signal brut à la prédiction affinée. 
Cette page détaille la rigueur méthodologique appliquée pour garantir la fiabilité du score **Bouclier**.
""")

st.divider()

# --- SECTION 1 : LE PIPELINE DE DONNÉES ---
st.subheader("🚀 Le Pipeline d'Ingénierie")

col1, col2, col3, col4 = st.columns(4)

with col1:
    st.markdown("### 📥 1. Acquisition")
    st.write("**Source :** Flux SIRENE (Insee).")
    st.write("**Volume Brut :** 6,6 Millions de sociétés analysées.")
    st.caption("Récupération en temps réel des créations, modifications et radiations.")

with col2:
    st.markdown("### 🔍 2. Filtrage")
    st.write("**Population cible :** 5,8 Millions d'entités.")
    st.write("**Critères :** SAS & SARL, < 50 salariés, Bilans publics.")
    st.caption("Focus sur le segment le plus dynamique et le plus exposé du tissu français.")

with col3:
    st.markdown("### 🧹 3. Raffinement")
    st.write("**Nettoyage :** Imputation des données manquantes.")
    st.write("**Spécificité :** Intégration complète de l'ESS (Économie Sociale et Solidaire).")
    st.caption("Traitement des valeurs aberrantes et normalisation sectorielle.")

with col4:
    st.markdown("### 🧪 4. Validation")
    st.write("**Cross-check :** Pappers.")
    st.write("**Qualité :** Audit de cohérence sur les derniers statuts juridiques.")
    st.caption("Vérification de la véracité des signaux de fermeture.")

st.divider()

# --- SECTION 2 : ARCHITECTURE DU MODÈLE ---
st.subheader("🧠 Intelligence Prédictive")

left_col, right_col = st.columns([1.5, 1])

with left_col:
    with st.container(border=True):
        st.markdown("#### Modélisation AFT (Accelerated Failure Time)")
        st.write("""
        Contrairement à un modèle de classification classique qui dit 'Oui' ou 'Non', notre moteur 
        **XGBoost appliqué à l'Analyse de Survie** mesure la 'vitesse' à laquelle le temps s'écoule pour une entreprise.
        """)
        
        st.markdown("""
        - **Algorithme :** Gradient Boosting (XGBoost)
        - **Fonction de perte :** NLogLik (Negative Log-Likelihood)
        - **Précision :** 1.36 (Capture 86% des trajectoires de dégradation)
        """)
        
        st.info("💡 **Pourquoi l'AFT ?** Cela permet de prédire non seulement le risque, mais surtout l'échéance du risque (1, 2 ou 3 ans).")

with right_col:
    with st.container(border=True):
        st.markdown("#### 📊 État du Périmètre Étudié")
        
        # On calcule les chiffres en temps réel à partir de ton fichier chargé
        df_master = st.session_state['df_preds']
        
        total_rows = len(df_master)
        nb_vivantes = len(df_master[df_master['fermeture'] == 0])
        nb_fermees = len(df_master[df_master['fermeture'] == 1])
        
        # Affichage dynamique avec les chiffres réels du fichier
        st.markdown(f"""
        - **Volume total traité :** {total_rows:,}
        - **Établissements actifs (Scorés) :** **{nb_vivantes:,}**
        - **Historique de défaillances :** **{nb_fermees:,}**
        """)
        
        # La barre de progression représente maintenant le ratio réel Vivantes/Total
        ratio = nb_vivantes / total_rows
        st.progress(ratio)
        
        st.caption(f"Taux d'activité du périmètre : {ratio*100:.1f}%")

st.divider()

# --- SECTION 3 : EXPLORATORY DATA ANALYSIS (EDA) ---
st.subheader("📊 Analyse Exploratoire (EDA)")
st.write("""
Avant la mise en production, chaque variable a subi un audit statistique complet pour isoler 
les corrélations réelles des faux signaux (biais géographiques ou saisonniers).
""")

# Rappel des piliers
eda1, eda2, eda3, eda4 = st.columns(4)
eda1.metric("Géographie", "95 Dépts", "Analysés")
eda2.metric("Secteurs", "21 Sections", "APE")
eda3.metric("Effectifs", "Signaux Faibles", "RH")
eda4.metric("Juridique", "Gouvernance", "Pérennité")

st.divider()
st.caption("ℹ️ Méthodologie certifiée interne - Mise à jour des modèles : Mars 2026")