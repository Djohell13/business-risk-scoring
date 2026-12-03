import pandas as pd
import numpy as np
import sys
import os

def clean_insee(input_path, output_path, ref_ape_path):
    print(f"🚀 Démarrage du nettoyage miroir (Optimisé Production)...")
    
    try:
        # --- CONTROL INITIAL : LECTURE DES COLONNES AVEC PYARROW ---
        import pyarrow.parquet as pq
        schema = pq.read_schema(input_path)
        df_init_cols = schema.names
        liste_propre = [c.replace('\ufeff', '') for c in df_init_cols]
        
        # 1. Liste de suppression consolidée
        colonnes_a_supprimer = [
            'libellecedexetablissement', 'libellecedex2etablissement', 'codecedexetablissement', 
            'codecedex2etablissement', 'distributionspecialeetablissement', 'distributionspeciale2etablissement',
            'l1_adressage_unitelegale', 'complementadresseetablissement', 'complementadresse2etablissement',
            'numerovoieetablissement', 'numerovoie2etablissement', 'typevoieetablissement', 
            'typevoie2etablissement', 'libellevoieetablissement', 'libellevoie2etablissement',
            'indicerepetitionetablissement', 'indicerepetition2etablissement',
            'codecommune2etablissement', 'libellecommune2etablissement', 'codepostal2etablissement',
            'adresseetablissement', 'libellecommuneetablissement', 'departementetablissement', 'regionetablissement',
            'codepaysetrangeretablissement', 'libellepaysetrangeretablissement', 
            'codepaysetranger2etablissement', 'libellepaysetranger2etablissement',
            'libellecommuneetrangeretablissement', 'libellecommuneetranger2etablissement',
            'sexeunitelegale', 'prenom1unitelegale', 'prenom2unitelegale', 'prenom3unitelegale', 
            'prenom4unitelegale', 'prenomusuelunitelegale', 'pseudonymeunitelegale', 
            'nomunitelegale', 'nomusageunitelegale', 
            'nic', 'nicsiegeunitelegale', 'siretsiegeunitelegale', 'siret', 'etablissementsiege', 
            'statutdiffusionetablissement', 'statutdiffusionunitelegale', 'unitepurgeeunitelegale', 
            'identifiantassociationunitelegale', 'nombreperiodesetablissement', 'nombreperiodesunitelegale', 
            'sectionetablissement', 'soussectionetablissement', 'divisionetablissement', 
            'groupeetablissement', 'classeetablissement', 'sectionunitelegale', 
            'soussectionunitelegale', 'divisionunitelegale', 'groupeunitelegale', 'classeunitelegale',
            'nomenclatureactiviteprincipaleunitelegale', 'nomenclatureactiviteprincipaleetablissement',
            'activiteprincipaleregistremetiersetablissement',
            'codeepciunitelegale', 'codeepcietablissement', 'libelleepciunitelegale', 'libelleepcietablissement',
            'epcietablissement', 'epciunitelegale',
            'anneeeffectifsetablissement', 'anneeeffectifsunitelegale', 'activiteprincipaleetablissement',
            'trancheeffectifsetablissement', 'trancheeffectifsetablissementtriable',
            'trancheeffectifsunitelegaletriable', 'categorieentreprise', 'anneecategorieentreprise',
            'societemissionunitelegale', 'caractereemployeurunitelegale', 'sigleunitelegale',
            'codearrondissementetablissement', 'denominationusuelleetablissement',
            'denominationusuelle1unitelegale', 'denominationusuelle2unitelegale', 'denominationusuelle3unitelegale',
            'enseigne1etablissement', 'enseigne2etablissement', 'enseigne3etablissement',
            'datederniertraitementetablissement', 'datederniertraitementunitelegale',
            'datedebutetablissement', 'datedbutunitelegale', 'naturejuridiqueunitelegale', 
            'naturejuridiqueetablissement', 'caractereemployeuretablissement'
        ]
        
        # 2. Filtrage des colonnes à charger
        colonnes_a_garder = [c for c in liste_propre if c not in colonnes_a_supprimer]
        col_siren_brute = next(c for c in df_init_cols if 'siren' in c)
        colonnes_lecture = [col_siren_brute if c == 'siren' else c for c in colonnes_a_garder]
        
        # 3. Chargement sélectif (Optimisation RAM)
        print(f"⏳ Chargement de {len(colonnes_a_garder)} colonnes indispensables...")
        df_clean = pd.read_parquet(input_path, columns=colonnes_lecture)
        df_clean.columns = colonnes_a_garder
        df_clean = df_clean.reset_index(drop=True)
        
        # --- 1. FIABILISATION ET FANTÔMES (Bloc 4 Notebook) ---
        for col in ["datefermetureetablissement", "datefermetureunitelegale", "datedebutunitelegale"]:
            df_clean[col] = pd.to_datetime(df_clean[col], errors="coerce")
            
        df_clean["Date_fermeture_finale"] = df_clean[["datefermetureetablissement", "datefermetureunitelegale"]].max(axis=1)
        
        df_clean['est_fermee'] = (
            (df_clean["Date_fermeture_finale"].notna()) | 
            (df_clean['etatadministratifetablissement'] == 'Fermé') |
            (df_clean['etatadministratifunitelegale'] != 'Active')
        ).astype(int)
        
        # Suppression des Fantômes CHBN (Entreprises actives pré-2011 sans salariés)
        mask_chbn = (
            (df_clean['est_fermee'] == 0) & 
            (df_clean['datedebutunitelegale'] < pd.to_datetime('2011-01-01')) & 
            (df_clean['trancheeffectifsunitelegale'] == 'Etablissement non employeur')
        )
        print(f"🧹 Suppression de {mask_chbn.sum():,} lignes fantômes CHBN.")
        df_clean = df_clean[~mask_chbn].copy()
        df_clean.drop(columns=['etatadministratifetablissement'], inplace=True, errors='ignore')
        
        # --- 2. ÂGE ESTIMÉ ET SÉCURITÉ FANTÔMES DE FERMETURE ---
        cols_dates_naissance = ["datecreationunitelegale", "datedebutunitelegale", "datecreationetablissement"]
        
        # 🔄 Définition de la date de référence dynamique pour le calcul de l'âge en production
        date_ref = pd.Timestamp.now()
        borne_min = pd.Timestamp("1900-01-01")
        
        for col in cols_dates_naissance:
            df_clean[col] = pd.to_datetime(df_clean[col], errors="coerce")
            df_clean.loc[df_clean[col] < borne_min, col] = pd.NaT
            
        # Filtre de sécurité : Suppression des entreprises fermées administratives sans date de fin
        mask_fantomes_fermeture = (df_clean['est_fermee'] == 1) & (df_clean['Date_fermeture_finale'].isna())
        print(f"🧹 Suppression de {mask_fantomes_fermeture.sum():,} entreprises fantômes de fermeture.")
        df_clean = df_clean.drop(df_clean[mask_fantomes_fermeture].index)
        
        # Calcul des âges intermédiaires et final
        date_fin_effective = df_clean["Date_fermeture_finale"].fillna(date_ref)
        df_clean["age_ul_y"] = (date_fin_effective - df_clean["datecreationunitelegale"]).dt.days / 365.25
        df_clean["age_debut_y"] = (date_fin_effective - df_clean["datedebutunitelegale"]).dt.days / 365.25
        df_clean["age_etab_y"] = (date_fin_effective - df_clean["datecreationetablissement"]).dt.days / 365.25
        
        df_clean["age_estime"] = df_clean[["age_ul_y", "age_debut_y", "age_etab_y"]].max(axis=1)
        df_clean["age_estime"] = df_clean["age_estime"].fillna(0).clip(lower=0).round(1)
        df_clean["age_incertain"] = df_clean[cols_dates_naissance].isna().all(axis=1).astype('int8')
        
        # Nettoyage immédiat des colonnes temporaires d'âge
        df_clean.drop(columns=["age_ul_y", "age_debut_y", "age_etab_y"], inplace=True)
        
        # --- 3. PURGE DES COLONNES SOURCES DE DATES ---
        colonnes_a_retirer = [
            'datecreationetablissement', 'datecreationunitelegale', 'datedebutunitelegale',
            'etatadministratifunitelegale', 'datefermetureetablissement', 'datefermetureunitelegale'
        ]
        df_clean = df_clean.drop(columns=[c for c in colonnes_a_retirer if c in df_clean.columns])
        
        # --- 4. ENCODAGE DES EFFECTIFS ---
        mapping_effectifs = {
            'Etablissement non employeur': 0, '0 salarié': 0,
            '1 ou 2 salariés': 1, '3 à 5 salariés': 2, '6 à 9 salariés': 3,
            '10 à 19 salariés': 4, '20 à 49 salariés': 5,
            '50 à 99 salariés': 6, '100 à 199 salariés': 7, '200 à 249 salariés': 8,
            '250 à 499 salariés': 9, '500 à 999 salariés': 10,
            '1 000 à 1 999 salariés': 11, '2 000 à 4 999 salariés': 11,
            '5 000 à 9 999 salariés': 11, '10 000 salariés et plus': 11
        }
        df_clean['effectifs'] = df_clean['trancheeffectifsunitelegale'].map(mapping_effectifs).fillna(0).astype(int)
        df_clean.drop(columns=['trancheeffectifsunitelegale'], inplace=True)
        
        # --- 5. ENCODAGE ROBUSTE APE ET MERGE RÉFÉRENTIEL ---
        if os.path.exists(ref_ape_path):
            ref_ape = pd.read_csv(ref_ape_path, dtype={'code_ape': str})
            
            def format_ape_full(code):
                if pd.isna(code): return code
                val = str(code).replace('.', '')
                if len(val) == 4 and val[-1].isalpha():
                    val = f"{val[:3]}0{val[3]}"
                if len(val) >= 3:
                    return f"{val[:2]}.{val[2:]}"
                return val
                
            df_clean['activiteprincipaleunitelegale'] = df_clean['activiteprincipaleunitelegale'].apply(format_ape_full)
            df_clean['code_ape'] = df_clean['activiteprincipaleunitelegale'].str[:2]
            
            # Suppression préventive des colonnes cibles du merge
            df_clean = df_clean.drop(columns=[c for c in ['libelle_section_ape', 'libelle_ape'] if c in df_clean.columns], errors='ignore')
            df_clean = df_clean.merge(ref_ape[['code_ape', 'libelle_ape']], on='code_ape', how='left')
            df_clean = df_clean.rename(columns={'libelle_ape': 'libelle_section_ape'})
            
        # --- 6. CONVERSION ESS BINAIRE ---
        df_clean['economiesocialesolidaireunitelegale'] = df_clean['economiesocialesolidaireunitelegale'].apply(
            lambda x: 1 if str(x).strip().upper() == 'O' else 0
        ).astype(int)
        
        # --- 7. TRAITEMENT GEOLOC (LATITUDE / LONGITUDE) ---
        split_geoloc = df_clean['geolocetablissement'].str.split(',', expand=True).replace(['', ' ', None], np.nan)
        df_clean[['latitude', 'longitude']] = split_geoloc.astype(float)
        df_clean = df_clean.drop(columns=['geolocetablissement'], errors='ignore')
        
        # --- 8. FILTRAGE OUTLIERS D'ÂGE (Visuel Notebook) ---
        df_clean = df_clean[df_clean["age_estime"] <= 50]
        
        # --- 9. NETTOYAGE DES LIGNES COMPORTANT DES VALEURS NULLES (DROPNA CIBLÉ) ---
        colonnes_test = [c for c in df_clean.columns if c != 'Date_fermeture_finale']
        df_clean = df_clean.dropna(subset=colonnes_test)
        
        # Nettoyage des résidus de chaînes vides
        for col in df_clean.select_dtypes(include=['object']).columns:
            if col != 'Date_fermeture_finale':
                df_clean = df_clean[df_clean[col].astype(str).str.strip() != '']
                
        # --- 10. REDUCTION DE LA CARDINALITÉ APE ("AUTRE") ---
        df_clean["code_ape"] = df_clean["code_ape"].astype(str)
        ape_counts = df_clean["code_ape"].value_counts()
        low_freq_ape = ape_counts[ape_counts < 100].index
        df_clean.loc[df_clean["code_ape"].isin(low_freq_ape), "code_ape"] = "AUTRE"
        
        # --- 11. OPTIMISATION DU TYPAGE (AVANT RENOMMAGE) ---
        df_clean['siren'] = df_clean['siren'].astype(str)
        df_clean['denominationunitelegale'] = df_clean['denominationunitelegale'].astype(str)
        
        cols_cat = [
            'codepostaletablissement', 'codecommuneetablissement', 'categoriejuridiqueunitelegale',
            'activiteprincipaleunitelegale', 'codedepartementetablissement', 'coderegionetablissement',
            'code_ape', 'libelle_section_ape'
        ]
        for col in cols_cat:
            if col in df_clean.columns:
                df_clean[col] = df_clean[col].astype('category')
                
        for col in ['age_estime', 'latitude', 'longitude']:
            df_clean[col] = df_clean[col].astype('float32')
            
        df_clean['economiesocialesolidaireunitelegale'] = df_clean['economiesocialesolidaireunitelegale'].astype('int8')
        df_clean['est_fermee'] = df_clean['est_fermee'].astype('int8')
        df_clean['age_incertain'] = df_clean['age_incertain'].astype('int8')
        df_clean['effectifs'] = df_clean['effectifs'].astype('int32')
        
        # --- 12. RENOMMAGE DES COLONNES SÉMANTIQUES ---
        mapping_colonnes = {
            'siren': 'SIREN',
            'denominationunitelegale': 'Dénomination',
            'codepostaletablissement': "Code postal de l'établissement",
            'codecommuneetablissement': "Code commune de l'établissement",
            'categoriejuridiqueunitelegale': "Catégorie juridique de l'unité légale",
            'activiteprincipaleunitelegale': "Activité principale de l'unité légale",
            'economiesocialesolidaireunitelegale': "Economie sociale et solidaire unité légale",
            'codedepartementetablissement': "Code du département de l'établissement",
            'coderegionetablissement': "Code de la région de l'établissement",
            'effectifs': 'Tranche_effectif_num',
            'est_fermee': 'fermeture'
        }
        df_clean = df_clean.rename(columns=mapping_colonnes)
        
        # --- 13. FILTRE ET ÉLAGAGE TEMPOREL DÉFINITIF (EDA PRODUCTION DYNAMIQUE) ---
        # Détermination de la borne de stabilisation dynamique (Fin du mois précédent le Run)
        current_run_date = pd.Timestamp.now()
        date_stabilisation_calculée = (current_run_date - pd.offsets.MonthEnd(2)).strftime('%Y-%m-%d')
        
        # 🔓 Le filtre s'adapte maintenant dynamiquement au temps réel (Mars, Avril, Mai...) sans blocage artificiel.
        print(f"📆 Date de stabilisation retenue pour ce run : {date_stabilisation_calculée}")
            
        df_clean = df_clean[
            (df_clean["fermeture"] == 0) | 
            ((df_clean["Date_fermeture_finale"] >= "1975-01-01") & (df_clean["Date_fermeture_finale"] <= date_stabilisation_calculée))
        ]
        
        # --- AFFICHAGE DU RAPPORT QUALITÉ EXIGÉ ---
        mask_ferme_post = df_clean["fermeture"] == 1
        print("\n=========================================")
        print("📐 DIMENSIONS ET STRUCTURE DU DATASET")
        print("=========================================")
        print(f"Nombre de lignes   : {len(df_clean):,}".replace(",", " "))
        print(f"Nombre de colonnes : {len(df_clean.columns)}")
        print("-----------------------------------------")
        print(f"➡️ Entreprises Actives : {len(df_clean[df_clean['fermeture'] == 0]):,}".replace(",", " "))
        print(f"➡️ Entreprises Fermées : {len(df_clean[mask_ferme_post]):,}".replace(",", " "))
        print("=========================================")
        
        # Sauvegarde finale au format Parquet
        df_clean.to_parquet(output_path, index=False)
        print("✅ Fichier de production généré avec succès.")
        
    except Exception as e:
        print(f"❌ Erreur critique lors du nettoyage : {e}")
        sys.exit(1)

if __name__ == "__main__":
    if len(sys.argv) < 4:
        # Note : Ajuste le nom du script ci-dessous (02 ou 03) selon celui qui est appelé dans ton DAG Airflow
        print("Usage: python 02_clean_insee.py <input> <output> <ref_ape>")
        sys.exit(1)
    clean_insee(sys.argv[1], sys.argv[2], sys.argv[3])