#!/bin/bash

# ==============================================================================
# MIORA PDF REPORT RENDERER
# Description: Quickly generates PDF reports from existing JSON data files.
#              Use this when you've already run the full pipeline and just need
#              to regenerate PDFs (e.g., after template changes).
# Usage: ./render_pdfs.sh [run_number]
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
echo -e "${BLUE}📄 PDF REPORT RENDERER | RUN: $RUN_NUM ${NC}"
echo -e "${BLUE}==================================================${NC}"

# Check if environment is active
if [[ "$CONDA_DEFAULT_ENV" != "microbiome_env" ]]; then
    echo -e "${RED}⚠️  Warning: microbiome_env is not active.${NC}"
    echo -e "Please run 'conda activate microbiome_env' first."
    exit 1
fi

# Verify JSON input directory exists
JSON_DIR="data/run${RUN_NUM}/json_output/"
if [ ! -d "$JSON_DIR" ]; then
    echo -e "${RED}❌ Error: JSON directory not found at $JSON_DIR${NC}"
    echo -e "${YELLOW}Please run the full pipeline first with: ./run_pipeline.sh $RUN_NUM${NC}"
    exit 1
fi

# Count JSON files
JSON_COUNT=$(find "$JSON_DIR" -name "*_report_data.json" | wc -l)
if [ "$JSON_COUNT" -eq 0 ]; then
    echo -e "${RED}❌ Error: No JSON report data files found in $JSON_DIR${NC}"
    echo -e "${YELLOW}Please run the full pipeline first with: ./run_pipeline.sh $RUN_NUM${NC}"
    exit 1
fi

echo -e "${GREEN}Found $JSON_COUNT patient report file(s)${NC}\n"

# Render PDF Reports
echo -e "${GREEN}Rendering PDF Reports...${NC}"
python health-report-gen/render_reports.py \
    --data_dir "$JSON_DIR" \
    --template "templates/report.html" \
    --out_dir "data/run${RUN_NUM}/output/pdfs/" \
    --logo "picture/MioraLogo.png"

if [ $? -ne 0 ]; then
    echo -e "${RED}❌ PDF Rendering Failed${NC}"
    exit 1
fi

# Success message
echo -e "\n${BLUE}==================================================${NC}"
echo -e "${GREEN}✅ PDF RENDERING COMPLETE FOR RUN $RUN_NUM${NC}"
echo -e "${BLUE}==================================================${NC}"
echo -e "${YELLOW}PDF Reports:${NC}"
echo -e "  📕 Location: $BASE_DIR/data/run$RUN_NUM/output/pdfs/"
echo -e "  📊 Count:    $JSON_COUNT patient(s)"
echo -e "${BLUE}==================================================${NC}\n"
