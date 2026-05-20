import streamlit as st
import pandas as pd
import plotly.express as px
import requests
import s3fs
import os

# 1. Configuration de la page
st.set_page_config(page_title="Projection Stratégique", layout="wide")

# --- FONCTION SECURE CONFIG ---
def get_config(key):
    # Cherche d'abord dans les variables d'environnement (Settings HF)
    # puis dans st.secrets si disponible
    return os.environ.get(key) or (st.secrets.get(key) if "st.secrets" in globals() else None)

# --- FONCTION GEOJSON ---
@st.cache_data
def get_france_geojson():
    repo_url = "https://raw.githubusercontent.com/gregoiredavid/france-geojson/master/departements-version-simplifiee.geojson"
    try:
        return requests.get(repo_url).json()
    except:
        return None

# --- CHARGEMENT ROBUSTE ---
@st.cache_data(show_spinner=True)
def load_data_from_s3():
    aws_key = get_config("AWS_ACCESS_KEY_ID")
    aws_secret = get_config("AWS_SECRET_ACCESS_KEY")
    bucket = get_config("AWS_BUCKET_NAME")
    file_path = get_config("AWS_FILE_PATH")

    if not all([aws_key, aws_secret, bucket, file_path]):
        st.error("Erreur : Configuration AWS manquante dans les Secrets du Space.")
        return None
    
    try:
        fs = s3fs.S3FileSystem(key=aws_key, secret=aws_secret, anon=False)
        with fs.open(f"s3://{bucket}/{file_path}", mode='rb') as f:
            return pd.read_parquet(f)
    except Exception as e:
        st.error(f"Erreur lors du chargement S3 : {e}")
        return None

# --- APP LOGIC ---
if 'df_preds' not in st.session_state or st.session_state['df_preds'] is None:
    st.session_state['df_preds'] = load_data_from_s3()

if st.session_state['df_preds'] is not None:
    df_proj = st.session_state['df_preds'].copy()
    # Filtrage propre
    if 'Statut_Expert' in df_proj.columns:
        df_proj = df_proj[df_proj['Statut_Expert'] != '⚫ FERMÉ'].copy()
    
    # Nettoyage département
    col_dept = "Code du département de l'établissement"
    if col_dept in df_proj.columns:
        df_proj["dep_code"] = df_proj[col_dept].astype(str).str.strip().str.zfill(2)
        df_proj = df_proj[~df_proj["dep_code"].str.startswith('97')]
else:
    st.warning("Données indisponibles.")
    st.stop()

# --- TITRE & UI ---
st.title("🔮 5. Horizon 2026-2029 : Pilotage de la Résilience Territoriale.")

# --- BARRE DES HORIZONS (PLACÉE EN HAUT POUR L'INTERACTIVITÉ) ---
st.session_state['horizon_val'] = st.select_slider(
    "Choisissez l'horizon :", 
    options=[1, 2, 3],
    format_func=lambda x: f"N+{x}",
    key="horizon_selector"
)
h_val = st.session_state['horizon_val']

# --- CALCULS ---
seuil = 10
col_curr = f"Prob_{h_val}an" if h_val == 1 else f"Prob_{h_val}ans"

df_proj['is_fragile_N1'] = (df_proj['Prob_1an'] > seuil).astype(int)
df_proj['is_fragile_curr'] = (df_proj[col_curr] > seuil).astype(int)

if h_val == 1:
    df_proj['val_metier'] = df_proj['is_fragile_N1']
    label_vol, label_delta = "Entreprises fragiles (Stock actuel)", "Inventaire"
else:
    df_proj['val_metier'] = ((df_proj['is_fragile_curr'] == 1) & (df_proj['is_fragile_N1'] == 0)).astype(int)
    label_vol, label_delta = "Nouveaux basculements (Flux)", "Dégradations"

map_data = df_proj.groupby("dep_code").agg({'is_fragile_curr': 'mean', 'val_metier': 'sum'}).reset_index()
map_data['Taux_Fragilite'] = map_data['is_fragile_curr'] * 100
moyenne_nat = map_data['Taux_Fragilite'].mean()
map_data['Indice'] = (map_data['Taux_Fragilite'] / moyenne_nat * 100) if moyenne_nat > 0 else 100

# --- GRAPHIQUES ---
col_map, col_stats = st.columns([1.6, 1])

with col_map:
    geojson = get_france_geojson()
    if geojson:
        fig_map = px.choropleth(
            map_data, geojson=geojson, locations="dep_code", featureidkey="properties.code",
            color='Indice', color_continuous_scale="RdYlGn_r", range_color=(90, 110),
            scope='europe', height=500
        )
        fig_map.update_geos(fitbounds="locations", visible=False)
        st.plotly_chart(fig_map, use_container_width=True)

with col_stats:
    st.metric(label_vol, f"{int(map_data['val_metier'].sum()):,}".replace(',', ' '))
    st.write("Secteurs les plus impactés :")
    secteurs = (df_proj.groupby('libelle_section_ape')['is_fragile_curr'].mean() * 100).nlargest(5)
    st.bar_chart(secteurs)

# --- FIN ---
st.divider()
st.caption("ℹ️ Source : Base SIRENE & Bilans Publics")