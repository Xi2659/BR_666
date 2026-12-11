import pandas as pd
from paths import *

# -------- CONFIG --------
INPUT_CSV = MASTER_CSV_BENCH_RESULTS
OUTPUT_CSV = POST_MASTER_CSV_BENCH_RESULTS

DISK_ADD_CONSTANT_MB = 1.8   # Only add to TESTING disk usage columns
# ------------------------


def main():
    df = pd.read_csv(INPUT_CSV)

    # Identify disk usage columns (already in MB)
    disk_cols = [col for col in df.columns if col.endswith("Disk Usage (MB)")]

    # Add constant ONLY to Testing-related disk usage columns
    for col in disk_cols:
        if col.startswith("Testing"):   # Apply only to Testing columns
            df[col] = df[col] + DISK_ADD_CONSTANT_MB

    # Save final CSV
    df.to_csv(OUTPUT_CSV, index=False)
    print("Processing completed. Output saved to:", OUTPUT_CSV)


if __name__ == "__main__":
    main()
