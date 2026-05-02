#!/bin/bash

# ==============================================================================
# MIORA MICROBIOME PIPELINE MASTER CONTROLLER
# Description: Chains Data Organization, Analysis, and Visualization modules.
# Usage: ./run_pipeline.sh [run_number]
# ==============================================================================

# 1. Capture the run number (defaults to 8 if not provided)
RUN_NUM=${1:-8}
BASE_DIR="/home/smooi/Desktop/helen-pipeline"

# Colors for terminal output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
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
echo -e "\n${GREEN}[STEP 1/4] Organizing and Normalizing Raw Data...${NC}"
python data-process/organize-data.py --run "$RUN_NUM" --base_dir "$BASE_DIR"
if [ $? -ne 0 ]; then echo -e "${RED}❌ Step 1 Failed${NC}"; exit 1; fi

# STEP 2: Compute Scores & Differential Taxa
echo -e "\n${GREEN}[STEP 2/4] Computing Lab Scores, Stats, and Bar Plots...${NC}"
python data-process/analyze-run.py --run "$RUN_NUM" --base_dir "$BASE_DIR"
if [ $? -ne 0 ]; then echo -e "${RED}❌ Step 2 Failed${NC}"; exit 1; fi

# STEP 3: Generate Krona Plots
echo -e "\n${GREEN}[STEP 3/4] Generating Interactive Krona Visualizations...${NC}"
python data-process/krona-plot.py --run "$RUN_NUM" --base_dir "$BASE_DIR"
if [ $? -ne 0 ]; then echo -e "${RED}❌ Step 3 Failed${NC}"; exit 1; fi

# STEP 4: Automated Snapshots
# This visits each Krona HTML and saves a PNG for the final report
echo -e "\n${GREEN}[STEP 4/4] Capturing High-Res Snapshots for Final Report...${NC}"
python data-process/snapshot-gen.py --run "$RUN_NUM" --base_dir "$BASE_DIR"
if [ $? -ne 0 ]; then echo -e "${RED}❌ Step 4 Failed${NC}"; exit 1; fi

echo -e "\n${BLUE}==================================================${NC}"
echo -e "${BLUE}✅ PIPELINE COMPLETE FOR RUN $RUN_NUM ${NC}"
echo -e "Interactive Plots: $BASE_DIR/data/run$RUN_NUM/krona_outputs/${NC}"
echo -e "Report Snapshots:  $BASE_DIR/data/run$RUN_NUM/plots/${NC}"
echo -e "${BLUE}==================================================${NC}"