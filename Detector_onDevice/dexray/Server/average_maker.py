import pandas as pd

# --- CONFIG ---
input_csv = "max_cpu_summary.csv"       # your input file
output_csv = "averages_only.csv"  # output file

# --- STEP 1: Read the CSV ---
df = pd.read_csv(input_csv)

# --- STEP 2: Identify numeric columns only ---
numeric_cols = df.select_dtypes(include="number").columns

# --- STEP 3: Group by APK Name and compute averages ---
averages_df = df.groupby("APK Name")[numeric_cols].mean().reset_index()

# --- STEP 4: Save only averages to a new CSV ---
averages_df.to_csv(output_csv, index=False)

print(f"✅ Done! Averages saved to {output_csv}")
