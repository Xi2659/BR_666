import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Load your CSV
df = pd.read_csv("final_results_pages_Vs_ram/4GB_RR_WBG.csv")

# Take absolute values of the diff column
diff_abs = df["diff"].abs().dropna()

# Sort values for CDF
sorted_vals = np.sort(diff_abs)
cdf = np.arange(1, len(sorted_vals)+1) / len(sorted_vals)

# Plot CDF
plt.figure(figsize=(8,6))
plt.plot(sorted_vals, cdf, marker=".", linestyle="none", alpha=0.7)
plt.xlabel("Absolute Difference of RAM and Page Memory Difference")
plt.ylabel("CDF")
plt.title("CDF of 6GB with standard BG")
plt.grid(True)

# Save plot
plt.savefig("cdf_diff.png", dpi=300)
plt.close()

print("✅ CDF plot saved as cdf_diff.png")
