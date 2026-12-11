import pandas as pd

# Read the original CSV
df = pd.read_csv("o1.csv")

# Select only the needed columns
df_new = df[["APK Name", "dex_class_count", "dex_method_count", "size_kb"]]

# Save to new CSV
df_new.to_csv("class_based_sorted.csv", index=False)

print("New CSV saved as filtered.csv")
