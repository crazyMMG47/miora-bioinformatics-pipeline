#!/bin/bash

# ==============================================================================
# MIORA MICROBIOME PIPELINE MASTER CONTROLLER
# Description: Chains Data Organization, Analysis, Visualization, and PDF
#              Report Generation modules end-to-end.
# Usage: ./run_pipeline.sh [run_number]
# ==============================================================================

# 1. Capture the run number (defaults to 8 if not provided)
RUN_NUM=${1:-8}
BASE_DIR="/home/smooi/Desktop/helen-pipeline"

# Colors for terminal output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${BLUE}==================================================${NC}"
echo -e "${BLUE}🚀 STARTING MICROBIOME PIPELINE | RUN: $RUN_NUM ${NC}"
echo -e "${BLUE}==================================================${NC}"

# Check if environment is active
if [[ "$CONDA_DEFAULT_ENV" != "microbiome_env" ]]; then
    echo -e "${RED}⚠️  Warning: microbiome_env is not active.${NC}"
    echo -e "Please run 'conda activate microbiome_env' first."
    exit 1
fi

# STEP 1: Organize Data
echo -e "\n${GREEN}[STEP 1/6] Organizing and Normalizing Raw Data...${NC}"
python data-process/organize-data.py --run "$RUN_NUM" --base_dir "$BASE_DIR"
if [ $? -ne 0 ]; then echo -e "${RED}❌ Step 1 Failed${NC}"; exit 1; fi

# STEP 2: Compute Scores & Differential Taxa
echo -e "\n${GREEN}[STEP 2/6] Computing Lab Scores, Stats, and Bar Plots...${NC}"
python data-process/analyze-run.py --run "$RUN_NUM" --base_dir "$BASE_DIR"
if [ $? -ne 0 ]; then echo -e "${RED}❌ Step 2 Failed${NC}"; exit 1; fi

# STEP 3: Generate Krona Plots
echo -e "\n${GREEN}[STEP 3/6] Generating Interactive Krona Visualizations...${NC}"
python data-process/krona-plot.py --run "$RUN_NUM" --base_dir "$BASE_DIR"
if [ $? -ne 0 ]; then echo -e "${RED}❌ Step 3 Failed${NC}"; exit 1; fi

# STEP 4: Automated Snapshots
echo -e "\n${GREEN}[STEP 4/6] Capturing High-Res Snapshots for Final Report...${NC}"
python data-process/snapshot-gen.py --run "$RUN_NUM" --base_dir "$BASE_DIR"
if [ $? -ne 0 ]; then echo -e "${RED}❌ Step 4 Failed${NC}"; exit 1; fi

# STEP 5: Generate Report JSON Data
echo -e "\n${GREEN}[STEP 5/6] Building Patient Report Data (JSON)...${NC}"
python health-report-gen/generate_report_json.py \
    --scores "data/run${RUN_NUM}/sort/all_patient_scores.csv" \
    --significant "data/run${RUN_NUM}/sort/significant_taxa.csv" \
    --differential "data/run${RUN_NUM}/sort/differential_taxa.csv" \
    --registry "data/run${RUN_NUM}/raw/patient_registry.csv" \
    --bacteria_db "database/bacteria_db.json" \
    --krona_dir "data/run${RUN_NUM}/plots/" \
    --taxonomy_summary "data/run${RUN_NUM}/sort/taxonomy_summary.csv" \
    --out_dir "data/run${RUN_NUM}/json_output/"
if [ $? -ne 0 ]; then echo -e "${RED}❌ Step 5 Failed${NC}"; exit 1; fi

# STEP 6: Render PDF Reports
echo -e "\n${GREEN}[STEP 6/6] Rendering PDF Reports...${NC}"
python health-report-gen/render_reports.py \
    --data_dir "data/run${RUN_NUM}/json_output/" \
    --template "templates/report.html" \
    --out_dir "data/run${RUN_NUM}/output/pdfs/" \
    --logo "picture/MioraLogo.png"
if [ $? -ne 0 ]; then echo -e "${RED}❌ Step 6 Failed${NC}"; exit 1; fi

# Success message
echo -e "\n${BLUE}==================================================${NC}"
echo -e "${GREEN}✅ PIPELINE COMPLETE FOR RUN $RUN_NUM${NC}"
echo -e "${BLUE}==================================================${NC}"
echo -e "${YELLOW}Output Locations:${NC}"
echo -e "  📊 Interactive Plots: $BASE_DIR/data/run$RUN_NUM/krona_outputs/"
echo -e "  📸 Snapshots:        $BASE_DIR/data/run$RUN_NUM/plots/"
echo -e "  📄 JSON Data:        $BASE_DIR/data/run$RUN_NUM/json_output/"
echo -e "  📕 PDF Reports:      $BASE_DIR/data/run$RUN_NUM/output/pdfs/"
echo -e "${BLUE}==================================================${NC}\n"