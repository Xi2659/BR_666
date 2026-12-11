import pandas as pd

# Load the cleaned CSV
df = pd.read_csv("page_log_clean.csv")

# Calculate MemUsed
df["MemUsed (MB)"] = df["MemTotal (MB)"] - df["MemAvailable (MB)"]

# Page deltas
df["Total Pages Allocated"] = df["pgalloc_normal"].diff().fillna(0).astype(int)
df["Total Pages Freed"] = df["pgfree"].diff().fillna(0).astype(int)

# Convert page deltas into MB (4 KB = 0.00390625 MB)
df["Size of Pages Allocated (MB)"] = df["Total Pages Allocated"] * 4 / 1024
df["Size of Pages Freed (MB)"] = df["Total Pages Freed"] * 4 / 1024

# Memory change
df["MemUsed Change (MB)"] = df["MemUsed (MB)"].diff().fillna(0)

# Pages net memory change (alloc - free, in MB)
df["Pages Memory Change (MB)"] = (df["Total Pages Allocated"] - df["Total Pages Freed"]) * 4 / 1024

# Save new file
df.to_csv("page_log_with_metrics.csv", index=False)

print("✅ Metrics calculated and saved in page_log_with_metrics.csv")
