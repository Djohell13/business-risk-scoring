import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import s3fs
import os
import requests

# 1. Configuration de la page
st.set_page_config(page_title="Analyse territoriale", layout="wide")

@st.cache_data
def load_data_fallback():
    aws_key = os.environ.get("AWS_ACCESS_KEY_ID") or st.secrets.get("AWS_ACCESS_KEY_ID")
    aws_secret = os.environ.get("AWS_SECRET_ACCESS_KEY") or st.secrets.get("AWS_SECRET_ACCESS_KEY")
    bucket_name = os.environ.get("AWS_BUCKET_NAME") or st.secrets.get("AWS_BUCKET_NAME")
    file_path = os.environ.get("AWS_FILE_PATH") or st.secrets.get("AWS_FILE_PATH")

    try:
        fs = s3fs.S3FileSystem(key=aws_key, secret=aws_secret, anon=False)
        s3_path = f"s3://{bucket_name}/{file_path}"
        with fs.open(s3_path, mode='rb') as f:
            return pd.read_parquet(f)
    except Exception as e:
        st.error(f"Erreur de connexion S3 : {e}")
        return None

# --- RÉCUPÉRATION DU DF ---
if 'df' in st.session_state and st.session_state['df'] is not None:
    df = st.session_state['df']
else:
    with st.spinner("🔄 Récupération des données..."):
        df = load_data_fallback()
        if df is not None:
            st.session_state['df'] = df
        else:
            st.stop()

# --- CHARGEMENT DU GEOJSON ---
@st.cache_data
def get_geojson():
    repo_url = "https://raw.githubusercontent.com/gregoiredavid/france-geojson/master/departements-version-simplifiee.geojson"
    try:
        return requests.get(repo_url).json()
    except: return None

geojson_france = get_geojson()

# --- HARMONISATION TEMPORELLE ET NETTOYAGE ---
df["Date_fermeture_finale"] = pd.to_datetime(df["Date_fermeture_finale"], errors='coerce')
df["Code du département de l'établissement"] = df["Code du département de l'établissement"].astype(str).str.zfill(2)

annee_min = df["Date_fermeture_finale"].dt.year.min()
annee_max = df["Date_fermeture_finale"].dt.year.max()
nb_annees = max(1, (annee_max - annee_min + 1)) if not pd.isna(annee_min) else 1


# CARTE 1 : INDICE DE FERMETURE (ANNUALISÉ)

st.title("📊 4. Analyse Territoriale")

st.info(f"ℹ️ Les taux sont exprimés en moyenne annuelle sur la période {int(annee_min) if not pd.isna(annee_min) else ''}-{int(annee_max) if not pd.isna(annee_max) else ''}.")

# Calculs
df_dept_stats = df.groupby("Code du département de l'établissement").agg(taux_brut=("fermeture", "mean")).reset_index()
df_dept_stats["taux_pct"] = ((df_dept_stats["taux_brut"] * 100) / nb_annees).round(2)
moy_nat_annuelle = ((df["fermeture"].mean() * 100) / nb_annees)

st.subheader(f"📍 Indice de Fermeture annuelle par département : (Moyenne Nationale : {moy_nat_annuelle:.2f}%)")

if geojson_france:
    fig_map = px.choropleth(
        df_dept_stats, 
        geojson=geojson_france, 
        locations="Code du département de l'établissement",
        featureidkey="properties.code", 
        color="taux_pct", 
        color_continuous_scale="RdBu_r", 
        color_continuous_midpoint=moy_nat_annuelle, 
        scope="europe", 
        height=700,
        hover_data={
            "Code du département de l'établissement": False,
            "taux_pct": ":.2f"
        },
        labels={
            "taux_pct": "Taux (%)",
            "Code du département de l'établissement": "Département"
        }
    )

    fig_map.update_traces(
        hovertemplate="<b>Département %{location}</b><br>Taux : %{z:.2f}%<extra></extra>"
    )
    
    fig_map.update_geos(fitbounds="locations", visible=False)
    fig_map.update_layout(margin={"r":0, "t":50, "l":0, "b":0})
    st.plotly_chart(fig_map, use_container_width=True)

    st.info(" 🔍**Focus sur les disparités territoriales** : Voici les départements s'écartant le plus de la moyenne nationale.")

    with st.container(border=True):
        df_metro = df_dept_stats[df_dept_stats["Code du département de l'établissement"].str[:2] < '97'].copy()
        
        c1, c2 = st.columns(2)
        
        with c1:
            st.markdown("#### 🟢 Les 3 départements les plus stables")
            top_res = df_metro.sort_values("taux_pct").head(3)
            for i, (_, row) in enumerate(top_res.iterrows()):
                delta_moy = row['taux_pct'] - moy_nat_annuelle
                dept = row["Code du département de l'établissement"]
                st.markdown(f"**{i+1}er : Dept {dept}** | **{row['taux_pct']}%** | :green[{delta_moy:.2f} pts vs moy.]")

        with c2:
            st.markdown("#### 🔴 Les 3 départements les moins stables")
            top_rot = df_metro.sort_values("taux_pct", ascending=False).head(3)
            for i, (_, row) in enumerate(top_rot.iterrows()):
                delta_moy = row['taux_pct'] - moy_nat_annuelle
                dept = row["Code du département de l'établissement"]
                st.markdown(f"**{i+1}er : Dept {dept}** | **{row['taux_pct']}%** | :red[+{delta_moy:.2f} pts vs moy.]")

st.divider()


# CARTE 2 : RÉSILIENCE (STOCK DE +10 ANS)

df_resilience = df[df["fermeture"] == 0].groupby("Code du département de l'établissement").agg(
    total=("age_estime", "count"), 
    plus_de_10ans=("age_estime", lambda x: (x > 10).sum())
).reset_index()

df_resilience["taux_vieux"] = (df_resilience["plus_de_10ans"] / df_resilience["total"] * 100).round(2)
moy_nat_vieux = df_resilience["taux_vieux"].mean()

st.subheader(f"🛡️ Part des entreprises de plus de 10 ans : (Moyenne nationale : **{moy_nat_vieux:.2f}%**)")

if not df_resilience.empty:
    fig_res = px.choropleth(
        df_resilience,
        geojson=geojson_france,
        locations="Code du département de l'établissement",
        featureidkey="properties.code",
        color="taux_vieux",
        color_continuous_scale="Cividis_r", 
        scope="europe",
        height=700,
        hover_data={
            "Code du département de l'établissement": False,
            "taux_vieux": ":.2f"
        },
        labels={
            "taux_vieux": "Taux (%)",
            "Code du département de l'établissement": "Département"
        }
    )

    fig_res.update_traces(
        hovertemplate="<b>Département %{location}</b><br>Taux : %{z:.2f}%<extra></extra>"
    )
    
    fig_res.update_geos(fitbounds="locations", visible=False)
    fig_res.update_layout(margin={"r":0, "t":50, "l":0, "b":0})
    
    st.plotly_chart(fig_res, use_container_width=True)
    
    st.info(f"🔍 **Analyse de la maturité des tissus territoriaux** : ")

    with st.container(border=True):
        df_res_metro = df_resilience[df_resilience["Code du département de l'établissement"].str[:2] < '97'].copy()
        
        c1, c2 = st.columns(2)
        
        with c1:
            st.markdown("#### 🏆 Top 3 : Tissus les plus matures")
            st.caption("Forte concentration d'entreprises historiques.")
            top_mature = df_res_metro.sort_values("taux_vieux", ascending=False).head(3)
            for i, (_, row) in enumerate(top_mature.iterrows()):
                delta_vieux = row['taux_vieux'] - moy_nat_vieux
                dept = row["Code du département de l'établissement"]
                st.markdown(f"**{i+1}er : Dept {dept}** | **{row['taux_vieux']}%** | :green[+{delta_vieux:.2f} pts vs moy.]")

        with c2:
            st.markdown("#### ⚠️ Top 3 : Tissus les plus jeunes")
            st.caption("Zones à fort renouvellement ou fragilité structurelle.")
            top_jeune = df_res_metro.sort_values("taux_vieux", ascending=True).head(3)
            for i, (_, row) in enumerate(top_jeune.iterrows()):
                delta_vieux = row['taux_vieux'] - moy_nat_vieux
                dept = row["Code du département de l'établissement"]
                st.markdown(f"**{i+1}er : Dept {dept}** | **{row['taux_vieux']}%** | :red[{delta_vieux:.2f} pts vs moy.]")

st.divider()


# CARTE 3 : DURÉE DE VIE MOYENNE (FERMÉES)

st.subheader("⏳ Durée de vie moyenne avant fermeture")

st.info("""
> **💡 Comprendre la carte** : J'ai divisé la France en 10 groupes égaux (déciles). 
> Plus le bleu est **foncé**, plus les entreprises du département ferment **tardivement** (longévité élevée). 
> Un bleu **clair** indique des fermetures plus **précoces**.
""")

df_life = df[df["fermeture"] == 1].groupby("Code du département de l'établissement")["age_estime"].mean().reset_index()

if not df_life.empty:

    df_life["decile"] = pd.qcut(df_life["age_estime"], 10, labels=False, duplicates='drop')
    
    fig_life = px.choropleth(
        df_life, 
        geojson=geojson_france, 
        locations="Code du département de l'établissement",
        featureidkey="properties.code", 
        color="decile", 
        color_continuous_scale="Blues", 
        height=700,
        hover_data={
            "Code du département de l'établissement": False,
            "age_estime": ":.1f",
            "decile": False
        },
        labels={"age_estime": "Âge moyen", "Code du département de l'établissement": "Département"}
    )

    fig_life.update_traces(
        hovertemplate="<b>Département %{location}</b><br>Âge moyen : %{customdata[1]:.1f} ans<extra></extra>"
    )
    
    fig_life.update_geos(
        fitbounds="locations", 
        visible=False,
        projection_type="mercator"
    )
    
    fig_life.update_layout(
        margin={"r":0,"t":50,"l":0,"b":0},
        coloraxis_colorbar=dict(
            title="Longévité",
            tickvals=[0, 9],
            ticktext=["Plus courte", "Plus longue"],
            thicknessmode="pixels", thickness=15,
            lenmode='fraction', len=0.6,
            yanchor="middle", y=0.5
        )
    )
    st.plotly_chart(fig_life, use_container_width=True)

    st.markdown("### ")
    
    # Calcul de la moyenne nationale de longévité pour le delta
    moy_nat_life = df_life["age_estime"].mean()
    st.info(f"🔍 **Focus sur la longévité des entreprises :** En moyenne, une entreprise qui ferme a vécu **{moy_nat_life:.1f} ans** au niveau national.")

    with st.container(border=True):

        df_life_metro = df_life[df_life["Code du département de l'établissement"].str[:2] < '97'].copy()
        
        c1, c2 = st.columns(2)
        
        with c1:
            st.markdown("#### 🏆 Top 3 : Longévité la plus forte")
            st.caption("Départements où les entreprises résistent le plus longtemps.")
            top_long = df_life_metro.sort_values("age_estime", ascending=False).head(3)
            for i, (_, row) in enumerate(top_long.iterrows()):
                delta_life = row['age_estime'] - moy_nat_life
                dept = row["Code du département de l'établissement"]
                st.markdown(f"**{i+1}er : Dept {dept}** | **{row['age_estime']:.1f} ans** | :green[+{delta_life:.1f} ans vs moy.]")

        with c2:
            st.markdown("#### ⚠️ Top 3 : Fermetures les plus précoces")
            st.caption("Zones où les entreprises s'arrêtent plus rapidement.")
            top_short = df_life_metro.sort_values("age_estime", ascending=True).head(3)
            for i, (_, row) in enumerate(top_short.iterrows()):
                delta_life = row['age_estime'] - moy_nat_life
                dept = row["Code du département de l'établissement"]
                st.markdown(f"**{i+1}er : Dept {dept}** | **{row['age_estime']:.1f} ans** | :red[{delta_life:.1f} ans vs moy.]")

st.divider()

# CARTE 4 : SYNTHÈSE (FOCUS DÉTAILLÉ)

# 1. Préparation de la liste globale
liste_depts = sorted(df["Code du département de l'établissement"].unique())

st.markdown("### 🎯 **A vous de jouer ! Identifiez les dynamiques territoriales au sein de vos départements**")

# 3. Bannière d'incitation (Expander)
with st.expander("🚀 Comment utiliser cet outil ?", expanded=False):
    st.write("""
        1. **Choisissez votre département** dans la liste ci-dessous.
        2. **Filtrez par secteur** (Code APE) à droite pour isoler une activité spécifique.
        3. **Survolez les points** : La taille représente l'effectif, la couleur représente l'ancienneté.
    """)

# 4. Double Filtre (Nettoyé et ordonné)
col_sel1, col_sel2 = st.columns(2)

with col_sel1:

    dep_cible = st.selectbox("📍 Choisir un département :", options=liste_depts)

with col_sel2:

    df_dept_labels = (
        df[df["Code du département de l'établissement"] == dep_cible][['code_ape', 'libelle_section_ape']]
        .drop_duplicates()
        .dropna()
        .assign(label_full = lambda x: x["code_ape"].astype(str) + " – " + x["libelle_section_ape"])
        .sort_values("label_full")
    )
    liste_labels_ape = df_dept_labels["label_full"].tolist()
    secteur_label_choisi = st.selectbox("🏭 Filtrer par Secteur :", options=["Tous Secteurs"] + liste_labels_ape)

# 5. Logique d'affichage de la carte
if dep_cible:
    df_loc = df[df["Code du département de l'établissement"] == dep_cible].copy()
    
    if secteur_label_choisi != "Tous Secteurs":
        code_ape_filtre = secteur_label_choisi.split(" – ")[0]
        df_loc = df_loc[df_loc["code_ape"] == code_ape_filtre]

    # Sécurisation des données
    df_loc["Tranche_effectif_num"] = df_loc["Tranche_effectif_num"].fillna(1)

    if not df_loc.empty:

        df_loc["code_ape_clean"] = df_loc["code_ape"].astype(str).replace(r'\.0$', '', regex=True)
        
        # Calculs pour l'encadré
        t_loc = ((df_loc["fermeture"].mean() * 100) / nb_annees).round(2)
        s_loc = round(df_loc[df_loc["fermeture"] == 1]["age_estime"].mean(), 1) if not df_loc[df_loc["fermeture"] == 1].empty else 0
        nb_etab = len(df_loc)

        st.info(f"📍 **Département {dep_cible}** | Secteur : *{secteur_label_choisi}* | Analyse de **{nb_etab}** établissements.")

        # --- CARTE MAPBOX ---
        fig_mapbox = px.scatter_mapbox(
            df_loc, 
            lat="latitude", lon="longitude", 
            color="age_estime", 
            size="Tranche_effectif_num",
            color_continuous_scale="Viridis", 
            size_max=12, 
            hover_name="Dénomination",
            hover_data={
                "age_estime": True,     
                "code_ape_clean": True,
                "Tranche_effectif_num": True
            },
            labels={"age_estime": "Âge (ans)"},
            mapbox_style="carto-positron", 
            height=700
        )

        fig_mapbox.update_traces(
            hovertemplate="<b>%{hovertext}</b><br><br>" +
                          "Effectif : %{customdata[2]}<br>" +
                          "Âge : %{customdata[0]:.0f} ans<br>" +
                          "Code APE : %{customdata[1]}<extra></extra>"
        )

        fig_mapbox.update_layout(
            margin={"r":0,"t":0,"l":0,"b":0},
            annotations=[dict(
                x=0.02, y=0.98, 
                xref="paper", yref="paper",
                text=(
                    f"<b style='color:#000000; font-size:16px;'>📍 DEPT {dep_cible}</b><br>"
                    f"<i style='color:#1f2937; font-size:12px;'>{secteur_label_choisi[:45]}...</i><br><br>"
                    f"<span style='color:#000000; font-size:14px;'>"
                    f"Rotation : <b>{t_loc}%/an</b><br>"
                    f"Âge moyen : <b>{s_loc} ans</b><br>"
                    f"Établissements : <b>{nb_etab}</b>"
                    f"</span>"
                ),
                showarrow=False, 
                bgcolor="rgba(255, 255, 255, 0.95)", 
                bordercolor="#000000", 
                borderwidth=2, 
                borderpad=10, 
                align="left"
            )]
        )

        st.plotly_chart(fig_mapbox, use_container_width=True, config={'scrollZoom': True})
    else:
        st.warning("Aucune donnée disponible pour cette combinaison.")