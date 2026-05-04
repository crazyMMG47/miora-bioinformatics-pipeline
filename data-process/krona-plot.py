import pandas as pd
import numpy as np
import argparse
import subprocess
import re
from pathlib import Path

def generate_krona_plots(run_number, base_dir):
    # 1. Path Setup
    root_path = Path(base_dir).expanduser()
    raw_data_dir = root_path / "data" / f"run{run_number}" / "raw"
    run_dir = root_path / "data" / f"run{run_number}"
    
    input_dir = run_dir / "krona_inputs"
    output_dir = run_dir / "krona_outputs"
    
    input_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 2. Load Data - Added low_memory=False to avoid DtypeWarnings
    try:
        otu = pd.read_csv(raw_data_dir / "otu_table.csv", low_memory=False)
        taxa = pd.read_csv(raw_data_dir / "taxa.csv", low_memory=False)
        meta = pd.read_csv(raw_data_dir / "sample_data.csv", low_memory=False)
    except FileNotFoundError as e:
        print(f"Error: Required CSV file missing: {e}")
        return

    # 3. Clean Names & Normalize
    otu.columns = otu.columns.str.lower()
    taxa.columns = taxa.columns.str.lower()
    meta.columns = meta.columns.str.lower()

    # Identify ID columns dynamically
    otu_id_col = otu.columns[0]
    taxa_id_col = taxa.columns[0]
    meta_sample_col = meta.columns[0]

    # Flexible Metadata Mapping (Fixes the KeyError)
    # This looks for common variations of column names
    col_map = {
        "sample_name": meta_sample_col,
        "initials": next((c for c in meta.columns if "initial" in c or c == "id"), None),
        "activation": next((c for c in meta.columns if "activation" in c or "code" in c), None)
    }

    if not col_map["initials"] or not col_map["activation"]:
        print(f"Error: Could not identify metadata columns in sample_data.csv.")
        print(f"Found columns: {list(meta.columns)}")
        return

    meta = meta.rename(columns={
        col_map["sample_name"]: "sample_name",
        col_map["initials"]: "patient_initials",
        col_map["activation"]: "activation_code"
    })

    # Define Taxonomy levels (Check which exist in the file)
    possible_levels = ["domain", "phylum", "class", "order", "family", "genus"]
    taxonomy_cols = [col for col in possible_levels if col in taxa.columns]

    # 4. Pivot and Join
    otu_long = otu.melt(id_vars=[otu_id_col], var_name="sample_name", value_name="count")
    otu_long = otu_long[pd.to_numeric(otu_long["count"], errors='coerce') > 0]

    otu_tax = otu_long.merge(taxa, left_on=otu_id_col, right_on=taxa_id_col, how="left")
    otu_tax = otu_tax.merge(meta, on="sample_name", how="left")

    # 5. Remove Photobacterium (Lab Protocol) - Pattern matched to analyze-run.py
    if "genus" in otu_tax.columns:
        otu_tax = otu_tax[~otu_tax["genus"].str.contains(r"photobacterium", 
                                                        case=False, na=False, regex=True)]

    # 6. Process per barcode sample
    # Matches barcode followed by numbers, consistent with typical pipeline naming
    barcode_samples = otu_tax[otu_tax["sample_name"].str.contains(r"barcode\d+", na=False, case=False)]
    unique_samples = barcode_samples["sample_name"].unique()

    if len(unique_samples) == 0:
        print("Warning: No samples matching 'barcode' pattern found.")
        return

    for sample in unique_samples:
        df_sample = barcode_samples[barcode_samples["sample_name"] == sample]
        
        # Safe extraction of metadata values
        raw_initials = df_sample["patient_initials"].iloc[0]
        raw_activation = df_sample["activation_code"].iloc[0]

        if pd.isna(raw_initials) or pd.isna(raw_activation):
            print(f"Skipping {sample}: Missing patient metadata in sample_data.csv")
            continue

        initials = str(raw_initials).strip()
        activation = str(raw_activation).strip().lstrip("#").strip()

        # Create Patient ID for filename
        clean_initials = re.sub(r'[^a-zA-Z0-9]', '_', initials)
        clean_activation = re.sub(r'[^a-zA-Z0-9]', '_', activation)
        patient_id = f"{clean_initials}__{clean_activation}"

        # Prepare Krona text format: [Count, Level1, Level2, ...]
        krona_df = df_sample[["count"] + taxonomy_cols].copy()
        krona_df[taxonomy_cols] = krona_df[taxonomy_cols].fillna("Unclassified").replace("", "Unclassified")

        # Save Text file (Tab-delimited, no header, no index)
        txt_output = input_dir / f"{patient_id}.txt"
        krona_df.to_csv(txt_output, sep="\t", header=False, index=False)

        # 7. Execute Krona Command (ktImportText)
        html_output = output_dir / f"{patient_id}_krona.html"
        try:
            # Added shell=False for security and explicitly using strings for paths
            subprocess.run([
                "ktImportText", 
                str(txt_output), 
                "-o", 
                str(html_output)
            ], check=True, capture_output=True, text=True)
            print(f"Successfully generated Krona plot: {html_output.name}")
        except FileNotFoundError:
            print("Error: 'ktImportText' command not found. Ensure KronaTools is in your PATH.")
            break 
        except subprocess.CalledProcessError as e:
            print(f"Krona Error for {patient_id}: {e.stderr}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate Interactive Krona Visualizations")
    parser.add_argument("--run", type=str, required=True, help="Run number")
    parser.add_argument("--base_dir", type=str, default="/home/smooi/Desktop/helen-pipeline")
    args = parser.parse_args()

    generate_krona_plots(args.run, args.base_dir)