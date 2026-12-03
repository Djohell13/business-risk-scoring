# 🏢 Observatoire des Défaillances — Pipeline de Données (Sociétés Fermées)

Ce projet documente le pipeline d'ingestion, de nettoyage, d'analyse exploratoire et de feature engineering appliqué aux données SIRENE pour l'étude des cessations d'activité (SAS et SARL).

---

## 📋 Résumé du Pipeline

| Étape | Rôle / Objectif | Fichier Input | Fichier Output |
| :--- | :--- | :--- | :--- |
| **01** | Filtrage initial & isolation des formes juridiques | `economicref-france-sirene-v3.csv` | `sas_sarl_filtered.parquet` |
| **02** | Nettoyage, hygiène des données & validation des dates | `sas_sarl_filtered.parquet` | `dataset_clean.parquet` |
| **03** | Analyse exploratoire (EDA), filtrage (> 49 salariés) & cartographie | `dataset_clean.parquet` | `dataset_map.parquet` |
| **04** | Feature engineering, enrichissement (codes APE) & création de la target (`1`) | *Intermédiaire* | `dataset_closed_final.parquet` |
| **05** | Échantillonnage (10 000 sociétés) pour enrichissement financier par API | `dataset_closed_final.parquet` | `siren_list.json` |

---

## ⚙️ Détail des Étapes

### 1. Filtrage & Extraction (Données SIRENE)
* **Source :** `economicref-france-sirene-v3.csv`
* **Traitement :** Isolation exclusive des **SAS** et des **SARL**.
* **Sortie :** `sas_sarl_filtered.parquet`

### 2. Nettoyage & Préparation
* **Source :** `sas_sarl_filtered.parquet`
* **Traitement :** Imputation des valeurs nulles, suppression des colonnes redondantes et validation croisée des dates de fermeture.
* **Sortie :** `dataset_clean.parquet`

### 3. Analyse Exploratoire & Cartographie (EDA)
* **Source :** `dataset_clean.parquet`
* **Traitement :** Analyse de la répartition par tranches d'effectifs, extraction des structures de plus de 49 salariés, visualisation géographique et démographique (âge) des fermetures.
* **Sortie :** `dataset_map.parquet`

### 4. Feature Engineering & Structuration de la Target
* **Traitement :** Élagage, calcul de l'âge des structures, normalisation de l'activité, enrichissement via les codes APE officiels et création de la variable cible binaire `fermeture` (`1` en cas de cessation, `0` sinon).
* **Sortie :** `dataset_closed_final.parquet`

### 5. Préparation & Échantillonnage API
* **Source :** `dataset_closed_final.parquet`
* **Traitement :** Sélection d'un échantillon représentatif de **10 000 sociétés**.
* **Sortie :** `siren_list.json` (payload pour la récupération des bilans financiers).