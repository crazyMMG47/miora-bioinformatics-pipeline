import pandas as pd
import numpy as np
import argparse
import logging
import re
from pathlib import Path

# Setup logging configuration
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def clean_column_names(df: pd.DataFrame, df_name: str = "df") -> pd.DataFrame:
    """Standardizes column names to lowercase."""
    original_cols = list(df.columns)
    df.columns = [str(col).lower() for col in df.columns]

    logger.info(f"[{df_name}] Cleaned column names.")
    logger.info(f"[{df_name}] First 8 original columns: {original_cols[:8]}")
    logger.info(f"[{df_name}] First 8 cleaned columns: {list(df.columns[:8])}")

    return df


def debug_df(df: pd.DataFrame, name: str, n: int = 5):
    """Print basic debug info for a dataframe."""
    logger.info("=" * 80)
    logger.info(f"[DEBUG] {name}")
    logger.info(f"Shape: {df.shape}")
    logger.info(f"Columns count: {len(df.columns)}")
    logger.info(f"First {min(n, len(df.columns))} columns: {list(df.columns[:n])}")
    logger.info(f"Preview:\n{df.head(n)}")
    logger.info("=" * 80)


def organize_microbiome_data(run_number: str, base_dir: str):
    # 1. Path Configuration
    root_path = Path(base_dir).expanduser()
    raw_data_dir = root_path / "data" / f"run{run_number}" / "raw"
    output_dir = root_path / "data" / f"run{run_number}" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"Root path: {root_path}")
    logger.info(f"Raw data directory: {raw_data_dir}")
    logger.info(f"Output directory: {output_dir}")

    otu_path = raw_data_dir / "otu_table.csv"
    taxa_path = raw_data_dir / "taxa.csv"
    meta_path = raw_data_dir / "sample_data.csv"

    logger.info(f"OTU path: {otu_path}")
    logger.info(f"Taxa path: {taxa_path}")
    logger.info(f"Meta path: {meta_path}")

    # 2. Load Files
    try:
        otu = pd.read_csv(otu_path)
        taxa = pd.read_csv(taxa_path)
        meta = pd.read_csv(meta_path)
    except FileNotFoundError as e:
        logger.error(f"Critical error: Could not find input files. {e}")
        return

    debug_df(otu, "Raw OTU table")
    debug_df(taxa, "Raw taxonomy table")
    debug_df(meta, "Raw metadata table")

    # 3. Standardization
    otu = clean_column_names(otu, "otu")
    taxa = clean_column_names(taxa, "taxa")
    meta = clean_column_names(meta, "meta")

    otu_id_col = otu.columns[0]
    taxa_id_col = taxa.columns[0]
    meta_sample_col = meta.columns[0]

    logger.info(f"OTU ID column: {otu_id_col}")
    logger.info(f"Taxa ID column: {taxa_id_col}")
    logger.info(f"Metadata sample column: {meta_sample_col}")

    # Check sample columns before melting
    otu_sample_cols = list(otu.columns[1:])
    logger.info(f"Number of OTU sample columns: {len(otu_sample_cols)}")
    logger.info(f"First 10 OTU sample columns: {otu_sample_cols[:10]}")

    # Robust metadata renaming
    rename_map = {meta_sample_col: "sample_name"}

    for col in meta.columns:
        if "patient" in col and "initial" in col:
            rename_map[col] = "patient_initials"
        if "activation" in col and "code" in col:
            rename_map[col] = "activation_code"

    logger.info(f"Metadata rename map: {rename_map}")

    meta = meta.rename(columns=rename_map)

    required_meta_cols = ["sample_name", "patient_initials", "activation_code"]
    missing_meta_cols = [c for c in required_meta_cols if c not in meta.columns]

    if missing_meta_cols:
        logger.warning(f"Missing expected metadata columns after rename: {missing_meta_cols}")
    else:
        logger.info("Metadata columns successfully renamed.")

    debug_df(meta, "Metadata after rename")

    # 4. Long Format Transformation
    otu_long = otu.melt(
        id_vars=[otu_id_col],
        var_name="sample_name",
        value_name="count"
    )

    debug_df(otu_long, "OTU long table after melt")

    logger.info(f"Unique OTU IDs in long table: {otu_long[otu_id_col].nunique()}")
    logger.info(f"Unique sample names in long table: {otu_long['sample_name'].nunique()}")

    # Ensure count is numeric
    otu_long["count"] = pd.to_numeric(otu_long["count"], errors="coerce")
    logger.info(f"Count NA after numeric conversion: {otu_long['count'].isna().sum()}")
    logger.info(f"Count total sum before taxonomy join: {otu_long['count'].sum(skipna=True):,.0f}")

    # 5. Join Taxonomy
    otu_genus = otu_long.merge(
        taxa,
        left_on=otu_id_col,
        right_on=taxa_id_col,
        how="left",
        indicator=True
    )

    debug_df(otu_genus, "After taxonomy join")

    join_counts = otu_genus["_merge"].value_counts(dropna=False)
    logger.info(f"Taxonomy join status:\n{join_counts}")

    missing_taxa_rows = (otu_genus["_merge"] == "left_only").sum()
    logger.info(f"Rows without taxonomy match: {missing_taxa_rows}")

    otu_genus = otu_genus.drop(columns=["_merge"])

    genus_col = "genus" if "genus" in otu_genus.columns else otu_genus.columns[-1]
    logger.info(f"Using genus column: {genus_col}")

    raw_missing_genus = otu_genus[genus_col].isna().sum()
    logger.info(f"Missing genus before cleaning: {raw_missing_genus}")

    otu_genus["genus_clean"] = (
        otu_genus[genus_col]
        .fillna("g__unclassified")
        .astype(str)
        .str.lower()
    )

    empty_genus_count = (otu_genus["genus_clean"] == "").sum()
    logger.info(f"Empty genus strings before prefix fix: {empty_genus_count}")

    otu_genus["genus_clean"] = otu_genus["genus_clean"].apply(
        lambda x: x if x.startswith("g__") or x == "" else f"g__{x}"
    )

    logger.info(f"Unique genera after cleaning: {otu_genus['genus_clean'].nunique()}")
    logger.info(
        f"Top 15 genera by row count after cleaning:\n"
        f"{otu_genus['genus_clean'].value_counts().head(15)}"
    )

    # Debug Photobacterium before optional removal
    photobacterium_mask = otu_genus["genus_clean"].str.contains(
        "photobacterium",
        case=False,
        na=False
    )

    photobacterium_rows = photobacterium_mask.sum()
    photobacterium_reads_by_sample = (
        otu_genus.loc[photobacterium_mask]
        .groupby("sample_name")["count"]
        .sum()
        .sort_values(ascending=False)
    )

    logger.info(f"Photobacterium rows before filtering: {photobacterium_rows}")
    logger.info(
        f"Top samples by Photobacterium reads before filtering:\n"
        f"{photobacterium_reads_by_sample.head(20)}"
    )

    # IMPORTANT:
    # To match your R pipeline exactly, keep this commented out.
    # If you remove it here, Python will re-normalize after removal and differ from R.
    REMOVE_PHOTOBACTERIUM = True

    if REMOVE_PHOTOBACTERIUM:
        logger.warning("Removing Photobacterium BEFORE aggregation and normalization.")
        before_rows = len(otu_genus)
        before_reads = otu_genus["count"].sum(skipna=True)

        otu_genus = otu_genus[~photobacterium_mask].copy()

        after_rows = len(otu_genus)
        after_reads = otu_genus["count"].sum(skipna=True)

        logger.info(f"Rows before Photobacterium removal: {before_rows}")
        logger.info(f"Rows after Photobacterium removal: {after_rows}")
        logger.info(f"Rows removed: {before_rows - after_rows}")
        logger.info(f"Reads before Photobacterium removal: {before_reads:,.0f}")
        logger.info(f"Reads after Photobacterium removal: {after_reads:,.0f}")
        logger.info(f"Reads removed: {before_reads - after_reads:,.0f}")
    else:
        logger.info("Photobacterium removal is OFF to match the R pipeline.")

    # 6. Aggregate and Calculate Depth
    genus_counts = (
        otu_genus
        .groupby(["sample_name", "genus_clean"], dropna=False)["count"]
        .sum()
        .reset_index()
    )

    genus_counts = genus_counts.rename(columns={"genus_clean": "genus"})

    debug_df(genus_counts, "Genus counts after aggregation")

    logger.info(f"Unique samples after aggregation: {genus_counts['sample_name'].nunique()}")
    logger.info(f"Unique genera after aggregation: {genus_counts['genus'].nunique()}")
    logger.info(
        f"Top 20 genera by total reads:\n"
        f"{genus_counts.groupby('genus')['count'].sum().sort_values(ascending=False).head(20)}"
    )

    # Calculate sequencing depth
    sample_depths = genus_counts.groupby("sample_name")["count"].sum()

    logger.info("Sample depth summary after aggregation:")
    logger.info(f"Min depth: {sample_depths.min():,.0f}")
    logger.info(f"Max depth: {sample_depths.max():,.0f}")
    logger.info(f"Median depth: {sample_depths.median():,.0f}")
    logger.info(f"Mean depth: {sample_depths.mean():,.2f}")
    logger.info(f"Number of zero-depth samples: {(sample_depths == 0).sum()}")

    logger.info(f"First 20 sample depths:\n{sample_depths.head(20)}")

    # Calculate Relative Abundance (%)
    genus_counts["sample_depth"] = genus_counts["sample_name"].map(sample_depths)

    genus_counts["relative_abundance"] = (
        genus_counts["count"] /
        genus_counts["sample_depth"].replace(0, np.nan)
    ) * 100

    genus_counts["relative_abundance"] = genus_counts["relative_abundance"].fillna(0)

    # Normalization check
    norm_sums = genus_counts.groupby("sample_name")["relative_abundance"].sum()
    bad_norm = norm_sums[~np.isclose(norm_sums, 100.0, atol=0.001)]

    logger.info("Normalization check after relative abundance calculation:")
    logger.info(f"Min percentage sum: {norm_sums.min():.6f}")
    logger.info(f"Max percentage sum: {norm_sums.max():.6f}")
    logger.info(f"Number of bad normalization samples: {len(bad_norm)}")

    if len(bad_norm) > 0:
        logger.warning(f"Bad normalization samples:\n{bad_norm.head(20)}")
    else:
        logger.info("All samples sum to 100% after normalization.")

    # 7. Join metadata
    genus_table = genus_counts.merge(meta, on="sample_name", how="left")

    debug_df(genus_table, "Genus table after metadata join")

    missing_patient_initials = genus_table["patient_initials"].isna().sum() if "patient_initials" in genus_table.columns else "COLUMN_MISSING"
    missing_activation = genus_table["activation_code"].isna().sum() if "activation_code" in genus_table.columns else "COLUMN_MISSING"

    logger.info(f"Rows missing patient_initials after metadata join: {missing_patient_initials}")
    logger.info(f"Rows missing activation_code after metadata join: {missing_activation}")

    required_cols = ["sample_name", "patient_initials", "activation_code"]

    for col in required_cols:
        if col not in genus_table.columns:
            raise ValueError(f"Required column missing before pivot: {col}")

    # 8. Pivot and Export
    wide_genus_table = genus_table.pivot_table(
        index=required_cols,
        columns="genus",
        values="relative_abundance",
        fill_value=0,
        aggfunc="sum"
    ).reset_index()

    # Clean column index name from pivot
    wide_genus_table.columns.name = None

    debug_df(wide_genus_table, "Wide genus table after pivot")

    genus_output_cols = [c for c in wide_genus_table.columns if str(c).startswith("g__")]
    logger.info(f"Number of genus columns in wide table: {len(genus_output_cols)}")
    logger.info(f"First 30 genus columns: {genus_output_cols[:30]}")

    if "g__photobacterium" in genus_output_cols:
        logger.info("g__photobacterium is present in wide output.")
    else:
        logger.warning("g__photobacterium is NOT present in wide output.")

    # Filter for barcodes
    barcode_pattern = re.compile(r"^barcode\d+\.fastq\.gz$")

    barcode_samples = wide_genus_table[
        wide_genus_table["sample_name"].astype(str).str.contains(barcode_pattern, na=False)
    ]

    logger.info(f"Total rows in wide table: {len(wide_genus_table)}")
    logger.info(f"Barcode sample rows after filtering: {len(barcode_samples)}")
    logger.info(f"First 20 barcode sample names: {barcode_samples['sample_name'].head(20).tolist()}")

    # Debug each barcode sample total
    barcode_genus_sums = barcode_samples[genus_output_cols].sum(axis=1)
    logger.info("Barcode sample wide-table percentage sum check:")
    logger.info(f"Min: {barcode_genus_sums.min():.6f}")
    logger.info(f"Max: {barcode_genus_sums.max():.6f}")
    logger.info(f"Median: {barcode_genus_sums.median():.6f}")

    bad_barcode_sums = barcode_samples.loc[
        ~np.isclose(barcode_genus_sums, 100.0, atol=0.001),
        ["sample_name", "patient_initials", "activation_code"]
    ]

    if len(bad_barcode_sums) > 0:
        logger.warning(f"Barcode samples not summing to 100:\n{bad_barcode_sums.head(20)}")
    else:
        logger.info("All barcode samples in wide table sum to 100%.")

    files_saved = 0
    skipped_missing_metadata = 0

    for _, row in barcode_samples.iterrows():
        sample_name = row["sample_name"]
        patient_initials = row["patient_initials"]
        activation_code = row["activation_code"]

        if pd.isna(patient_initials) or str(patient_initials).lower() == "nan":
            logger.warning(f"Skipping {sample_name}: missing patient_initials")
            skipped_missing_metadata += 1
            continue

        if pd.isna(activation_code) or str(activation_code).lower() == "nan":
            logger.warning(f"Skipping {sample_name}: missing activation_code")
            skipped_missing_metadata += 1
            continue

        c_init = re.sub(r"[^a-zA-Z0-9]", "_", str(patient_initials))
        c_act = re.sub(r"[^a-zA-Z0-9]", "_", str(activation_code).strip().lstrip("#").strip())

        sample_output = pd.DataFrame(row).T.drop(columns=required_cols)

        # Final patient file debug
        output_sum = sample_output.sum(axis=1).iloc[0]
        nonzero_cols = (sample_output.iloc[0] > 0).sum()
        output_file = output_dir / f"{c_init}__{c_act}.csv"

        logger.info("-" * 80)
        logger.info(f"Saving patient file: {output_file.name}")
        logger.info(f"Original sample_name: {sample_name}")
        logger.info(f"Patient initials: {patient_initials}")
        logger.info(f"Activation code: {activation_code}")
        logger.info(f"Output genus columns: {sample_output.shape[1]}")
        logger.info(f"Nonzero genera in output: {nonzero_cols}")
        logger.info(f"Output abundance sum: {output_sum:.6f}")

        top10 = (
            sample_output.T
            .rename(columns={sample_output.index[0]: "relative_abundance"})
            .sort_values("relative_abundance", ascending=False)
            .head(10)
        )

        logger.info(f"Top 10 genera for {output_file.name}:\n{top10}")

        if "g__photobacterium" in sample_output.columns:
            logger.info(
                f"Photobacterium abundance for {output_file.name}: "
                f"{sample_output['g__photobacterium'].iloc[0]:.6f}"
            )

        sample_output.to_csv(output_file, index=False)
        files_saved += 1

    # --- TERMINAL STATISTICS REPORT ---
    print("\n" + "=" * 50)
    print(f"       PIPELINE REPORT: RUN {run_number}")
    print("=" * 50)

    print(f"Total samples in OTU table:        {len(otu_sample_cols)}")
    print(f"Total barcode samples processed:   {len(barcode_samples)}")
    print(f"Unique genera in final wide table: {len(genus_output_cols)}")
    print(f"Individual CSVs saved:             {files_saved}")
    print(f"Skipped missing metadata:          {skipped_missing_metadata}")

    print("Sequencing Depth after aggregation:")
    print(f"  - Min Depth:    {sample_depths.min():,.0f}")
    print(f"  - Max Depth:    {sample_depths.max():,.0f}")
    print(f"  - Median Depth: {sample_depths.median():,.0f}")

    perfect_norm = np.isclose(norm_sums, 100.0, atol=0.001).all()
    status = "PASS: all samples sum to 100%" if perfect_norm else "FAIL: check normalization"
    print(f"Normalization Check: {status}")

    print("=" * 50 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=str, required=True)
    parser.add_argument("--base_dir", type=str, default="/home/smooi/Desktop/helen-pipeline")
    args = parser.parse_args()

    organize_microbiome_data(run_number=args.run, base_dir=args.base_dir)