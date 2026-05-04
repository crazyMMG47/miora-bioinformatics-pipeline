import pandas as pd
import numpy as np
import argparse
import re
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
from scipy import stats
from statsmodels.stats.multitest import multipletests

class LabMicrobiomeAnalyzer:
    def __init__(self, run_number, base_dir):
        self.base_path = Path(base_dir).expanduser()
        self.run_path = self.base_path / "data" / f"run{run_number}"
        self.input_dir = self.run_path / "raw"
        self.sort_dir = self.run_path / "sort"
        self.plot_dir = self.run_path / "plots"
        
        self.sort_dir.mkdir(parents=True, exist_ok=True)
        self.plot_dir.mkdir(parents=True, exist_ok=True)

    def _load_taxa_list(self, filename):
        path = self.base_path / "reference" / filename
        if not path.exists():
            print(f"Warning: {filename} not found in {path.parent}")
            return []
        with open(path, "r") as f:
            return [f"g__{line.strip().lower()}" for line in f if line.strip()]

    def load_resources(self):
        ref_path = self.base_path / "reference" / "combined_microbiome_reference.csv"
        # Using low_memory=False to suppress mixed type warnings on large reference files
        self.reference = pd.read_csv(ref_path, low_memory=False)
        self.reference.columns = self.reference.columns.str.lower()
        
        # Strip metadata/non-numeric columns from reference for math operations
        if "sample_name" in self.reference.columns:
            self.reference = self.reference.drop(columns=["sample_name"])
        self.reference = self.reference.select_dtypes(include=[np.number])
        
        self.f_list = self._load_taxa_list("GI_F_taxa.txt")
        self.b_list = self._load_taxa_list("GI_B_taxa.txt")
        self.p_list = self._load_taxa_list("GI_P_taxa.txt")

    def scale_percentile_manual(self, val, bins, reverse=False):
        """Converts a raw value into 1-10 percentile style score based on cutoff bins. """
        if pd.isna(val): return np.nan
        for i in range(1, 11):
            if val <= bins[i]:
                return (11 - i) if reverse else i
        return 1 if reverse else 10

    def calculate_benchmarks(self):
        """
        Match the R pipeline benchmark logic:

        R diversity:
            species_richness <- apply(reference, 1, function(x) sum(x > 0, na.rm = TRUE))

        R F/B:
            f_abund <- sum(row[names(row) %in% f_list], na.rm = TRUE)
            b_abund <- sum(row[names(row) %in% b_list], na.rm = TRUE)
            ratio <- f_abund / b_abund

        R Proteobacteria:
            available_genera <- intersect(proteobacteria_list, colnames(reference))
            reference_proteo <- rowSums(reference[, available_genera], na.rm = TRUE)
        """

        # Keep only numeric genus abundance columns, matching R's genus-level reference table
        ref = self.reference.copy()
        ref.columns = ref.columns.str.lower()

        genus_cols = [c for c in ref.columns if c.startswith("g__")]
        ref = ref[genus_cols].apply(pd.to_numeric, errors="coerce")

        # ========= 1. Diversity =========
        # R equivalent:
        # species_richness <- apply(reference, 1, function(x) sum(x > 0, na.rm = TRUE))
        richness = (ref > 0).sum(axis=1)

        self.div_bins = np.quantile(
            richness.dropna(),
            np.linspace(0, 1, 11),
            method="linear"
        )

        # ========= 2. Firmicutes / Bacteroidetes ratio =========
        # R equivalent:
        # f_abund <- sum(row[names(row) %in% f_list], na.rm = TRUE)
        # b_abund <- sum(row[names(row) %in% b_list], na.rm = TRUE)
        f_cols = [c for c in self.f_list if c in ref.columns]
        b_cols = [c for c in self.b_list if c in ref.columns]

        f_sum = ref[f_cols].sum(axis=1, skipna=True)
        b_sum = ref[b_cols].sum(axis=1, skipna=True)

        ratios = f_sum / b_sum

        # R returns NA when b_abund == 0
        ratios = ratios.mask(b_sum == 0, np.nan)
        ratios = ratios.replace([np.inf, -np.inf], np.nan).dropna()

        self.fb_bins = np.quantile(
            ratios,
            np.linspace(0, 1, 11),
            method="linear"
        )

        # ========= 3. Proteobacteria =========
        # R equivalent:
        # available_genera <- intersect(proteobacteria_list, colnames(reference))
        # reference_proteo <- rowSums(reference[, available_genera], na.rm = TRUE)
        p_cols = [c for c in self.p_list if c in ref.columns]

        proteo_sum = ref[p_cols].sum(axis=1, skipna=True)

        self.p_bins = np.quantile(
            proteo_sum.dropna(),
            np.linspace(0, 1, 11),
            method="linear"
        )

        # Optional debug output so you can compare with R
        print("Benchmark bins calculated:")
        print("Diversity bins:", self.div_bins)
        print("F/B ratio bins:", self.fb_bins)
        print("Proteobacteria bins:", self.p_bins)
        print(f"Matched F genera: {len(f_cols)}")
        print(f"Matched B genera: {len(b_cols)}")
        print(f"Matched Proteobacteria genera: {len(p_cols)}")

    def generate_taxonomy_counts(self):
        print(">>> ENTERED generate_taxonomy_counts()")

        # Prefer run-specific raw folder because your data is inside data/runX/raw/
        candidate_dirs = [
            self.input_dir,                  # data/runX/raw
            self.run_path,                   # data/runX
            self.base_path / "raw-data",     # old fallback
        ]

        raw_data_dir = None

        for d in candidate_dirs:
            print(f"Checking taxonomy raw-data folder: {d}")

            if (
                (d / "otu_table.csv").exists()
                and (d / "taxa.csv").exists()
                and (d / "sample_data.csv").exists()
            ):
                raw_data_dir = d
                break

        if raw_data_dir is None:
            print("Warning: Could not generate taxonomy counts because raw input files are missing.")
            print("Checked these folders:")
            for d in candidate_dirs:
                print(f"  {d}")
            return pd.DataFrame()

        otu_path = raw_data_dir / "otu_table.csv"
        taxa_path = raw_data_dir / "taxa.csv"
        meta_path = raw_data_dir / "sample_data.csv"

        print(f"Using taxonomy count raw-data folder: {raw_data_dir}")
        print(f"OTU file: {otu_path}")
        print(f"Taxa file: {taxa_path}")
        print(f"Meta file: {meta_path}")

        otu = pd.read_csv(otu_path, index_col=0)
        taxa = pd.read_csv(taxa_path, index_col=0)
        meta = pd.read_csv(meta_path, index_col=0)

        # Align OTU and taxa on shared NCBI IDs, then attach genus labels
        shared_ids = otu.index.intersection(taxa.index)
        otu = otu.loc[shared_ids].copy()
        otu["Genus"] = taxa.loc[shared_ids, "Genus"].str.lower().values

        # Sum read counts per genus per barcode, then transpose to (barcodes × genera)
        genus_counts = otu.groupby("Genus").sum().T

        # Swap barcode filenames for patient initials
        barcode_to_patient = meta["Patient.Initials"].to_dict()
        genus_counts.index = genus_counts.index.map(lambda b: barcode_to_patient.get(b, b))
        genus_counts.index.name = "Sample"

        out_path = self.sort_dir / "taxonomy_counts.csv"
        genus_counts.to_csv(out_path)
        print(f"Taxonomy counts saved to {out_path}")

        return genus_counts

    def generate_taxonomy_summary(self):
        candidate_dirs = [self.input_dir, self.run_path, self.base_path / "raw-data"]
        raw_data_dir = next(
            (d for d in candidate_dirs
             if (d / "otu_table.csv").exists()
             and (d / "taxa.csv").exists()
             and (d / "sample_data.csv").exists()),
            None
        )

        if raw_data_dir is None:
            print("Warning: Could not generate taxonomy summary — raw input files missing.")
            return pd.DataFrame()

        otu  = pd.read_csv(raw_data_dir / "otu_table.csv",  index_col=0)
        taxa = pd.read_csv(raw_data_dir / "taxa.csv",        index_col=0)
        meta = pd.read_csv(raw_data_dir / "sample_data.csv", index_col=0)

        shared_ids = otu.index.intersection(taxa.index)
        otu  = otu.loc[shared_ids]
        taxa = taxa.loc[shared_ids]

        barcode_to_patient = meta["Patient.Initials"].to_dict()

        rows = []
        for barcode in otu.columns:
            present = otu[barcode] > 0
            genera_identified  = taxa.loc[present, "Genus"].str.lower().nunique()
            species_identified = taxa.loc[present, "Species"].str.lower().nunique()
            rows.append({
                "Sample":             barcode_to_patient.get(barcode, barcode),
                "genera_identified":  genera_identified,
                "species_identified": species_identified,
            })

        summary = pd.DataFrame(rows)
        out_path = self.sort_dir / "taxonomy_summary.csv"
        summary.to_csv(out_path, index=False)
        print(f"Taxonomy summary saved to {out_path}")
        return summary

    def run_differential_analysis(self, abundances, patient_id):
        results = []
        genera = [c for c in abundances.index if not re.search("photobacterium", c, re.I)]
        
        for genus in genera:
            patient_val = abundances[genus]
            
            if genus in self.reference.columns:
                ref_vals = self.reference[genus].dropna().values
            else:
                ref_vals = np.zeros(len(self.reference))
            
            if len(np.unique(ref_vals)) <= 1:
                continue

            t_stat, p_val = stats.ttest_1samp(ref_vals, patient_val)
            n = len(ref_vals)
            sd = np.std(ref_vals, ddof=1)
            mean_val = np.mean(ref_vals)
            ci_halfwidth = stats.t.ppf(0.975, n - 1) * (sd / np.sqrt(n))
            
            results.append({
                "Sample": patient_id,
                "Genus": genus,
                "Patient_Abundance": patient_val,
                "Reference_Mean": mean_val,
                "Reference_SD": sd,
                "T_Statistic": t_stat,
                "P_Value": p_val,
                "Optimal_Lower_Bound": mean_val - ci_halfwidth,
                "Optimal_Upper_Bound": mean_val + ci_halfwidth
            })
            
        return pd.DataFrame(results)

    def plot_top10(self, abundances, patient_id):
        """
        Generates an enhanced Top 10 Bacteria bar plot.
        - Adds percentage labels to the end of each bar.
        - Cleans the title to remove raw patient IDs.
        - Adds proper axis labeling.
        """
        # 1. Data Cleaning
        data = abundances.to_frame(name="Abundance").reset_index()
        data.columns = ["Genus", "Abundance"]
        
        # Filter out lab contaminants and clean taxonomic prefixes
        data = data[~data["Genus"].str.contains("photobacterium", case=False)]
        data["Genus"] = data["Genus"].str.replace("^g__", "", regex=True).str.capitalize()
        
        # Get the top 10 rows
        top10 = data.sort_values("Abundance", ascending=False).head(10)

        # 2. Plot Initialization
        plt.figure(figsize=(10, 6)) # Increased width slightly for text labels
        ax = sns.barplot(data=top10, x="Abundance", y="Genus", color="#B8A9C9")
        
        # 3. Add Percentage Labels to bars
        # We iterate through the bars (patches) to place text at the end of each
        for p in ax.patches:
            width = p.get_width()
            ax.text(width + 0.5,        # Slightly to the right of the bar end
                    p.get_y() + p.get_height()/2, 
                    f'{width:.1f}%',    # Format to 1 decimal place
                    va='center',        # Centered vertically in the bar
                    fontsize=11, 
                    fontweight='bold',
                    color='#444444')

        # 4. Title and Axis Customization
        # Using a generic title as requested to avoid raw IDs/activation codes
        plt.title("Top 10 Bacteria Composition", fontweight='bold', fontsize=20, pad=20)
        
        # Add the X-axis label
        plt.xlabel("Relative Abundance (%)", fontweight='bold', fontsize=12, labelpad=10)
        plt.ylabel("") # Genus names are self-explanatory
        
        # Format the X-axis ticks
        plt.gca().xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f'{x:.0f}%'))
        
        # 5. Aesthetic Refinement
        # Set X-axis limit slightly higher than the max bar to fit the text labels
        plt.xlim(0, top10['Abundance'].max() + 8) 
        
        sns.despine(left=True, bottom=False) # Clean 'modern' look
        plt.tight_layout()
        
        plt.gca().set_yticklabels(plt.gca().get_yticklabels(), fontstyle='italic', fontsize=11)
        
        # 6. Save plot and companion CSV so report generator uses identical data
        save_path = self.plot_dir / f"{patient_id}_top10.png"
        plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()

        csv_path = self.plot_dir / f"{patient_id}_top10.csv"
        top10.to_csv(csv_path, index=False)

    def process_all(self):
        self.load_resources()
        self.calculate_benchmarks()
        self.generate_taxonomy_counts()
        self.generate_taxonomy_summary()
        score_accumulator = []
        stats_accumulator = []

        patient_files = list(self.input_dir.glob("*.csv"))
        
        # Pattern to match patient IDs like 'JB__100020' or 'ZD__100023'
        # Matches 2-3 letters, followed by one or more underscores, then any letters/numbers
        patient_pattern = re.compile(r"^[A-Z]{2,3}_+[A-Z0-9]+", re.I)

        for f in patient_files:
            patient_id = f.stem

            # Filter: If the filename doesn't look like a Patient ID, skip it
            if not patient_pattern.match(patient_id):
                print(f"Skipping non-patient file: {f.name}")
                continue

            df = pd.read_csv(f)
            df.columns = df.columns.str.lower()
            
            # Robust conversion to numeric to avoid mixed-type comparison errors
            row_data = df.iloc[0]
            abundances = pd.to_numeric(row_data, errors='coerce').dropna()

            # 1. Diversity Score
            div_raw = (abundances > 0).sum()
            div_score = self.scale_percentile_manual(div_raw, self.div_bins)

            # 2. F/B Ratio Score
            f_sum = abundances[abundances.index.isin(self.f_list)].sum()
            b_sum = abundances[abundances.index.isin(self.b_list)].sum()
            fb_ratio = f_sum / b_sum if b_sum > 0 else np.nan
            mb_score = self.scale_percentile_manual(fb_ratio, self.fb_bins)

            # 3. Proteobacteria Score
            proteo_raw = abundances[abundances.index.isin(self.p_list)].sum()
            gb_score = self.scale_percentile_manual(proteo_raw, self.p_bins, reverse=True)

            score_accumulator.append({
                "Sample": f.name,
                "Diversity_Richness_Raw": div_raw,
                "Diversity_Score_Scaled_1to10": div_score,
                "FB_Ratio_Raw": fb_ratio,
                "Metabolic_Balance_Score_1to10": mb_score,
                "Proteobacteria_Abundance_Raw": proteo_raw,
                "Gut_Barrier_Integrity_Score_1to10": gb_score
            })

            # Plotting (only happens for patients now)
            self.plot_top10(abundances, patient_id)

            # Stats
            patient_stats = self.run_differential_analysis(abundances, patient_id)
            stats_accumulator.append(patient_stats)

        # Final Exports
        if score_accumulator:
            pd.DataFrame(score_accumulator).to_csv(self.sort_dir / "all_patient_scores.csv", index=False)
        
        if stats_accumulator:
            master_stats = pd.concat(stats_accumulator)
            _, master_stats["Adjusted_P"], _, _ = multipletests(master_stats["P_Value"], method="fdr_bh")
            master_stats.to_csv(self.sort_dir / "differential_taxa.csv", index=False)

            sig_taxa = master_stats[
                (master_stats["Adjusted_P"] < 0.01) & 
                (abs(master_stats["Patient_Abundance"] - master_stats["Reference_Mean"]) > 1)
            ].sort_values(["Sample", "Adjusted_P"])
            
            sig_taxa.to_csv(self.sort_dir / "significant_taxa.csv", index=False)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=str, required=True)
    parser.add_argument("--base_dir", type=str, default="/home/smooi/Desktop/helen-pipeline")
    args = parser.parse_args()

    analyzer = LabMicrobiomeAnalyzer(args.run, args.base_dir)
    analyzer.process_all()