import pandas as pd
import os
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

# Path to the input CSV
input_csv = os.path.join(PROJECT_ROOT, 'scripts', 'comparison', 'memory_across_devices.csv')
output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'comparison')
os.makedirs(output_dir, exist_ok=True)

# Read the input CSV
df = pd.read_csv(input_csv)

print(f"Input CSV shape: {df.shape}")
print(f"Columns: {df.columns.tolist()}")

# Create output dataframe with the same row indices
output_df = df[['paper_stage_apkname']].copy()

# Define the differences to compute
differences = {
    'server-4gb_apk': ('server', 'apk_4gb'),
    'server-12gb_apk': ('server', 'apk_12gb'),
    'server-4gb_termux': ('server', 'termux_4gb'),
    'server-12gb_termux': ('server', 'termux_12gb'),
}

# Compute differences
for col_name, (device1, device2) in differences.items():
    if device1 in df.columns and device2 in df.columns:
        output_df[col_name] = df[device1] - df[device2]
        print(f"Created column: {col_name} = {device1} - {device2}")
    else:
        print(f"Warning: {device1} or {device2} not found in columns")

# Save to CSV
output_file = os.path.join(output_dir, "device_differences.csv")
output_df.to_csv(output_file, index=False)
print(f"\nOutput saved to: {output_file}")
print(f"Output CSV shape: {output_df.shape}")
print("\nFirst few rows:")
print(output_df.head())
