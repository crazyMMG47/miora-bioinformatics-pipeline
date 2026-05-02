"""
generate_report_json.py
=======================
Builds one *_report_data.json per patient from three pipeline CSVs,
a patient registry, taxonomy counts, microbiome breakdown data, and
a bacteria knowledge base.

Usage:
  python3 generate_report_json.py \
    --scores          data/run8/B_patient_scores.csv \
    --significant     data/run8/B_patient_significant_taxa.csv \
    --differential    data/run8/B_patient_differential_taxa.csv \
    --registry        patient_registry.csv \
    --bacteria_db     bacteria_db.json \
    --phylum_map      phylum_map.json \
    --top10_dir       top10_plots/ \
    --krona_dir       krona-output/ \
    --breakdown_dir   microbiome_breakdown/ \
    --taxonomy_counts taxonomy_counts/patient_taxonomy_counts.csv \
    --out_dir         data/run8/output/
"""

import argparse
import json
import os
import re
import pandas as pd


# ─────────────────────────────────────────────────────────────────────────────
# GTDB → classical phylum name mapping
# Sequencer outputs use GTDB taxonomy (e.g. p__Bacillota).
# The report uses classical names (e.g. Firmicutes).
# ─────────────────────────────────────────────────────────────────────────────
GTDB_TO_CLASSICAL = {
    "Bacillota":        "Firmicutes",
    "Actinomycetota":   "Actinobacteria",
    "Pseudomonadota":   "Proteobacteria",
    "Bacteroidota":     "Bacteroidota",
    "Fusobacteriota":   "Fusobacteria",
    "Verrucomicrobiota":"Verrucomicrobiota",
    "Campylobacterota": "Campylobacterota",
    "Spirochaetota":    "Spirochaetes",
    "Synergistota":     "Synergistetes",
    "Thermotogota":     "Thermotogae",
}

PHYLUM_COLORS = {
    "Firmicutes":        "#C8B878",
    "Bacteroidota":      "#D4A843",
    "Proteobacteria":    "#5BA8A0",
    "Actinobacteria":    "#E88A8A",
    "Verrucomicrobiota": "#8AB4D4",
    "Fusobacteria":      "#D4A0C8",
    "Unclassified":      "#CCCCCC",
    "Other":             "#CCCCCC",
}


def gtdb_to_classical(raw_phylum: str) -> str:
    """Strip p__ prefix and map GTDB phylum name to classical name."""
    stripped = raw_phylum.strip().lstrip("p__")
    return GTDB_TO_CLASSICAL.get(stripped, stripped)


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 1 — Score label
# ─────────────────────────────────────────────────────────────────────────────

def score_label(score: float) -> str:
    if score >= 8:
        return "Strong"
    elif score >= 4:
        return "Within Range"
    else:
        return "Needs Support"


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 2 — Genus name formatters
# ─────────────────────────────────────────────────────────────────────────────

def format_genus(raw: str) -> str:
    """'g__bacteroides' -> 'Bacteroides'"""
    return re.sub(r"^g__", "", raw.strip().lower()).capitalize()


def genus_key(raw: str) -> str:
    """'g__bacteroides' -> 'bacteroides'  (matches bacteria_db.json keys)"""
    return re.sub(r"^g__", "", raw.strip().lower())


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 3 — Bacteria knowledge base
# ─────────────────────────────────────────────────────────────────────────────

def load_bacteria_db(path: str) -> dict:
    if not path or not os.path.isfile(path):
        print("  warning: bacteria_db.json not found — using placeholder text.")
        return {}
    with open(path) as f:
        return json.load(f)


def db_lookup(bacteria_db: dict, genus_raw: str, direction: str) -> dict:
    key  = genus_key(genus_raw)
    name = format_genus(genus_raw)
    entry = bacteria_db.get(key)
    if entry:
        suffix = "low" if direction == "low" else "high"
        return {
            "display_name":   entry.get("display_name", name),
            "label":          entry.get("label", "neutral"),
            "description":    entry.get("description_short", f"[description pending for {name}]"),
            "interpretation": entry.get(f"interpretation_{suffix}", f"[interpretation pending for {name}]"),
            "recommendation": entry.get(f"recommendation_{suffix}", f"[recommendation pending for {name}]"),
        }
    return {
        "display_name":   name,
        "label":          "neutral",
        "description":    f"[description pending for {name}]",
        "interpretation": f"[interpretation pending for {name}]",
        "recommendation": f"[recommendation pending for {name}]",
    }


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 4 — Patient ID helpers
# Sample filename: DD___swo1TMKZ.csv  ->  short ID = DD
# ─────────────────────────────────────────────────────────────────────────────

def short_id(sample: str) -> str:
    return sample.split("___")[0]


def sample_clean(sample: str) -> str:
    """'DD___swo1TMKZ.csv' -> 'DD___swo1TMKZ'"""
    return sample.replace(".csv", "")


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 5 — Status classification
# T > 0  means ref_mean > patient  ->  patient is LOW
# T < 0  means ref_mean < patient  ->  patient is HIGH
# ─────────────────────────────────────────────────────────────────────────────

def classify_status(patient_pct: float, ref_pct: float, t_statistic: float) -> dict:
    direction = "low" if t_statistic > 0 else "high"
    relative_diff = (
        abs(patient_pct - ref_pct) / ref_pct if ref_pct > 0
        else (float("inf") if patient_pct > 0 else 0.0)
    )
    status = "Within Range" if relative_diff <= 0.15 else "Needs Support"
    return {"status": status, "direction": direction}


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 6 — Significant bacteria
# ─────────────────────────────────────────────────────────────────────────────

def build_significant_bacteria(sig_rows: pd.DataFrame, bacteria_db: dict) -> list:
    bacteria = []
    for _, row in sig_rows.iterrows():
        patient_pct = round(float(row["Patient_Abundance"]), 2)
        ref_pct     = round(float(row["Reference_Mean"]), 2)
        clf         = classify_status(patient_pct, ref_pct, float(row["T_Statistic"]))
        db          = db_lookup(bacteria_db, row["Genus"], clf["direction"])
        bacteria.append({
            "name":                db["display_name"],
            "genus_raw":           row["Genus"],
            "abundance_pct":       patient_pct,
            "ref_pct":             ref_pct,
            "optimal_lower_bound": round(float(row["Optimal_Lower_Bound"]), 4),
            "optimal_upper_bound": round(float(row["Optimal_Upper_Bound"]), 4),
            "t_statistic":         round(float(row["T_Statistic"]), 4),
            "adjusted_p":          float(row["Adjusted_P"]),
            "status":              clf["status"],
            "label":               db["label"],
            "direction":           clf["direction"],
            "interpretation":      db["interpretation"],
            "recommendation":      db["recommendation"],
        })
    return bacteria


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 7 — Top 10 bacteria by abundance
# ─────────────────────────────────────────────────────────────────────────────

def build_top10(diff_rows: pd.DataFrame, bacteria_db: dict) -> list:
    top = diff_rows.nlargest(10, "Patient_Abundance")
    result = []
    for _, row in top.iterrows():
        patient_pct = round(float(row["Patient_Abundance"]), 2)
        ref_pct     = round(float(row["Reference_Mean"]), 2)
        clf         = classify_status(patient_pct, ref_pct, float(row["T_Statistic"]))
        db          = db_lookup(bacteria_db, row["Genus"], clf["direction"])
        result.append({
            "display_name":  db["display_name"],
            "genus_raw":     row["Genus"],
            "abundance_pct": patient_pct,
            "ref_pct":       ref_pct,
            "label":         db["label"],
            "description":   db["description"],
        })
    return result


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 8 — Phyla breakdown from microbiome_breakdown CSV
#
# Uses the per-patient *_microbiome_breakdown_by_phylum.csv which has
# species-level rows with Phylum, Genus, Abundance_Percentage columns.
# Genus percentages are aggregated, GTDB phylum names translated to classical.
# Falls back to differential-taxa-derived phyla if the file is missing.
# ─────────────────────────────────────────────────────────────────────────────

def build_phyla_from_breakdown(breakdown_dir: str, sample_id: str,
                                phylum_map: dict) -> list:
    fname = f"{sample_id}_microbiome_breakdown_by_phylum.csv"
    path  = os.path.join(breakdown_dir, fname)
    if not os.path.isfile(path):
        return []

    df = pd.read_csv(path)
    # Aggregate Abundance_Percentage to genus level
    genus_agg = (
        df.groupby(["Phylum", "Genus"])["Abundance_Percentage"]
        .sum()
        .reset_index()
    )
    genus_agg = genus_agg[genus_agg["Abundance_Percentage"] > 0]

    phylum_groups: dict = {}
    for _, row in genus_agg.iterrows():
        classical = gtdb_to_classical(row["Phylum"])
        # strip g__ prefix, capitalize
        raw_genus  = row["Genus"].strip()
        genus_name = re.sub(r"^g__", "", raw_genus.lower()).capitalize()
        pct        = round(float(row["Abundance_Percentage"]), 2)

        if classical not in phylum_groups:
            phylum_groups[classical] = {
                "phylum":    classical,
                "total_pct": 0.0,
                "genera":    [],
            }
        phylum_groups[classical]["total_pct"] += pct
        phylum_groups[classical]["genera"].append({"name": genus_name, "pct": pct})

    for p in phylum_groups.values():
        p["total_pct"] = round(p["total_pct"], 2)
        p["genera"].sort(key=lambda g: g["pct"], reverse=True)

    return sorted(phylum_groups.values(), key=lambda x: x["total_pct"], reverse=True)


def build_phyla_from_diff(diff_rows: pd.DataFrame, phylum_map: dict) -> list:
    """Fallback: derive phyla from differential taxa when breakdown CSV is absent."""
    df = diff_rows.copy()
    df["phylum"] = df["Genus"].apply(
        lambda g: phylum_map.get(genus_key(g), "Unclassified")
    )
    df["abundance_pct"] = df["Patient_Abundance"].round(2)

    phylum_groups: dict = {}
    for phylum, grp in df.groupby("phylum"):
        total_pct = round(grp["abundance_pct"].sum(), 2)
        genera = [
            {"name": format_genus(row["Genus"]), "pct": round(row["abundance_pct"], 2)}
            for _, row in grp.sort_values("abundance_pct", ascending=False).iterrows()
            if row["abundance_pct"] > 0
        ]
        if genera:
            phylum_groups[phylum] = {
                "phylum":    phylum,
                "total_pct": total_pct,
                "genera":    genera,
            }
    return sorted(phylum_groups.values(), key=lambda x: x["total_pct"], reverse=True)


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 9 — Taxonomy counts (species + genera identified)
# ─────────────────────────────────────────────────────────────────────────────

def load_taxonomy_counts(path: str) -> pd.DataFrame:
    if not path or not os.path.isfile(path):
        return pd.DataFrame()
    return pd.read_csv(path)


def get_taxonomy_counts(tax_df: pd.DataFrame, sample_id: str) -> dict:
    """
    sample_id: 'JB___100020'
    Returns dict with genera_count and species_count from taxonomy_counts CSV.
    Falls back to None if not found (caller uses diff-taxa count then).
    """
    if tax_df.empty:
        return {}
    row = tax_df[tax_df["Patient"] == sample_id]
    if row.empty:
        return {}
    return {
        "genera_count":  int(row["Genera_Identified"].iloc[0]),
        "species_count": int(row["Species_Identified"].iloc[0]),
    }


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 10 — Patient registry
# ─────────────────────────────────────────────────────────────────────────────

def load_registry(registry_path: str) -> dict:
    if not registry_path or not os.path.isfile(registry_path):
        print("  warning: No registry file found — using placeholder patient info.")
        return {}
    df = pd.read_csv(registry_path)
    df.columns = df.columns.str.strip()
    return df.set_index("Sample").to_dict(orient="index")


def get_patient_info(sample: str, registry: dict) -> dict:
    pid = short_id(sample)
    if sample in registry:
        r = registry[sample]
        return {
            "id":              pid,
            "name":            r.get("Patient_Name",  "Unknown Patient"),
            "dob":             r.get("Date_of_Birth", "N/A"),
            "gender":          r.get("Gender",        "N/A"),
            "activation_code": sample_clean(sample).split("___")[-1],
            "report_date":     r.get("Report_Date",   "N/A"),
            "provider":        r.get("Provider",      "Miora Health"),
            "lab_director":    r.get("Lab_Director",  "N/A"),
            "clia_id":         r.get("CLIA_ID",       "N/A"),
        }
    return {
        "id":              pid,
        "name":            pid,
        "dob":             "N/A",
        "gender":          "N/A",
        "activation_code": sample_clean(sample).split("___")[-1],
        "report_date":     "N/A",
        "provider":        "Miora Health",
        "lab_director":    "N/A",
        "clia_id":         "N/A",
    }


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 11 — Assemble JSON
# ─────────────────────────────────────────────────────────────────────────────

def build_patient_json(
    scores_row:    pd.Series,
    sig_rows:      pd.DataFrame,
    diff_rows:     pd.DataFrame,
    patient_info:  dict,
    top10_dir:     str,
    krona_dir:     str,
    bacteria_db:   dict,
    phylum_map:    dict,
    breakdown_dir: str,
    tax_df:        pd.DataFrame,
) -> dict:

    div_score = int(scores_row["Diversity_Score_Scaled_1to10"])
    mb_score  = int(scores_row["Metabolic_Balance_Score_1to10"])
    gb_score  = int(scores_row["Gut_Barrier_Integrity_Score_1to10"])
    pid       = patient_info["id"]
    sid       = sample_clean(scores_row["Sample"])   # e.g. "JB___100020"

    # ── Figure paths ─────────────────────────────────────────────────────────
    top10_path = os.path.join(top10_dir, f"{sid}_top10.png")
    krona_path = os.path.join(krona_dir, f"{pid}.png")

    if not os.path.isfile(top10_path):
        print(f"  warning: top10 chart not found at {top10_path}")
    if not os.path.isfile(krona_path):
        print(f"  warning: Krona PNG not found at {krona_path}")

    # ── Taxonomy counts ───────────────────────────────────────────────────────
    counts = get_taxonomy_counts(tax_df, sid)
    if counts:
        genera_count  = counts["genera_count"]
        species_count = counts["species_count"]
    else:
        genera_count  = int((diff_rows["Patient_Abundance"] > 0).sum())
        species_count = genera_count
        print(f"  warning: taxonomy counts not found for {sid} — using diff-taxa count.")

    # ── Phyla ─────────────────────────────────────────────────────────────────
    phyla = build_phyla_from_breakdown(breakdown_dir, sid, phylum_map)
    if not phyla:
        print(f"  info: no breakdown CSV for {sid} — falling back to diff-taxa phyla.")
        phyla = build_phyla_from_diff(diff_rows, phylum_map)

    return {
        "patient": patient_info,
        "scores": {
            "diversity": {
                "score":        div_score,
                "label":        score_label(div_score),
                "raw_richness": int(scores_row["Diversity_Richness_Raw"]),
            },
            "metabolic": {
                "score":        mb_score,
                "label":        score_label(mb_score),
                "fb_ratio_raw": round(float(scores_row["FB_Ratio_Raw"]), 4),
            },
            "gut_barrier": {
                "score":              gb_score,
                "label":             score_label(gb_score),
                "proteobacteria_pct": round(float(scores_row["Proteobacteria_Percentage"]), 4),
            },
        },
        "significant_bacteria": build_significant_bacteria(sig_rows, bacteria_db),
        "top10":                build_top10(diff_rows, bacteria_db),
        "microbial_profile": {
            "species_count": species_count,
            "genera_count":  genera_count,
        },
        "phyla":   phyla,
        "figures": {
            "top10":       top10_path,
            "composition": krona_path,
        },
        "overall_interpretation": f"[TODO: overall interpretation for {patient_info['name']}]",
    }


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 12 — Entry point
# ─────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Generate per-patient report JSON files")
    parser.add_argument("--scores",          required=True,  help="All-patient scores CSV")
    parser.add_argument("--significant",     required=True,  help="All-patient significant taxa CSV")
    parser.add_argument("--differential",    required=True,  help="All-patient differential taxa CSV")
    parser.add_argument("--registry",        default="patient_registry.csv")
    parser.add_argument("--bacteria_db",     default="bacteria_db.json")
    parser.add_argument("--phylum_map",      default="phylum_map.json")
    parser.add_argument("--top10_dir",       default="top10_plots/",
                        help="Directory containing {sample}_top10.png files")
    parser.add_argument("--krona_dir",       default="krona-output/",
                        help="Directory containing {pid}.png Krona screenshots")
    parser.add_argument("--breakdown_dir",   default="microbiome_breakdown/",
                        help="Directory containing per-patient microbiome_breakdown_by_phylum CSVs")
    parser.add_argument("--taxonomy_counts", default="taxonomy_counts/patient_taxonomy_counts.csv",
                        help="CSV with genera and species counts per patient")
    parser.add_argument("--out_dir",         default="data/run8/output/")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)

    scores_df   = pd.read_csv(args.scores)
    sig_df      = pd.read_csv(args.significant)
    diff_df     = pd.read_csv(args.differential)
    registry    = load_registry(args.registry)
    bacteria_db = load_bacteria_db(args.bacteria_db)
    tax_df      = load_taxonomy_counts(args.taxonomy_counts)

    # Load phylum map (genus -> classical phylum name, lowercase keys)
    phylum_map: dict = {}
    if os.path.isfile(args.phylum_map):
        with open(args.phylum_map) as f:
            phylum_map = json.load(f)
    else:
        print(f"  warning: phylum_map not found at {args.phylum_map}")

    print(f"Bacteria DB: {len(bacteria_db)} entries")
    print(f"Scores: {len(scores_df)} patients\n")

    for _, scores_row in scores_df.iterrows():
        sample    = scores_row["Sample"]
        sid       = sample_clean(sample)
        sig_rows  = sig_df[sig_df["Sample"] == sample].copy()
        diff_rows = diff_df[diff_df["Sample"] == sample].copy()

        if diff_rows.empty:
            print(f"  warning: No differential taxa for {sample} — skipping.")
            continue

        patient_info = get_patient_info(sample, registry)
        print(f"Building: {sample}  (pid={patient_info['id']})")

        data = build_patient_json(
            scores_row, sig_rows, diff_rows,
            patient_info,
            top10_dir     = args.top10_dir,
            krona_dir     = args.krona_dir,
            bacteria_db   = bacteria_db,
            phylum_map    = phylum_map,
            breakdown_dir = args.breakdown_dir,
            tax_df        = tax_df,
        )

        out_path = os.path.join(args.out_dir, f"{patient_info['id']}_report_data.json")
        with open(out_path, "w") as f:
            json.dump(data, f, indent=2)
        print(f"  -> {out_path}\n")

    print(f"All JSON files written to {args.out_dir}")


if __name__ == "__main__":
    main()
