import asyncio
from playwright.async_api import async_playwright
from pathlib import Path
import argparse

async def generate_snapshots(run_number, base_dir):
    root_path = Path(base_dir).expanduser()
    krona_dir = root_path / "data" / f"run{run_number}" / "krona_outputs"
    snapshot_dir = root_path / "data" / f"run{run_number}" / "plots"
    
    snapshot_dir.mkdir(parents=True, exist_ok=True)

    async with async_playwright() as p:
        # device_scale_factor=3.0 ensures ultra-sharp text
        browser = await p.chromium.launch()
        context = await browser.new_context(device_scale_factor=3.0)
        page = await context.new_page()
        
        for html_file in krona_dir.glob("*.html"):
            file_url = f"file://{html_file.absolute()}"
            print(f"Refining snapshot for {html_file.name}...")
            
            await page.goto(file_url)
            await page.wait_for_load_state("networkidle")

            try:
                # 1. Click the 'Snapshot' button and wait for the popup
                async with page.expect_popup() as popup_info:
                    await page.get_by_role("button", name="Snapshot").click()

                snapshot_page = await popup_info.value
                await snapshot_page.wait_for_load_state("networkidle")

                # 2. Click 'Download Snapshot' and capture the downloaded file
                output_name = html_file.stem.replace("_krona", "_snapshot") + ".png"
                output_path = snapshot_dir / output_name

                async with snapshot_page.expect_download() as download_info:
                    await snapshot_page.get_by_role("link", name="Download Snapshot").click()

                download = await download_info.value
                await download.save_as(str(output_path))
                print(f"✅ Downloaded snapshot saved: {output_path.name}")

                await snapshot_page.close()

            except Exception as e:
                print(f"❌ Failed to capture {html_file.name}: {e}")

        await browser.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=str, required=True)
    parser.add_argument("--base_dir", type=str, default="/home/smooi/Desktop/helen-pipeline")
    args = parser.parse_args()

    asyncio.run(generate_snapshots(args.run, args.base_dir))