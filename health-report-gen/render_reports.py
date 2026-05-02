"""
render_reports.py
=================
Reads per-patient JSON files and renders each into a self-contained
PDF report using Jinja2 + WeasyPrint.

Usage:
  python3 render_reports.py \
    --data_dir  data/run8/output/ \
    --template  templates/report.html \
    --out_dir   data/run8/output/pdfs/ \
    --logo      MioraLogo.png
"""

import argparse
import base64
import glob
import json
import math
import os

from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML


# ── Phylum badge colours ──────────────────────────────────────────────────────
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


# ── Image loader ──────────────────────────────────────────────────────────────

def load_image_uri(path: str, label: str = "Image") -> str:
    """
    Read any image file and return a base64 data URI.
    Embedding images as data URIs makes the PDF fully self-contained
    and avoids WeasyPrint path resolution issues.
    Returns empty string if file is missing — never crashes the render.
    """
    if not path:
        return ""
    abs_path = os.path.abspath(path)
    if not os.path.isfile(abs_path):
        print(f"   warning: {label} not found at {abs_path} — skipping.")
        return ""
    ext  = os.path.splitext(abs_path)[1].lower()
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}.get(ext, "image/png")
    with open(abs_path, "rb") as f:
        encoded = base64.b64encode(f.read()).decode("utf-8")
    return f"data:{mime};base64,{encoded}"


# ── SVG gauge ─────────────────────────────────────────────────────────────────

def gauge_svg(score: float, label: str, size: int = 110) -> str:
    """Returns an inline SVG circular gauge for a 1–10 score."""
    radius        = 40
    cx = cy       = size // 2
    circumference = 2 * math.pi * radius

    color = {
        "Strong":        "#7A9B5C",
        "Within Range":  "#C8A84B",
        "Needs Support": "#D97070",
    }.get(label, "#C8A84B")

    filled = (score / 10.0) * circumference
    gap    = circumference - filled

    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}" '
        f'xmlns="http://www.w3.org/2000/svg">'
        f'<circle cx="{cx}" cy="{cy}" r="{radius}" '
        f'fill="none" stroke="#E8E8E8" stroke-width="9"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{radius}" '
        f'fill="none" stroke="{color}" stroke-width="9" '
        f'stroke-linecap="round" '
        f'stroke-dasharray="{filled:.1f} {gap:.1f}" '
        f'transform="rotate(-90 {cx} {cy})"/>'
        f'<text x="{cx}" y="{cy - 4}" text-anchor="middle" '
        f'font-family="Poppins, Arial" font-size="16" font-weight="700" '
        f'fill="#1A1A1A">{int(score)}/10</text>'
        f'</svg>'
    )


# ── Renderer ──────────────────────────────────────────────────────────────────

def render_patient(data: dict, template, out_path: str, logo_uri: str) -> None:
    """Render one patient JSON to a PDF, embedding all images as data URIs."""
    figures         = data.get("figures", {})
    top10_uri       = load_image_uri(figures.get("top10", ""),       "Top-10 chart")
    composition_uri = load_image_uri(figures.get("composition", ""), "Composition chart")

    html_str = template.render(
        patient                = data["patient"],
        scores                 = data["scores"],
        significant_bacteria   = data["significant_bacteria"],
        top10                  = data["top10"],
        microbial_profile      = data["microbial_profile"],
        phyla                  = data["phyla"],
        figures                = {"top10": top10_uri, "composition": composition_uri},
        overall_interpretation = data["overall_interpretation"],
        phylum_colors          = PHYLUM_COLORS,
        gauge_svg              = gauge_svg,
        logo_uri               = logo_uri,
    )

    HTML(string=html_str, base_url=os.path.abspath(".")).write_pdf(out_path)
    print(f"   done: {out_path}")


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Render Miora patient PDF reports")
    parser.add_argument("--data_dir",  default="data/run8/output/",
                        help="Directory containing *_report_data.json files")
    parser.add_argument("--template",  default="templates/report.html")
    parser.add_argument("--out_dir",   default="data/run8/output/pdfs/")
    parser.add_argument("--logo",      default="MioraLogo.png")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)

    logo_uri = load_image_uri(args.logo, "Logo")
    if logo_uri:
        print(f"Logo loaded: {args.logo}")
    else:
        print("No logo found — continuing without it.")

    template_dir  = os.path.dirname(os.path.abspath(args.template))
    template_name = os.path.basename(args.template)
    env           = Environment(loader=FileSystemLoader(template_dir))
    env.globals["gauge_svg"] = gauge_svg
    template      = env.get_template(template_name)

    json_files = sorted(glob.glob(os.path.join(args.data_dir, "*_report_data.json")))
    if not json_files:
        print(f"No *_report_data.json files found in {args.data_dir}")
        return

    print(f"Found {len(json_files)} patient file(s).\n")

    for json_path in json_files:
        with open(json_path) as f:
            data = json.load(f)
        pid     = data["patient"]["id"]
        out_pdf = os.path.join(args.out_dir, f"{pid}_gut_microbiome_report.pdf")
        print(f"Rendering: {pid}")
        render_patient(data, template, out_pdf, logo_uri)

    print(f"\nAll reports rendered to {args.out_dir}")


if __name__ == "__main__":
    main()
