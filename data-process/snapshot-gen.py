import asyncio
import argparse
import re
from pathlib import Path

from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError


def add_svg_padding(
    svg_path,
    top_pad=80,
    right_pad=80,
    bottom_pad=80,
    left_pad=80,
    scale=1.35,
):
    """
    Add padding while also scaling the Krona chart up.

    This prevents label clipping without making the graph look tiny
    in the final PDF/report.
    """

    svg_path = Path(svg_path)
    text = svg_path.read_text(encoding="utf-8")

    svg_match = re.search(r"<svg[^>]*>", text)
    if not svg_match:
        print(f"  ⚠️ No <svg> tag found in {svg_path.name}")
        return

    svg_tag = svg_match.group(0)

    width_match = re.search(r'width="([\d.]+)"', svg_tag)
    height_match = re.search(r'height="([\d.]+)"', svg_tag)
    viewbox_match = re.search(r'viewBox="([^"]+)"', svg_tag)

    if not width_match or not height_match:
        print(f"  ⚠️ Could not read SVG width/height for {svg_path.name}")
        return

    old_width = float(width_match.group(1))
    old_height = float(height_match.group(1))

    new_width = old_width * scale + left_pad + right_pad
    new_height = old_height * scale + top_pad + bottom_pad

    new_svg_tag = svg_tag
    new_svg_tag = re.sub(r'width="[\d.]+"', f'width="{new_width}"', new_svg_tag)
    new_svg_tag = re.sub(r'height="[\d.]+"', f'height="{new_height}"', new_svg_tag)

    if viewbox_match:
        new_svg_tag = re.sub(
            r'viewBox="[^"]+"',
            f'viewBox="0 0 {new_width} {new_height}"',
            new_svg_tag,
        )
    else:
        new_svg_tag = new_svg_tag[:-1] + f' viewBox="0 0 {new_width} {new_height}">'

    text = text.replace(svg_tag, new_svg_tag, 1)

    text = text.replace(
        new_svg_tag,
        new_svg_tag
        + f'\n<g transform="translate({left_pad},{top_pad}) scale({scale})">',
        1,
    )

    text = text.replace("</svg>", "</g>\n</svg>", 1)

    svg_path.write_text(text, encoding="utf-8")
    print(f"  ✅ Added SVG padding + scale: {svg_path.name}")

async def click_rare_microbe_close_button(snapshot_page):
    """
    Attempt to click Krona's rare-taxa close button.

    In your DevTools screenshot, this appears as:

    <input type="button"
           style="position: fixed; visibility: visible; right: ...; top: ...;">

    If DOM detection fails, fallback uses a bottom-right coordinate click.
    """

    await snapshot_page.wait_for_timeout(800)

    try:
        clicked = await snapshot_page.evaluate(
            """
            () => {
                const buttons = Array.from(document.querySelectorAll('input[type="button"]'));

                const candidates = buttons
                    .map(el => {
                        const rect = el.getBoundingClientRect();
                        const style = window.getComputedStyle(el);

                        return {
                            el,
                            top: rect.top,
                            left: rect.left,
                            width: rect.width,
                            height: rect.height,
                            position: style.position,
                            visibility: style.visibility,
                            display: style.display
                        };
                    })
                    .filter(item =>
                        item.position === "fixed" &&
                        item.visibility === "visible" &&
                        item.display !== "none" &&
                        item.width > 5 &&
                        item.height > 5
                    );

                if (candidates.length === 0) {
                    return false;
                }

                // Pick the lowest visible fixed input button.
                candidates.sort((a, b) => b.top - a.top);

                candidates[0].el.click();
                return true;
            }
            """
        )

        if clicked:
            await snapshot_page.wait_for_timeout(500)
            print("  ✅ Removed rare-microbe labels by fixed input button")
            return True

    except Exception as e:
        print(f"  ⚠️ DOM click failed: {e}")

    # Coordinate fallback.
    try:
        viewport = snapshot_page.viewport_size

        if viewport:
            await snapshot_page.mouse.click(
                viewport["width"] - 22,
                viewport["height"] - 22,
            )
            await snapshot_page.wait_for_timeout(500)
            print("  ✅ Removed rare-microbe labels using coordinate fallback")
            return True

    except Exception as e:
        print(f"  ⚠️ Coordinate click failed: {e}")

    print("  ⚠️ Rare-microbe close button not found")
    return False


async def download_krona_snapshot(page, html_file, snapshot_dir):
    """
    Open one Krona HTML file, generate a Snapshot popup,
    remove rare labels if possible, download SVG, and add padding.
    """

    file_url = f"file://{html_file.absolute()}"
    print(f"Processing {html_file.name}...")

    await page.goto(file_url)
    await page.wait_for_load_state("networkidle")
    await page.wait_for_timeout(500)

    snapshot_page = None

    try:
        async with page.expect_popup() as popup_info:
            await page.get_by_role("button", name="Snapshot").click()

        snapshot_page = await popup_info.value
        await snapshot_page.wait_for_load_state("networkidle")
        await snapshot_page.wait_for_timeout(800)

        await click_rare_microbe_close_button(snapshot_page)

        async with snapshot_page.expect_download() as download_info:
            await snapshot_page.get_by_role("link", name="Download Snapshot").click()

        download = await download_info.value

        output_name = html_file.stem.replace("_krona", "_snapshot") + ".svg"
        output_path = snapshot_dir / output_name

        await download.save_as(str(output_path))

        add_svg_padding(
            output_path,
            top_pad=160,
            right_pad=120,
            bottom_pad=120,
            left_pad=120,
        )

        print(f"✅ Saved snapshot: {output_path}")

    except PlaywrightTimeoutError as e:
        print(f"❌ Timeout while processing {html_file.name}: {e}")

    except Exception as e:
        print(f"❌ Failed to process {html_file.name}: {e}")

    finally:
        if snapshot_page:
            try:
                await snapshot_page.close()
            except Exception:
                pass


async def generate_snapshots(run_number, base_dir):
    """
    Generate cleaned Krona SVG snapshots for one pipeline run.
    """

    root_path = Path(base_dir).expanduser()

    krona_dir = root_path / "data" / f"run{run_number}" / "krona_outputs"
    snapshot_dir = root_path / "data" / f"run{run_number}" / "plots"

    if not krona_dir.exists():
        raise FileNotFoundError(f"Krona directory does not exist: {krona_dir}")

    snapshot_dir.mkdir(parents=True, exist_ok=True)

    html_files = sorted(krona_dir.glob("*.html"))

    if not html_files:
        print(f"⚠️ No Krona HTML files found in: {krona_dir}")
        return

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)

        context = await browser.new_context(
            device_scale_factor=3.0,
            viewport={"width": 1680, "height": 1100},
            accept_downloads=True,
        )

        page = await context.new_page()

        for html_file in html_files:
            await download_krona_snapshot(page, html_file, snapshot_dir)

        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate cleaned Krona SVG snapshots with padding."
    )

    parser.add_argument(
        "--run",
        type=str,
        required=True,
        help="Run number, e.g. 8 for data/run8.",
    )

    parser.add_argument(
        "--base_dir",
        type=str,
        default="/home/smooi/Desktop/helen-pipeline",
        help="Base project directory.",
    )

    args = parser.parse_args()

    asyncio.run(generate_snapshots(args.run, args.base_dir))