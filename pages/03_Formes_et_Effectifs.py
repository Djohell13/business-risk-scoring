import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import s3fs
import os
from plotly.subplots import make_subplots

# 1. Ajustement du titre de l'onglet
st.set_page_config(page_title="Formes et Effectifs", layout="wide")

@st.cache_data
def load_data_fallback():
    # Priorité Environnement (Docker/HF)
    aws_key = os.environ.get("AWS_ACCESS_KEY_ID")
    aws_secret = os.environ.get("AWS_SECRET_ACCESS_KEY")
    bucket_name = os.environ.get("AWS_BUCKET_NAME")
    file_path = os.environ.get("AWS_FILE_PATH")

    # Fallback Local (Secrets)
    if not aws_key:
        try:
            aws_key = st.secrets["AWS_ACCESS_KEY_ID"]
            aws_secret = st.secrets["AWS_SECRET_ACCESS_KEY"]
            bucket_name = st.secrets["AWS_BUCKET_NAME"]
            file_path = st.secrets["AWS_FILE_PATH"]
        except Exception:
            return None

    try:
        fs = s3fs.S3FileSystem(key=aws_key, secret=aws_secret, anon=False)
        s3_path = f"s3://{bucket_name}/{file_path}"
        with fs.open(s3_path, mode='rb') as f:
            return pd.read_parquet(f)
    except Exception as e:
        st.error(f"Erreur de connexion S3 : {e}")
        return None

# --- LOGIQUE DE RÉCUPÉRATION DU DF ---
if 'df' in st.session_state and st.session_state['df'] is not None:
    df = st.session_state['df']
else:
    with st.spinner("🔄 Récupération des données depuis S3..."):
        df = load_data_fallback()
        if df is not None:
            st.session_state['df'] = df
        else:
            st.error("❌ Impossible de charger les données. Vérifiez vos secrets AWS.")
            st.stop()


# --- 2. FILTRES SIDEBAR ---
with st.sidebar:
    st.header("📍 Choix du périmètre géographique")
    
    # Préparation des options
    dept_options = ["Toute la France"] + sorted(df["Code du département de l'établissement"].unique().tolist())

    # Sélecteur mis en avant
    dept_sel = st.selectbox(
        "Choisir un département :", 
        options=dept_options,
        index=0,
        help="Sélectionnez un département spécifique pour filtrer l'ensemble des graphiques et indicateurs de la page."
    )
    
    # Indicateur de volume en sidebar
    if dept_sel == "Toute la France":
        count_ent = len(df)
        st.caption(f"🌍 Analyse globale sur {count_ent:,} établissements".replace(',', ' '))
    else:
        count_ent = len(df[df["Code du département de l'établissement"] == dept_sel])
        st.caption(f"📍 Focus Dept {dept_sel} : {count_ent:,} établissements".replace(',', ' '))

    st.divider()

# --- 3. SÉLECTION FINALE & RÉSUMÉ ---
if dept_sel == "Toute la France":
    df_selection = df.copy()
    label_zone = "l'ensemble de la France y compris les DOM"
else:
    df_selection = df[df["Code du département de l'établissement"] == dept_sel]
    label_zone = f"le département {dept_sel}"

# --- 3. Les Formes Juridiques ---
st.title("📊 3. Formes Juridiques et Effectifs")

st.markdown("""
Analyse de la répartition structurelle du parc : typologie des statuts et poids des effectifs salariés.
""")

st.divider()

# --- PARTIE 1 : FORMES JURIDIQUES ---

st.subheader("⚖️ Les Fermetures : SARL vs SAS")

mapping = {5499: "SARL", 5710: "SAS"}
color_map = {"SARL": "#1f77b4", "SAS": "#ff7f0e"}

def get_counts(filter_condition=None):
    base = df_selection[df_selection["Catégorie juridique de l'unité légale"].isin([5499, 5710])]
    if filter_condition is not None:
        base = base[base["fermeture"] == filter_condition]
    counts = base["Catégorie juridique de l'unité légale"].map(mapping).value_counts()
    return counts.sort_index()

data_list = [get_counts(), get_counts(0), get_counts(1)]
titles = ["Parc Total", "Sociétés Ouvertes", "Sociétés Fermées"]

fig_pie = make_subplots(rows=1, cols=3, specs=[[{'type':'domain'}]*3], subplot_titles=titles)

for i, data in enumerate(data_list, 1):
    if not data.empty:
        fig_pie.add_trace(
            go.Pie(
                labels=data.index, values=data.values, 
                marker=dict(colors=[color_map.get(l, "gray") for l in data.index]),
                textinfo='percent', hole=0.4,
                hovertemplate="<b>%{label}</b><br>Volume : %{value}<extra></extra>"
            ), row=1, col=i
        )

fig_pie.update_layout(height=500, showlegend=True, legend=dict(orientation="h", y=-0.1, x=0.5, xanchor="center"))
st.plotly_chart(fig_pie, use_container_width=True)

# --- ANALYSE DYNAMIQUE MÉTIER ---

total_fermees = data_list[2].sum()
if total_fermees > 0:
    pct_sas_fermees = (data_list[2].get("SAS", 0) / total_fermees) * 100
    pct_sarl_fermees = (data_list[2].get("SARL", 0) / total_fermees) * 100
    
    st.info(f"""
    **🔍 Lecture de l'expert :**
    - Sur l'échantillon des fermetures, la **{'SAS' if pct_sas_fermees > pct_sarl_fermees else 'SARL'}** représente {max(pct_sas_fermees, pct_sarl_fermees):.1f}% des arrêts d'activité.
    - **Le point d'attention :** Comparez le graphique "Sociétés Fermées" au "Parc Total". Si la proportion d'un statut augmente significativement dans le cercle des fermetures, cela peut indiquer une plus grande vulnérabilité intrinsèque de cette forme juridique.
    """)

st.divider()

# --- PARTIE 2 : EFFECTIFS ---
st.subheader("👥 Les Fermetures en fonction de l'effectif de l'Entreprise")

# 1. Configuration des labels pour la lecture métier
tranche_map = {
    "0": "0 salarié",
    "1": "1 à 2 salariés",
    "3": "3 à 5 salariés",
    "6": "6 à 9 salariés",
    "10": "10 à 19 salariés",
    "20": "20 à 49 salariés",
}

order = sorted(df_selection["Tranche_effectif_num"].unique())

def get_effectif_counts(filter_condition=None):
    base = df_selection.copy()
    if filter_condition is not None:
        base = base[base["fermeture"] == filter_condition]
    counts = base["Tranche_effectif_num"].value_counts().reindex(order, fill_value=0)
    return counts

eff_data_list = [get_effectif_counts(), get_effectif_counts(0), get_effectif_counts(1)]
eff_titles = ["Parc Total", "Sociétés Ouvertes", "Sociétés Fermées"]

# 2. Création de la figure
fig_eff = make_subplots(
    rows=1, cols=3, 
    specs=[[{'type':'domain'}]*3],
    subplot_titles=eff_titles
)

colors_scale = px.colors.sequential.Blues_r

for i, data in enumerate(eff_data_list, 1):
    if not data.empty and data.sum() > 0:
        labels_lisibles = [tranche_map.get(str(x), f"Tranche {x}") for x in data.index]
        
        fig_eff.add_trace(
            go.Pie(
                labels=labels_lisibles,
                values=data.values, 
                marker=dict(colors=colors_scale),
                textinfo='percent',
                hole=0.4,
                hovertemplate="<b>%{label}</b><br>Volume: %{value}<br>Part: %{percent}<extra></extra>"
            ), 
            row=1, col=i
        )

# 3. Layout et ajustements
fig_eff.update_layout(
    height=500,
    legend_title="Tranches d'effectifs :",
    legend=dict(
        orientation="h", 
        yanchor="bottom", 
        y=-0.25,
        xanchor="center", 
        x=0.5
    ),
    margin=dict(t=80, b=100)
)

st.plotly_chart(fig_eff, use_container_width=True)

# --- ANALYSE DYNAMIQUE MÉTIER ---

counts_fermes = eff_data_list[2]
if not counts_fermes.empty and counts_fermes.sum() > 0:
    tpe_fermes = counts_fermes.loc[counts_fermes.index.isin([0, 1])].sum()
    part_tpe = (tpe_fermes / counts_fermes.sum()) * 100
    
    st.info(f"""
    **🔍 Note descriptive :** Les petites structures (0 à 2 salariés) représentent **{part_tpe:.1f}%** des fermetures sur cette sélection. 
    Cette donnée permet de mesurer si l'attrition concerne majoritairement l'auto-emploi ou si elle touche des structures ayant un impact social plus large (employeurs).
    """)

st.divider()

st.markdown(
    "<div style='text-align: center; color: gray; font-size: 0.8em;'>"
    "Source : Base SIRENE & Bilans Publics | Méthodologie limitée aux formes juridiques SAS et SARL."
    "</div>", 
    unsafe_allow_html=True
)