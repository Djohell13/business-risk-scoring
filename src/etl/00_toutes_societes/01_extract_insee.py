import requests
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import csv
import sys
import os

def run_extraction(output_path):
    # 1. LA LISTE EXACTE DES 18 COLONNES
    colonnes_cibles = [
        'siren', 'datecreationetablissement', 'codepostaletablissement',
        'codecommuneetablissement', 'etatadministratifetablissement',
        'datecreationunitelegale', 'trancheeffectifsunitelegale',
        'datedebutunitelegale', 'etatadministratifunitelegale',
        'denominationunitelegale', 'categoriejuridiqueunitelegale',
        'activiteprincipaleunitelegale', 'economiesocialesolidaireunitelegale',
        'codedepartementetablissement', 'coderegionetablissement',
        'datefermetureetablissement', 'datefermetureunitelegale', 'geolocetablissement'
    ]

    # 2. PARAMÈTRES DE L'EXTRACTION
    dataset_id = "economicref-france-sirene-v3"
    select_param = ",".join(colonnes_cibles)
    url = f"https://public.opendatasoft.com/api/explore/v2.1/catalog/datasets/{dataset_id}/exports/csv"

    params = {
        "select": select_param,
        "where": (
            "etablissementsiege='oui' AND "
            "naturejuridiqueunitelegale IN ("
            "'Société à responsabilité limitée (sans autre indication)', "
            "'SAS, société par actions simplifiée', "
            "'Société à responsabilité limitée (SARL)'"
            ")"
        ),
        "delimiter": ";",
        "lang": "fr"
    }

    chunk_size = 100000 
    print(f"🚀 Lancement de l'extraction vers : {output_path}")

    try:
        with requests.get(url, params=params, stream=True) as r:
            r.raise_for_status()
            
            lines_iterator = r.iter_lines(decode_unicode=True)
            header_line = next(lines_iterator)
            
            column_names = [c.strip().replace('\ufeff', '') for c in header_line.split(';')]
            reader = csv.reader(lines_iterator, delimiter=';', quoting=csv.QUOTE_MINIMAL)

            writer = None
            total_lignes = 0
            current_chunk = []

            for parts in reader:
                if not parts: continue
                
                if len(parts) != len(column_names):
                    parts = parts[:len(column_names)] if len(parts) > len(column_names) else parts + [''] * (len(column_names) - len(parts))
                
                current_chunk.append(parts)
                
                if len(current_chunk) >= chunk_size:
                    df_chunk = pd.DataFrame(current_chunk, columns=column_names)
                    table = pa.Table.from_pandas(df_chunk)
                    
                    if writer is None:
                        writer = pq.ParquetWriter(output_path, table.schema, compression='snappy')
                    
                    writer.write_table(table)
                    total_lignes += len(current_chunk)
                    print(f"📥 {total_lignes:,} lignes sauvegardées...")
                    current_chunk = []

            if current_chunk:
                df_chunk = pd.DataFrame(current_chunk, columns=column_names)
                table = pa.Table.from_pandas(df_chunk)
                if writer is None:
                    writer = pq.ParquetWriter(output_path, table.schema, compression='snappy')
                writer.write_table(table)
                total_lignes += len(current_chunk)

            if writer:
                writer.close()

        print(f"\n✅ Extraction réussie ! Total : {total_lignes:,} lignes.")

    except Exception as e:
        print(f"❌ Erreur lors de l'extraction : {e}")
        sys.exit(1) # Important pour qu'Airflow sache que ça a échoué

if __name__ == "__main__":
    # Si on lance le script manuellement sans argument, il enregistre ici par défaut
    default_path = "extraction_sirene_complete.parquet"
    
    # Si on passe un argument en ligne de commande (ce que fera Airflow), on l'utilise
    target_path = sys.argv[1] if len(sys.argv) > 1 else default_path
    
    run_extraction(target_path)