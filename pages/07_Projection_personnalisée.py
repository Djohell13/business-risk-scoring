import streamlit as st
import requests
import pandas as pd
import plotly.graph_objects as go

# --- 1. CONFIGURATION DE LA PAGE ---
if "set_page_config" not in st.session_state:
    st.set_page_config(layout="wide", page_title="Business Risk Simulator", page_icon="📈")
    st.session_state["set_page_config"] = True

# URL de l'API
API_URL = "https://djohell-api-business-risk.hf.space/predict"

def render_simulation_page():
    st.title("7. 🧪 Projection Personnalisée de Résilience")
    
    # --- 2. RÉCUPÉRATION DES DONNÉES ---
    if 'df' not in st.session_state or st.session_state['df'] is None:
        st.warning("⚠️ Les données ne sont pas chargées. Veuillez consulter l'onglet 'Expertise et vision' d'abord.")
        return

    df = st.session_state['df']

    # Identification intelligente des colonnes
    col_dept = next((c for c in df.columns if "dept" in c.lower() or "département" in c.lower()), None)
    col_ape_code = next((c for c in df.columns if "code_ape" in c.lower() or "ape" in c.lower()), None)
    col_ape_label = next((c for c in df.columns if "libelle" in c.lower() and "ape" in c.lower()), col_ape_code)

    if not col_dept or not col_ape_code:
        st.error("❌ Structure de données source incompatible (colonnes APE ou Dept manquantes).")
        return

    try:
        # Préparation des listes avec formatage strict pour l'API
        series_deps = df[col_dept].dropna().astype(str)
        liste_deps = sorted([
            d.split('.')[0].zfill(2) if d.replace('.0','').isdigit() else d.upper() 
            for d in series_deps.unique()
        ])
        
        df_ape = df[[col_ape_code, col_ape_label]].drop_duplicates().dropna()
        df_ape['display'] = df_ape[col_ape_label].astype(str) + " (" + df_ape[col_ape_code].astype(str) + ")"
        
        dict_ape = pd.Series(df_ape[col_ape_code].values, index=df_ape['display']).to_dict()
        liste_labels_ape = sorted(list(dict_ape.keys()))

    except Exception as e:
        st.error(f"💥 Erreur lors de la préparation : {e}")
        return

    st.markdown("Ajustez les paramètres ci-dessous pour simuler l'impact sur la survie de l'entreprise.")

    # --- 3. FORMULAIRE DE SIMULATION ---
    with st.container(border=True):
        with st.form("simulation_form"):
            col1, col2 = st.columns(2)

            with col1:
                st.subheader("🏢 Identité & Taille")
                age = st.slider("Âge de l'entreprise (années)", 0.0, 8.0, 0.0, 0.5)
                
                # Utilisation des tranches numériques attendues par Sirène/Modèle
                effectif = st.selectbox("Tranche d'effectif", 
                                       options=[0, 1, 2, 3, 11, 12], 
                                       format_func=lambda x: {0:"0 salarié", 1:"1-2 salariés", 2:"3-5 salariés", 
                                                              3:"6-9 salariés", 11:"10-19 salariés", 12:"20-49 salariés"}.get(x, f"Code {x}"),
                                       index=1)
                
                is_ess = st.selectbox("Structure ESS", options=[0, 1], 
                                    format_func=lambda x: "Oui (Économie Sociale)" if x == 1 else "Non")

            with col2:
                st.subheader("📍 Localisation & Secteur")
                dep_choisi = st.selectbox("Département", options=liste_deps, 
                                        index=liste_deps.index("13") if "13" in liste_deps else 0)
                
                ape_label = st.selectbox("Secteur d'activité (APE)", options=liste_labels_ape)
                # On s'assure que le code APE est bien sur 2 chiffres pour le mapping division
                ape_code = str(dict_ape[ape_label]).zfill(2)[:2]
                
                juridique = st.selectbox("Forme Juridique", options=["5499", "5710"], 
                                       format_func=lambda x: "SARL / EURL" if x == "5499" else "SAS / SASU")

            submit = st.form_submit_button("Lancer le diagnostic prédictif 🚀", use_container_width=True)

    # --- 4. TRAITEMENT ET AFFICHAGE ---
    if submit:
        payload = {
            "age_estime": float(age),
            "Tranche_effectif_num": int(effectif),
            "code_departement": str(dep_choisi),
            "code_ape": ape_code,
            "categorie_juridique": juridique,
            "is_ess": int(is_ess)
        }

        try:
            with st.spinner("Analyse par l'IA en cours..."):
                response = requests.post(API_URL, json=payload, timeout=15)
                
            if response.status_code == 200:
                res = response.json()
                diag = res.get("diagnostic", {})
                profil = diag.get("profil_global", "INCONNU").upper()
                
                # Choix des couleurs selon le profil renvoyé par l'API
                color_map = {
                    "SAIN": ("green", "✅"),
                    "OBSERVATION": ("blue", "🧐"),
                    "VIGILANCE": ("orange", "⚠️"),
                    "CRITIQUE": ("red", "🚨")
                }
                # On cherche si un des mots clés est dans la réponse
                color, icon = next(((c, i) for k, (c, i) in color_map.items() if k in profil), ("grey", "❓"))

                st.divider()
                st.markdown(f"### {icon} Diagnostic : :{color}[{profil}]")
                
                # Métriques de risques
                probs = res.get("probabilites_fermeture", {})
                m1, m2, m3 = st.columns(3)
                m1.metric("Risque à 1 an", probs.get("1_an", "N/A"), delta_color="inverse")
                m2.metric("Risque à 2 ans", probs.get("2_ans", "N/A"), delta_color="inverse")
                m3.metric("Risque à 3 ans", probs.get("3_ans", "N/A"), delta_color="inverse")

                # Graphique de survie
                st.subheader("📉 Courbe de Probabilité de Fermeture Cumulée")
                # On transforme "22.5%" en 22.5 (float)
                y_values = [float(probs.get(k, "0").replace('%','')) for k in ["1_an", "2_ans", "3_ans"]]
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=["1 an", "2 ans", "3 ans"], y=y_values, 
                                       mode='lines+markers', name='Risque',
                                       line=dict(color=color, width=4),
                                       marker=dict(size=12)))
                fig.update_layout(yaxis_title="Probabilité de fermeture (%)", yaxis_range=[0, 100], height=300)
                st.plotly_chart(fig, use_container_width=True)

                if "SAIN" in profil:
                    st.success("Analyse Positive : Ce profil présente des indicateurs de pérennité solides.")
                else:
                    st.warning("Analyse de Vigilance : Des facteurs de vulnérabilité sectoriels ou géographiques ont été identifiés.")

            else:
                st.error(f"L'API a répondu avec une erreur {response.status_code}")
                
        except Exception as e:
            st.error(f"Impossible de joindre l'API : {e}")

if __name__ == "__main__":
    render_simulation_page()