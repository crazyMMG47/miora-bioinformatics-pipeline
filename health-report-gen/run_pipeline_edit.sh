#!/bin/bash
# rerender_pdfs.sh
# ================
# Re-renders PDFs only from existing *_report_data.json files.
# Use this after editing bacteria_db.json, report.html, or patient JSON files.

set -e

PYTHON="/home/smooi/miniconda3/bin/python3"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Defaults ───────────────────────────────────────────────────────────────────
DATA_DIR="$SCRIPT_DIR/data/run8/output"
TEMPLATE="$SCRIPT_DIR/templates/report.html"
OUT_DIR="$SCRIPT_DIR/data/run8/output/pdfs"
LOGO="$SCRIPT_DIR/MioraLogo.png"

# ── Parse flags ────────────────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
  case "$1" in
    --data_dir)   DATA_DIR="$2";   shift 2;;
    --template)   TEMPLATE="$2";   shift 2;;
    --out_dir)    OUT_DIR="$2";    shift 2;;
    --logo)       LOGO="$2";       shift 2;;
    *) echo "Unknown argument: $1"; exit 1;;
  esac
done

echo "══════════════════════════════════════"
echo "   Miora PDF Re-render Pipeline"
echo "══════════════════════════════════════"
echo ""

echo "Step 1/2: Generating top-10 bacteria charts..."
$PYTHON "$SCRIPT_DIR/plot_top10.py" \
  --data_dir "$DATA_DIR" \
  --out_dir  "$SCRIPT_DIR/top10_plots"

echo ""
echo "Step 2/2: Rendering PDF reports..."
$PYTHON "$SCRIPT_DIR/render_reports.py" \
  --data_dir "$DATA_DIR" \
  --template "$TEMPLATE" \
  --out_dir  "$OUT_DIR" \
  --logo     "$LOGO"

echo ""
echo "Done. PDFs saved to: $OUT_DIR/"