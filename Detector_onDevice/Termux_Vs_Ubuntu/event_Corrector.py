import pandas as pd

# Load your CSV
df = pd.read_csv("6GB_FINAL_BG.csv")

# Iterate through rows and shift events up
for i in range(1, len(df)):
    if pd.isna(df.loc[i, "pgalloc_normal"]) and pd.notna(df.loc[i, "Event"]):
        # Move the event into the previous row
        df.loc[i-1, "Event"] = df.loc[i, "Event"]

# Drop rows where pgalloc_normal is NaN (event-only rows)
df_clean = df.dropna(subset=["pgalloc_normal"])

# Save cleaned CSV
df_clean.to_csv("page_log_clean.csv", index=False)

print("✅ Cleaned file saved as page_log_clean.csv")
