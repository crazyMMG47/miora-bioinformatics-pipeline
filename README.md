# Miora Gut Microbiome Report Pipeline

Generates per-patient PDF reports from sequencing output CSVs.

---

## Pipeline Overview

```
Sequencing CSVs  ──►  generate_report_json.py  ──►  *_report_data.json
                                                            │
patient_registry.csv ──────────────────────────────────────┘
bacteria_db.json  ──────────────────────────────────────────┘
phylum_map.json   ──────────────────────────────────────────┘
                                                            │
                       render_reports.py  ◄─────────────────┘
                                │
                       templates/report.html
                                │
                          PDFs (one per patient)
```

---

## Quick Start

```bash
# Full run (builds JSONs then renders PDFs)
bash run_pipeline.sh \
  --scores        data/run8/A_patient_scores.csv \
  --differential  data/run8/A_patient_differential_taxa.csv \
  --significant   data/run8/A_patient_significant_taxa.csv

# PDFs land in: data/run8/output/pdfs/
```

To re-render PDFs only (no JSON rebuild, e.g. after editing text):
```bash
/home/smooi/miniconda3/bin/python3 render_reports.py \
  --data_dir  data/run8/output/ \
  --template  templates/report.html \
  --out_dir   data/run8/output/pdfs/ \
  --logo      MioraLogo.png
```

---

## Inputs

| File / Folder | What it contains |
|---|---|
| `data/run8/A_patient_scores.csv` | Per-patient diversity, metabolic, and gut barrier scores |
| `data/run8/A_patient_significant_taxa.csv` | Bacteria with statistically significant differences from the reference population |
| `data/run8/A_patient_differential_taxa.csv` | Full differential taxa table (used for phylum breakdown) |
| `patient_registry.csv` | Patient demographics: name, DOB, gender, provider, activation code, CLIA ID |
| `top10_plots/` | Pre-generated bar chart PNGs (one per patient) |
| `krona-output/` | Pre-generated Krona composition PNGs (one per patient) |
| `microbiome_breakdown/` | Per-sample genus-level relative abundances, used to build phylum summaries |
| `taxonomy_counts/patient_taxonomy_counts.csv` | Species and genera counts per patient |

### Patient Registry

Edit `patient_registry.csv` to update patient demographics.  
Expected columns: `Patient_ID`, `Name`, `DOB`, `Gender`, `Activation_Code`, `Provider`, `Lab_Director`, `CLIA_ID`.

> The file on disk is `patient_registry.csv.numbers` (Mac Numbers). Open it in Numbers and export as CSV before running the pipeline.

---

## Key Scripts

### `generate_report_json.py`
Reads all input CSVs and produces one `*_report_data.json` per patient in the output directory.  
Run directly with `--help` to see all arguments.

### `render_reports.py`
Reads `*_report_data.json` files and renders each into a PDF via Jinja2 + WeasyPrint.  
This is the script to re-run after any text or template edits.

### `build_report_data.py`
Deprecated stub — forwards all arguments to `render_reports.py`.

---

## Editing Report Content

### Interpretation and recommendation text

Each bacterium's interpretation and recommendation text lives in **`bacteria_db.json`**.

```jsonc
"faecalibacterium": {
  "display_name": "Faecalibacterium",
  "label": "beneficial",              // beneficial | neutral | disruptive
  "description_short": "...",         // shown in the Top 10 table
  "interpretation_high": "...",       // shown when patient is HIGH vs reference
  "interpretation_low":  "...",       // shown when patient is LOW vs reference
  "recommendation_high": "...",       // shown in "What can you do?" when HIGH
  "recommendation_low":  "..."        // shown in "What can you do?" when LOW
}
```

Edit the relevant `interpretation_*` and `recommendation_*` fields and re-run `render_reports.py` to rebuild PDFs.

### Page layout and visual design

Edit **`templates/report.html`** (Jinja2 template). The CSS is embedded in `<style>` at the top; page sections are clearly commented (`{# PAGE 1 — COVER #}` etc.).

### Score gauge colours / thresholds

Edit the `gauge_svg()` function in **`render_reports.py`** (color map keyed to `"Strong"`, `"Within Range"`, `"Needs Support"`).

### Phylum colour badges

Edit the `PHYLUM_COLORS` dict in **`render_reports.py`**.

---

## Output

Each patient produces one PDF at `<out_dir>/<patient_id>_gut_microbiome_report.pdf`.

### Report pages (9 pages typical)

| Page | Content |
|---|---|
| 1 | Cover — patient info |
| 2 | Microbiome scores (diversity, metabolic balance, gut barrier) |
| 3–6 | Bacteria outside expected range (3 cards/page, dynamic count) |
| 7 | Microbial profile — species/genera counts + top-10 chart |
| 8 | Composition snapshot (Krona PNG) |
| 9 | Overall interpretation |

Differential bacteria pages scale automatically — no fixed page limit.
