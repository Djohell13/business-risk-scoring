import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import s3fs
import os
import requests
from plotly.subplots import make_subplots

# 1. Ajustement du titre de l'onglet
st.set_page_config(page_title="Analyse territoriale", layout="wide")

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
st.sidebar.header("Filtres")

dept_options = sorted(df["Code du département de l'établissement"].unique())

st.divider()

# --- 1. CHARGEMENT DU GEOJSON ---
@st.cache_data
def get_geojson():
    # Dépôt fiable pour les contours des départements français
    repo_url = "https://raw.githubusercontent.com/gregoiredavid/france-geojson/master/departements-version-simplifiee.geojson"
    try:
        response = requests.get(repo_url)
        return response.json()
    except Exception as e:
        st.error(f"Erreur lors du chargement du GeoJSON : {e}")
        return None

geojson_france = get_geojson()

# --- 2. GESTION DES DONNÉES ET FILTRES ---

df["Code du département de l'établissement"] = df["Code du département de l'établissement"].astype(str).str.zfill(2)

dept_options = sorted(df["Code du département de l'établissement"].unique())

st.sidebar.header("Filtres Géographiques")
dept_sel = st.sidebar.multiselect(
    "📍 Sélectionner les départements à analyser :", 
    options=dept_options,
    default=dept_options
)

# Application de la sélection
df_selection = df[df["Code du département de l'établissement"].isin(dept_sel)]

# --- 3. PRÉPARATION DES DONNÉES CARTE ---

df_dept_stats = (
    df_selection.groupby("Code du département de l'établissement")
    .agg(taux_fermeture=("fermeture", "mean"))
    .reset_index()
)
df_dept_stats["taux_pct"] = (df_dept_stats["taux_fermeture"] * 100).round(2)

# B. CALCUL DE LA VRAIE MOYENNE (Nationale ou de la sélection)

vraie_moyenne = (df_selection["fermeture"].mean() * 100)

# --- 2. CRÉATION DE LA CARTE ---
st.subheader("🗺️ Carte du risque par département")

# --- CARTE 1 : INDICE DE SINISTRALITÉ ---
if geojson_france and not df_dept_stats.empty:
    fig_map = px.choropleth(
        df_dept_stats,
        geojson=geojson_france,
        locations="Code du département de l'établissement",
        featureidkey="properties.code",
        color="taux_pct",
        color_continuous_scale="RdBu_r", 
        color_continuous_midpoint=vraie_moyenne,
        scope="europe",
        title=f"📍 Indice de sinistralité géographique (Référence : {vraie_moyenne:.2f}%)",
        labels={'taux_pct': 'Taux de fermeture (%)'}
    )

    # Alignement identique à la carte de résilience
    fig_map.update_geos(
        fitbounds="locations", 
        visible=False
    )

    fig_map.update_layout(
        margin={"r":0, "t":80, "l":0, "b":0}, 
        height=700,                         
        coloraxis_colorbar=dict(
            title="Risque (%)", 
            ticksuffix="%",
            lenmode='fraction', len=0.75      
        )
    )

    st.plotly_chart(fig_map, use_container_width=True)
    
    st.info(f"💡 Le point d'équilibre de la carte (blanc) est fixé à **{vraie_moyenne:.2f}%**.")

else:
    st.warning("⚠️ Aucune donnée à afficher sur la carte avec les filtres actuels.")

st.divider()

# ------- Graph 2 -----------------------------------------------------

df_resilience = (
    df_selection[df_selection["fermeture"] == 0]
    .groupby("Code du département de l'établissement")
    .agg(
        total=("age_estime", "count"),
        plus_de_10ans=("age_estime", lambda x: (x > 10).sum())
    )
    .reset_index()
)

# Calcul du taux de "vieilles" entreprises
df_resilience["taux_vieux"] = (df_resilience["plus_de_10ans"] / df_resilience["total"] * 100).round(2)

# 2. Création de la carte
st.markdown("---")
st.subheader("🛡️ Analyse de la Résilience (Longévité)")

# --- CARTE 2 : ANALYSE DE LA RÉSILIENCE ---
if not df_resilience.empty:
    fig_res = px.choropleth(
        df_resilience,
        geojson=geojson_france,
        locations="Code du département de l'établissement",
        featureidkey="properties.code",
        color="taux_vieux",
        color_continuous_scale="Cividis_r", 
        scope="europe",
        title="🛡️ Part des entreprises de plus de 10 ans (Structures ouvertes)",
        labels={'taux_vieux': '% > 10 ans'}
    )

    fig_res.update_geos(
        fitbounds="locations", 
        visible=False
    )

    fig_res.update_layout(
        margin={"r":0, "t":80, "l":0, "b":0},
        height=700,
        coloraxis_colorbar=dict(
            title="Taux (%)", 
            ticksuffix="%",
            lenmode='fraction', len=0.75
        )
    )

    # Affichage
    st.plotly_chart(fig_res, use_container_width=True)
    
    # Analyse automatique
    top_dept = df_resilience.sort_values("taux_vieux", ascending=False).iloc[0]
    top_dept_code = top_dept["Code du département de l'établissement"]
    top_dept_val = top_dept["taux_vieux"]

    st.success(f"📌 Le département **{top_dept_code}** affiche la plus forte résilience avec **{top_dept_val}%** d'entreprises de plus de 10 ans.")

else:
    st.warning("⚠️ Données de résilience non disponibles pour la sélection actuelle.")

st.divider()

# --- CARTE 3 : DURÉE DE VIE MOYENNE AVANT FERMETURE ---

# 1. Préparation des données sur la SÉLECTION (Entreprises fermées uniquement)
df_map_ferme = (
    df_selection[df_selection["fermeture"] == 1]
    .groupby("Code du département de l'établissement")["age_estime"]
    .mean()
    .reset_index()
)

if not df_map_ferme.empty:
    # On calcule les déciles pour le contraste visuel
    df_map_ferme["rang_survie"] = pd.qcut(df_map_ferme["age_estime"], 10, labels=False, duplicates='drop')

    # 2. Création de la carte
    fig_life = px.choropleth(
        df_map_ferme,
        geojson=geojson_france,
        locations="Code du département de l'établissement",
        featureidkey="properties.code",
        color="rang_survie",
        color_continuous_scale="Blues", 
        hover_data={"rang_survie": False, "age_estime": ":.2f"},
        scope="europe",
        title="⏳ Durée de vie moyenne avant fermeture (Par décile)",
        labels={'age_estime': 'Âge moyen (ans)'}
    )

    # 3. Ajustements pour alignement strict avec les cartes 1 et 2
    fig_life.update_geos(
        fitbounds="locations", 
        visible=False
    )

    fig_life.update_layout(
        margin={"r":0, "t":80, "l":0, "b":0}, 
        height=700,                           
        coloraxis_colorbar=dict(
            title="Longévité", 
            tickvals=[df_map_ferme["rang_survie"].min(), df_map_ferme["rang_survie"].max()], 
            ticktext=["Courte", "Longue"],
            lenmode='fraction', len=0.75  
        )
    )

    # 4. Affichage
    st.markdown("---")
    st.plotly_chart(fig_life, use_container_width=True)
    
    # Petite analyse automatique
    avg_life = df_map_ferme["age_estime"].mean()
    st.info(f"💡 En moyenne, les entreprises fermées de cette sélection ont vécu **{avg_life:.1f} ans**.")

else:
    st.warning("⚠️ Pas assez de données de fermeture pour générer cette carte.")

st.divider()

# --- CARTE 4 : CONCENTRATION DES GROS EMPLOYEURS ---

# 1. Préparation des données sur la SÉLECTION
seuil_fixe = 10 

df_employeurs = (
    df_selection[df_selection["Tranche_effectif_num"] >= seuil_fixe]
    .groupby("Code du département de l'établissement")
    .size()
    .reset_index(name="nb_gros_employeurs")
)

if not df_employeurs.empty:
    # 2. Création de la carte
    fig_densite = px.choropleth(
        df_employeurs,
        geojson=geojson_france,
        locations="Code du département de l'établissement",
        featureidkey="properties.code",
        color="nb_gros_employeurs",
        color_continuous_scale="YlGnBu",
        scope="europe",
        title=f"🏢 Concentration des principaux employeurs (Effectifs >= {seuil_fixe})",
        labels={'nb_gros_employeurs': 'Nombre d\'entreprises'}
    )

    # 3. Ajustements pour alignement strict (Pixel Perfect)
    fig_densite.update_geos(
        fitbounds="locations", 
        visible=False
    )

    fig_densite.update_layout(
        margin={"r":0, "t":80, "l":0, "b":0},
        height=700,                          
        coloraxis_colorbar=dict(
            title="Volume",
            lenmode='fraction', len=0.75   
        )
    )

    # 4. Affichage
    st.markdown("---")
    st.plotly_chart(fig_densite, use_container_width=True)
    
    # Petite analyse automatique
    total_gros = df_employeurs["nb_gros_employeurs"].sum()
    st.info(f"💡 On dénombre **{total_gros}** entreprises de plus de {seuil_fixe} salariés sur la zone sélectionnée.")

else:
    st.warning(f"⚠️ Aucune entreprise de plus de {seuil_fixe} salariés dans cette sélection.")

st.divider()

# --- CARTE 5 : SYNTHÈSE ÉCONOMIQUE (RÉSILIENCE & EMPLOYEURS) ---

# 1. Préparation des données combinées sur la SÉLECTION
df_final = (
    df_selection[df_selection["fermeture"] == 0]
    .groupby("Code du département de l'établissement")
    .agg(
        total=("age_estime", "count"),
        plus_de_10ans=("age_estime", lambda x: (x > 10).sum()),
        gros_employeurs=("Tranche_effectif_num", lambda x: (x >= 10).sum())
    )
    .reset_index()
)

# Calcul du taux de résilience
df_final["taux_resilience"] = (df_final["plus_de_10ans"] / df_final["total"] * 100).round(2)

if not df_final.empty:
    # 2. Création de la carte
    fig_synthese = px.choropleth(
        df_final,
        geojson=geojson_france,
        locations="Code du département de l'établissement",
        featureidkey="properties.code",
        color="taux_resilience",
        hover_data={
            "Code du département de l'établissement": True,
            "taux_resilience": True,
            "gros_employeurs": True,
            "total": True
        },
        color_continuous_scale="Viridis",
        scope="europe",
        title="💎 Synthèse Économique : Taux de Résilience & Poids des Employeurs",
        labels={
            'taux_resilience': 'Résilience (%)',
            'gros_employeurs': 'Gros Employeurs',
            'total': 'Total Entreprises'
        }
    )

    # 3. Ajustements Pixel Perfect
    fig_synthese.update_geos(
        fitbounds="locations", 
        visible=False
    )

    fig_synthese.update_layout(
        margin={"r":0, "t":80, "l":0, "b":0},
        height=700, 
        coloraxis_colorbar=dict(
            title="Résilience (%)",
            ticksuffix="%",
            lenmode='fraction', len=0.75
        )
    )

    # 4. Affichage
    st.markdown("---")
    st.plotly_chart(fig_synthese, use_container_width=True)
    
    st.success("✅ **Lecture de la synthèse** : Les zones jaunes sont les plus résilientes. Survolez les départements pour voir le nombre de gros employeurs.")

else:
    st.warning("⚠️ Données insuffisantes pour la synthèse sur cette sélection.")

st.divider()

# --- SECTION 6 : FOCUS GÉOLOCALISÉ ---
st.markdown("---")
st.subheader("🔍 Focus Détaillé par Département")

# 1. Sélection du département via menu déroulant

liste_depts = sorted(df_selection["Code du département de l'établissement"].unique())

col_select, col_empty = st.columns([1, 2])
with col_select:
    dep_cible = st.selectbox("Choisir un département pour le détail des points :", options=liste_depts)

if dep_cible:
    # 2. Calculs des stats comparatives
    # Taux local
    df_loc = df[df["Code du département de l'établissement"] == dep_cible]
    t_local = (df_loc["fermeture"].mean() * 100).round(2)
    s_local = df_loc[df_loc["fermeture"] == 1]["age_estime"].mean().round(1)
    
    # Rappel Moyennes Nationales (pour l'étiquette)
    moy_nat_taux = (df["fermeture"].mean() * 100).round(2)
    moy_nat_survie = df[df["fermeture"] == 1]["age_estime"].mean().round(1)

    # 3. Création de la carte Mapbox

    fig_mapbox = px.scatter_mapbox(
        df_loc,
        lat="latitude",
        lon="longitude",
        color="age_estime",
        size="Tranche_effectif_num",
        color_continuous_scale="Viridis",
        size_max=12,
        hover_name="Dénomination de l'unité légale",
        mapbox_style="carto-positron",
        title=f"Positionnement des Établissements - Dept {dep_cible}",
        height=700
    )

# --- 4. ANNOTATION STABLE (Légende intégrée - Corrigée) ---
    fig_mapbox.update_layout(
        margin={"r":0,"t":60,"l":0,"b":0},
        mapbox=dict(zoom=8), 
        annotations=[dict(
            x=0.02, y=0.98,
            xref="paper", yref="paper",

            text=(
                f"<b>📍 DÉPARTEMENT {dep_cible}</b><br>"
                f"📉 Risque : <b>{t_local}%</b> <span style='font-size:10px'>(Nat: {moy_nat_taux}%)</span><br>"
                f"⏳ Survie : <b>{s_local} ans</b> <span style='font-size:10px'>(Nat: {moy_nat_survie} ans)</span>"
            ),
            showarrow=False,
            bgcolor="rgba(240, 240, 240, 0.85)", 
            bordercolor="rgba(100, 100, 100, 0.3)",
            borderwidth=1,
            align="left",
            font=dict(family="Arial", size=13, color="black")
        )]
    )

    # 5. Affichage Streamlit
    st.plotly_chart(fig_mapbox, use_container_width=True, config={'scrollZoom': True})
    
    st.caption("💡 La taille des points représente l'effectif, la couleur représente l'âge de l'entreprise.")