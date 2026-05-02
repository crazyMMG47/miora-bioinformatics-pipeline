PYTHON="/home/smooi/miniconda3/bin/python3"

#!/bin/bash
# run_pipeline.sh
# ================
# One-command runner for the Miora report automation pipeline.
#
# # Usage:
#   bash run_pipeline.sh \
#     --scores        data/run8/B_patient_scores.csv \
#     --differential  data/run8/B_patient_differential_taxa.csv \
#     --significant   data/run8/B_patient_significant_taxa.csv \
#     --registry      patient_registry.csv \
#     --top10_dir     top10_plots/ \
#     --krona_dir     krona-output/ \
#     --breakdown_dir microbiome_breakdown/ \
#     --taxonomy_counts taxonomy_counts/patient_taxonomy_counts.csv \
#     --out           data/run8/output/
# #
# Outputs: <out>/pdfs/<patient_id>_gut_microbiome_report.pdf for each patient

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Defaults ───────────────────────────────────────────────────────────────────
SCORES="$SCRIPT_DIR/data/run8/B_patient_scores.csv"
DIFFERENTIAL="$SCRIPT_DIR/data/run8/B_patient_differential_taxa.csv"
SIGNIFICANT="$SCRIPT_DIR/data/run8/B_patient_significant_taxa.csv"
REGISTRY="$SCRIPT_DIR/patient_registry.csv"
TOP10_DIR="$SCRIPT_DIR/top10_plots/"
KRONA_DIR="$SCRIPT_DIR/krona-output/"
BREAKDOWN_DIR="$SCRIPT_DIR/microbiome_breakdown/"
TAXONOMY_COUNTS="$SCRIPT_DIR/taxonomy_counts/patient_taxonomy_counts.csv"
OUT_DIR="$SCRIPT_DIR/data/run8/output"

# ── Parse flags ────────────────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
  case "$1" in
    --scores)           SCORES="$2";           shift 2;;
    --differential)     DIFFERENTIAL="$2";     shift 2;;
    --significant)      SIGNIFICANT="$2";      shift 2;;
    --registry)         REGISTRY="$2";         shift 2;;
    --top10_dir)        TOP10_DIR="$2";        shift 2;;
    --krona_dir)        KRONA_DIR="$2";        shift 2;;
    --breakdown_dir)    BREAKDOWN_DIR="$2";    shift 2;;
    --taxonomy_counts)  TAXONOMY_COUNTS="$2";  shift 2;;
    --out)              OUT_DIR="$2";          shift 2;;
    *) echo "Unknown argument: $1"; exit 1;;
  esac
done

echo "══════════════════════════════════════"
echo "   Miora Report Automation Pipeline"
echo "══════════════════════════════════════"
echo ""

echo "Step 1/2: Building per-patient report JSON..."
$PYTHON "$SCRIPT_DIR/generate_report_json.py" \
  --scores          "$SCORES" \
  --differential    "$DIFFERENTIAL" \
  --significant     "$SIGNIFICANT" \
  --registry        "$REGISTRY" \
  --bacteria_db     "$SCRIPT_DIR/bacteria_db.json" \
  --phylum_map      "$SCRIPT_DIR/phylum_map.json" \
  --top10_dir       "$TOP10_DIR" \
  --krona_dir       "$KRONA_DIR" \
  --breakdown_dir   "$BREAKDOWN_DIR" \
  --taxonomy_counts "$TAXONOMY_COUNTS" \
  --out_dir         "$OUT_DIR"

echo ""
echo "Step 2/2: Rendering PDF reports..."
$PYTHON "$SCRIPT_DIR/render_reports.py" \
  --data_dir  "$OUT_DIR" \
  --template  "$SCRIPT_DIR/templates/report.html" \
  --out_dir   "$OUT_DIR/pdfs" \
  --logo      "$SCRIPT_DIR/MioraLogo.png"

echo ""
echo "Done. PDFs saved to: $OUT_DIR/pdfs/"
