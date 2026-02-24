import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import s3fs
import os

st.set_page_config(page_title="Firmographie", layout="wide")

@st.cache_data
def load_data_fallback():

    aws_key = os.environ.get("AWS_ACCESS_KEY_ID")
    aws_secret = os.environ.get("AWS_SECRET_ACCESS_KEY")
    bucket_name = os.environ.get("AWS_BUCKET_NAME")
    file_path = os.environ.get("AWS_FILE_PATH")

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
            st.error("❌ Impossible de charger les données. Vérifiez vos secrets AWS sur Hugging Face.")
            st.stop()


# --- 2. FILTRES SIDEBAR ---
with st.sidebar:
    st.header("📍 Choix du périmètre géographique :")
    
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

# Rappel visuel en haut de la page principale
st.title("📊 2. Les Secteurs d'Activité")

# 4. TITRE ET KPIs

st.divider()


# --- Graphique : Top Secteurs ---
st.subheader("🏭 Les 10 secteurs les plus touchés")

st.markdown("""
Cette liste présente les codes APE (Activité Principale Exercée) enregistrant le plus grand nombre de fermetures sur la période. 
Elle permet d'identifier les secteurs qui pèsent le plus lourd dans la dynamique de fin d'activité du territoire sélectionné.
""")

# 1. Pipeline synthétisé
top_ape = (
    df_selection[df_selection["fermeture"] == 1]["code_ape"]
    .value_counts()
    .head(10)
    .reset_index()
    .rename(columns={"count": "nb_fermetures"})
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
        color_discrete_sequence=['firebrick'],
        labels={"nb_fermetures": "Nombre de fermetures", "label": "Secteur (APE)"}
    )

    # 3. Ajustements Layout
    val_max = top_ape["nb_fermetures"].max()
    
    fig_sectors.update_traces(
        textposition='outside',
        cliponaxis=False,
        hovertemplate="<b>%{y}</b><br>Fermetures : %{x}<extra></extra>"
    )

    fig_sectors.update_layout(
        height=500,
        xaxis=dict(range=[0, val_max * 1.2], title="Nombre de fermetures"),
        yaxis_title=None,
        margin=dict(l=50, r=50),
    )

    fig_sectors.update_yaxes(autorange="reversed")

    st.plotly_chart(fig_sectors, use_container_width=True)

    # --- ANALYSE DYNAMIQUE MÉTIER ---
    top_secteur_nom = top_ape.iloc[0]["libelle_section_ape"]
    st.info(f"""
    **🔍 Note de l'expert :** Le secteur **{top_secteur_nom}** apparaît en tête des fermetures. 
    En analyse de risque, il convient de mettre ce chiffre en perspective avec le nombre total d'entreprises créées dans ce même secteur : 
    certains domaines à fort turn-over affichent toujours des volumes élevés sans pour autant être en crise.
    """)

else:
    st.info("Aucune fermeture enregistrée pour cette sélection.")

st.divider()

st.subheader("⚖️ Comparatif du risque de fermeture par secteur")

st.markdown("""
Cette vue superpose les probabilités de fermeture selon l'âge pour les secteurs les plus représentés. 
Elle permet d'identifier les secteurs dont la courbe de risque s'élève plus rapidement ou reste élevée malgré la maturité.
""")

st.info("🖱️ **Analyse Comparative :** Sélectionnez un ou plusieurs secteurs pour comparer leurs courbes de risque.")

# 1. Préparation de la liste des secteurs disponibles
top_secteurs = df_selection['libelle_section_ape'].value_counts().head(10).index.tolist()

if top_secteurs:
    # --- MENU DÉROULANT À CHOIX MULTIPLES ---
    secteurs_choisis = st.multiselect(
        "🔍 Sélectionnez les secteurs à comparer :", 
        options=top_secteurs,
        default=[top_secteurs[0]]  # Par défaut, on affiche le premier de la liste
    )

    if secteurs_choisis:
        # Filtrage des données selon la sélection multiple
        df_filtered = df_selection[
            (df_selection['libelle_section_ape'].isin(secteurs_choisis)) & 
            (df_selection["age_estime"].between(0, 35))
        ].copy()

        # Calcul groupé par secteur et par âge
        df_stats = (
            df_filtered.groupby(["libelle_section_ape", "age_estime"])["fermeture"]
            .agg(fermetures="sum", obs="count")
            .assign(proba=lambda x: (x["fermetures"] / x["obs"]) * 100)
            .reset_index()
        )

        # --- 2. Création du graphique ---
        fig_comp_risk = px.line(
            df_stats,
            x="age_estime",
            y="proba",
            color="libelle_section_ape", # Une couleur par secteur choisi
            labels={
                "age_estime": "Âge de l'entreprise (années)",
                "proba": "Taux de fermeture (%)",
                "libelle_section_ape": "Secteur"
            },
            template="plotly_white",
            height=600
        )

        # --- 3. Personnalisation ---
        fig_comp_risk.update_traces(
            mode="lines",
            line=dict(width=3),
            hovertemplate="<b>%{fullData.name}</b><br>Âge: %{x} ans<br>Risque: %{y:.1f}%<extra></extra>"
        )

        fig_comp_risk.update_layout(
            hovermode="closest",
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=-0.4, 
                xanchor="center",
                x=0.5
            ),
            margin=dict(t=20, b=100)
        )

        st.plotly_chart(fig_comp_risk, use_container_width=True)
    else:
        st.warning("⚠️ Veuillez sélectionner au moins un secteur dans le menu pour afficher le graphique.")
    
    # --- ANALYSE DYNAMIQUE MÉTIER ---
    st.info("""
    **💡 Lecture de l'expert :**
    - La pérennité d'une entreprise protège du risque de fermeture.
    """)
    
else:
    st.info("Données insuffisantes pour générer le comparatif sectoriel.")


st.divider()

# ----- Graph 5 : Heatmap Temporelle
st.subheader("🌡️ Heatmap : Intensité des fermetures par mois (2024)")

st.markdown("""
Cette vue permet d'identifier les **pics d'activité de fermeture** au cours de l'année. Elle est idéale pour corréler les fins d'activité avec des événements saisonniers ou fiscaux.
""")

mois_labels = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]

# 1. Sélection des secteurs leaders
top_10_secteurs = (
    df_selection[df_selection["fermeture"] == 1]["libelle_section_ape"]
    .value_counts()
    .head(10)
    .index.tolist()
)

if top_10_secteurs:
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
        # 2. Pivot et réindexation pour garantir les 12 mois
        df_pivot_top = df_heatmap.pivot(
            index="libelle_section_ape", 
            columns="Mois_num", 
            values="Nb_Fermetures"
        ).fillna(0)

        # On s'assure que les 12 mois sont présents pour ne pas déformer la carte
        df_pivot_top = df_pivot_top.reindex(columns=range(1, 13), fill_value=0)

        # 3. Création du graphique avec échelle de couleur "Chaleur"
        fig_heat = px.imshow(
            df_pivot_top,
            labels=dict(x="Mois de l'année", y="Secteur d'activité", color="Fermetures"),
            x=mois_labels, 
            color_continuous_scale="YlOrRd",
            aspect="auto",
            text_auto=True
        )

        fig_heat.update_layout(
            height=600,
            xaxis_title=None,
            yaxis_title=None,
            margin=dict(l=200, b=50),
            coloraxis_showscale=False
        )

        st.plotly_chart(fig_heat, use_container_width=True)

        # --- ANALYSE DYNAMIQUE MÉTIER ---

        max_val = df_pivot_top.max().max()
        
        st.info(f"""
        **🔍 Analyse de la concentration des risques :**
        - Les zones **rouges** identifient une forte **concentration de fermetures** (pic à {int(max_val)} unités). 
        - Une **lecture horizontale** (par secteur) permet de détecter une fragilité structurelle persistante sur l'année.
        - Une **lecture verticale** (par mois) met en évidence une saisonnalité marquée, souvent corrélée aux échéances fiscales ou aux cycles de gestion annuels.
        """)

    else:
        st.info("ℹ️ Pas assez de données pour générer la Heatmap 2024 sur cette sélection.")
else:
    st.warning("⚠️ Aucune donnée disponible pour les secteurs sélectionnés.")

st.divider()

st.markdown(
    "<div style='text-align: center; color: gray; font-size: 0.8em;'>"
    "Source : Base SIRENE & Bilans Publics | Focus méthodologique : SAS & SARL | Analyse consolidée 2024."
    "</div>", 
    unsafe_allow_html=True
)