Phase 1: Setup

Define the base directory: /home/smooi/Desktop/helen-pipeline/.

Identify the specific run output folder and ensure it exists (using pathlib).

Phase 2: Data Ingestion & Cleaning

Load the three CSVs from raw-data/.

Standardize column names (lowercase, replace spaces/dots with underscores).

Force the first column of each file to be the index/ID column to handle those "unnamed" headers gracefully.

Phase 3: The Transformation (The "T" in ETL)

Melt the OTU table into a long format.

Clean the genus column: enforce the g__ prefix and handle NAs.

The Aggregation: Group by sample and genus, sum the counts, and then calculate the percentage relative abundance (multiplied by 100).

The Validation: Verify that each sample’s percentages sum to 100.0 (within a small decimal tolerance).

Phase 4: Wide Matrix Generation

Pivot the data back to "Wide" format one time for the entire dataset. This ensures every patient file has the exact same columns (genera), even if a specific patient has 0 count for a certain bacteria.

Phase 5: Targeted Export

Filter for samples matching the barcode*.fastq.gz pattern.

Join with the metadata for patient initials and activation codes.

Loop through and save individual CSVs to the data/run{x}/raw/ directory.