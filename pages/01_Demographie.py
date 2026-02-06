import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import s3fs
import os

st.set_page_config(page_title="Démographie", layout="wide")

# --- FONCTION DE RÉCUPÉRATION (Version Robuste Docker/Local) ---
@st.cache_data
def load_data_fallback():
    # 1. On cherche d'abord dans les variables d'environnement (Hugging Face)
    aws_key = os.environ.get("AWS_ACCESS_KEY_ID")
    aws_secret = os.environ.get("AWS_SECRET_ACCESS_KEY")
    bucket_name = os.environ.get("AWS_BUCKET_NAME")
    file_path = os.environ.get("AWS_FILE_PATH")

    # 2. Si non trouvé, on cherche dans st.secrets (Local)
    if not aws_key:
        try:
            aws_key = st.secrets["AWS_ACCESS_KEY_ID"]
            aws_secret = st.secrets["AWS_SECRET_ACCESS_KEY"]
            bucket_name = st.secrets["AWS_BUCKET_NAME"]
            file_path = st.secrets["AWS_FILE_PATH"]
        except Exception:
            return None # On laisse la logique suivante gérer l'erreur

    # 3. Connexion S3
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
            st.error("❌ Impossible de charger les données. Vérifiez vos secrets AWS sur Hugging Face.")
            st.stop()

# --- 2. FILTRES SIDEBAR ---
st.sidebar.header("Filtres")
# On récupère tous les départements uniques et on les trie
dept_options = sorted(df["Code du département de l'établissement"].unique())

dept_sel = st.sidebar.multiselect(
    "📍 Sélectionner les départements :", 
    options=dept_options,
    default=dept_options,
    help="Sélectionnez un ou plusieurs départements pour filtrer l'ensemble des analyses."
)

# 3. CRÉATION DE LA SÉLECTION FINALE
# On ne filtre plus que sur le département
df_selection = df[df["Code du département de l'établissement"].isin(dept_sel)]

# 4. TITRE ET KPIs (Maintenant on peut les afficher !)
st.title("📊 Analyse des Fermetures d'Entreprises")

st.divider()

total_fermetures = df_selection[df_selection["fermeture"] == 1].shape[0]
taux_moyen = (df_selection["fermeture"].mean() * 100)
age_moyen = df_selection[df_selection["fermeture"] == 1]["age_estime"].mean()

col1, col2, col3 = st.columns(3)
with col1:
    st.metric("Total Fermetures", f"{total_fermetures:,}".replace(",", " "))
with col2:
    st.metric("Taux de Défaillance", f"{taux_moyen:.2f} %")
with col3:
    st.metric("Âge moyen au dépôt", f"{age_moyen:.1f} ans")

st.divider()

# --- Graphique 1 : Comparatif selon l'âge ---
st.subheader("🕰️ Analyse de la survie selon l'âge")

# 1. Préparation des données (on utilise df_selection pour rester cohérent avec tes filtres)
df_plot = df_selection.assign(Statut = df_selection["fermeture"].map({0: "Ouvertes", 1: "Fermées"}))

# 2. Création du graphique
fig_age = px.histogram(
    df_plot, 
    x="age_estime", 
    color="Statut",
    barmode="group",
    color_discrete_map={"Ouvertes": "#2ecc71", "Fermées": "#e74c3c"}, # Couleurs un peu plus douces
    category_orders={"Statut": ["Ouvertes", "Fermées"]},
    template='plotly_white'
)

# 3. Ajustements esthétiques
fig_age.update_layout(
    xaxis_title="Âge estimé (ans)",
    yaxis_title="Nombre de sociétés",
    # On laisse Plotly gérer les ticks pour éviter la surcharge si l'étendue est grande
    xaxis=dict(dtick=1), 
    legend_title_text='État actuel',
    height=500
)

# Affichage dans Streamlit
st.plotly_chart(fig_age, use_container_width=True)

st.divider() # Petite ligne de séparation visuelle

# --- Graphique 2 : Courbe de probabilité de fermeture ---
st.subheader("📈 Courbe de risque : Probabilité de fermeture par âge")

# 1. Calcul des probas sur les données filtrées (df_selection)
df_age_events = (
    df_selection # On garde la cohérence avec les filtres régions
    .loc[df_selection["age_estime"].ge(0)]
    .assign(age_estime=lambda x: x["age_estime"].astype(int))
    .groupby("age_estime")["fermeture"]
    .agg(fermetures="sum", observations="count")
    .assign(proba_fermeture=lambda x: (x["fermetures"] / x["observations"]) * 100)
    .reset_index()
)

# On filtre jusqu'à 35 ans pour éviter le "bruit" des très vieilles entreprises
df_age_events = df_age_events[df_age_events["age_estime"] <= 35]

# 2. Création du graphique avec Graph Objects
fig_proba = go.Figure()

fig_proba.add_trace(go.Scatter(
    x=df_age_events["age_estime"],
    y=df_age_events["proba_fermeture"],
    mode="lines+markers",
    name="Taux de fermeture",
    line=dict(width=3, color='#e67e22'), # Une couleur orange pour le risque
    marker=dict(size=6),
    hovertemplate="Âge: %{x} ans<br>Proba: %{y:.2f}%<extra></extra>"
))

# 3. Ajustements
fig_proba.update_layout(
    xaxis_title="Années d'existence",
    yaxis_title="Probabilité de fermeture (%)",
    template="plotly_white",
    hovermode="x unified",
    height=500
)

# Affichage
st.plotly_chart(fig_proba, use_container_width=True)

st.divider()

# ------ Graph 3 

st.subheader("📅 Comparaison mensuelle de 2023 à 2025")

# 1. Pipeline de données (basé sur ta sélection de régions)
# On s'assure d'utiliser df_selection pour l'interactivité
df_comp = df_selection[(df_selection["fermeture"] == 1) & (df_selection["Date_fermeture_finale"].notna())].copy()

if not df_comp.empty:
    df_pivot = (
        df_comp.assign(
            Année=df_comp["Date_fermeture_finale"].dt.year, 
            Mois=df_comp["Date_fermeture_finale"].dt.month
        )
        .query("Année >= 2023")
        .pivot_table(index="Mois", columns="Année", values="fermeture", aggfunc="count", fill_value=0)
    )

    # 2. Calcul des pourcentages (variation annuelle)
    df_pct = df_pivot.pct_change(axis=1).fillna(0) * 100

    # 3. Graphique
    mois_labels = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]
    fig_comp = go.Figure()

    for year in df_pivot.columns:
        # On ne met les labels de % que pour l'année comparée (pas la première)
        labels = [f"{v:+.1f}%" if year != df_pivot.columns[0] else "" for v in df_pct[year]]
        
        fig_comp.add_trace(go.Bar(
            x=mois_labels[:len(df_pivot)], # S'adapte si l'année n'est pas complète
            y=df_pivot[year],
            name=str(year),
            text=labels,
            textposition='outside',
            textfont=dict(size=10)
        ))

    # 4. Ajustements Layout
    fig_comp.update_layout(
        barmode='group',
        template='plotly_white',
        xaxis_title="Mois",
        yaxis_title="Nombre de fermetures",
        height=500,
        margin=dict(t=50),
        # On donne un peu d'air au-dessus des barres pour les labels texte
        yaxis=dict(range=[0, df_pivot.values.max() * 1.2]) 
    )

    st.plotly_chart(fig_comp, use_container_width=True)
else:
    st.info("Données insuffisantes pour la comparaison annuelle sur ces régions.")

st.divider()
# ------ Graph 4 

st.subheader("🏭 Top 10 des secteurs les plus touchés")

# 1. Pipeline synthétisé : Filtrage -> Comptage -> Merge -> Label
top_ape = (
    df_selection[df_selection["fermeture"] == 1]["code_ape"]
    .value_counts()
    .head(10)
    .reset_index()
    .rename(columns={"count": "nb_fermetures"}) # Selon ta version de pandas, c'est 'count' ou 'index'
    .merge(df_selection[['code_ape', 'libelle_section_ape']].drop_duplicates(), on='code_ape', how='left')
    .assign(label = lambda x: x["code_ape"].astype(str) + " – " + x["libelle_section_ape"])
)

if not top_ape.empty:
    # 2. Création du graphique
    fig_sectors = px.bar(
        top_ape,
        x="nb_fermetures",
        y="label",
        orientation='h',
        text="nb_fermetures",
        template='plotly_white',
        color_discrete_sequence=['firebrick']
    )

    # 3. Ajustements Layout
    val_max = top_ape["nb_fermetures"].max()
    
    fig_sectors.update_traces(
        textposition='outside',
        cliponaxis=False
    )

    fig_sectors.update_layout(
        height=500,
        xaxis=dict(range=[0, val_max * 1.2]), # Commencer à 0 est plus honnête visuellement
        xaxis_title="Nombre de fermetures",
        yaxis_title=None,
        margin=dict(l=250, r=50), # Ajusté pour les libellés longs
    )

    fig_sectors.update_yaxes(autorange="reversed") # Grosse barre en haut

    st.plotly_chart(fig_sectors, use_container_width=True)
else:
    st.info("Aucune fermeture enregistrée pour cette sélection.")

st.divider()

st.subheader("⚖️ Comparatif du risque de fermeture par secteur sur les 10 secteurs les plus touchés")

# 1. Sélectionner les secteurs les plus représentés dans la sélection actuelle
# On utilise df_selection pour que le Top 5 s'adapte à la région choisie
top_secteurs = df_selection['libelle_section_ape'].value_counts().head(10).index.tolist()

if top_secteurs:
    fig_comp_risk = go.Figure()

    for secteur in top_secteurs:
        # Filtrer et calculer la proba par âge pour ce secteur précis
        df_secteur = (
            df_selection[df_selection["libelle_section_ape"] == secteur]
            .loc[df_selection["age_estime"].between(0, 35)]
            .groupby("age_estime")["fermeture"]
            .agg(fermetures="sum", obs="count")
            .assign(proba=lambda x: (x["fermetures"] / x["obs"]) * 100)
            .reset_index()
        )
        
        # Ajouter la ligne au graphique
        fig_comp_risk.add_trace(go.Scatter(
            x=df_secteur["age_estime"],
            y=df_secteur["proba"],
            mode="lines",
            name=secteur,
            line=dict(width=2.5), # Un peu plus épais pour la lisibilité
            hovertemplate="<b>" + secteur + "</b><br>Âge: %{x} ans<br>Risque: %{y:.1f}%<extra></extra>"
        ))

    fig_comp_risk.update_layout(
        xaxis_title="Âge de l'entreprise (années)",
        yaxis_title="Probabilité de fermeture (%)",
        template="plotly_white",
        hovermode="x unified",
        legend=dict(
            orientation="h", 
            yanchor="bottom",
            y=-0.4, # On descend la légende pour ne pas chevaucher l'axe X
            xanchor="center",
            x=0.5
        ),
        height=600,
        margin=dict(b=100) # De la marge en bas pour la légende
    )

    st.plotly_chart(fig_comp_risk, use_container_width=True)
else:
    st.info("Données insuffisantes pour générer le comparatif sectoriel.")

st.divider()


# ----- Graph 5

st.subheader("🌡️ Heatmap : Intensité des fermetures par mois (2024)")

# On réutilise les noms des mois définis plus tôt
mois_labels = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]

# 1. Identifier les 10 secteurs les plus touchés (basé sur la sélection de région)
top_10_secteurs = (
    df_selection[df_selection["fermeture"] == 1]["libelle_section_ape"]
    .value_counts()
    .head(10)
    .index.tolist()
)

if top_10_secteurs:
    # 2. Filtrer et préparer les données pour la Heatmap
    df_heatmap = (
        df_selection[
            (df_selection["fermeture"] == 1) & 
            (df_selection["libelle_section_ape"].isin(top_10_secteurs)) &
            (df_selection["Date_fermeture_finale"].dt.year == 2024)
        ]
        .assign(Mois_num = lambda x: x["Date_fermeture_finale"].dt.month)
        .groupby(["libelle_section_ape", "Mois_num"])
        .size()
        .reset_index(name="Nb_Fermetures")
    )

    if not df_heatmap.empty:
        # 3. Pivot pour la Heatmap
        df_pivot_top = df_heatmap.pivot(
            index="libelle_section_ape", 
            columns="Mois_num", 
            values="Nb_Fermetures"
        ).fillna(0)

        # On s'assure que toutes les colonnes (mois 1 à 12) existent pour l'affichage
        for m in range(1, 13):
            if m not in df_pivot_top.columns:
                df_pivot_top[m] = 0
        df_pivot_top = df_pivot_top.reindex(columns=range(1, 13))

        # 4. Création du graphique
        fig_heat = px.imshow(
            df_pivot_top,
            labels=dict(x="Mois", y="Secteur", color="Fermetures"),
            x=mois_labels, 
            color_continuous_scale="YlOrRd",
            aspect="auto",
            text_auto=True
        )

        fig_heat.update_layout(
            height=600,
            xaxis_title=None,
            yaxis_title=None,
            margin=dict(l=200) # De la place pour les noms de secteurs à gauche
        )

        st.plotly_chart(fig_heat, use_container_width=True)
    else:
        st.info("Pas assez de données pour générer la Heatmap 2024 sur cette sélection.")
else:
    st.warning("Aucune donnée disponible.")