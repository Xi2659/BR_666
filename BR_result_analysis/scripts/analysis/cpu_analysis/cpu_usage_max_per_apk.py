import pandas as pd
import matplotlib.pyplot as plt
import os
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
import numpy as np

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans"],
    "font.size": 16,
    "font.weight": "bold",
    "axes.titlesize": 20,
    "axes.labelsize": 18,
    "legend.fontsize": 24,
    "xtick.labelsize": 16,
    "ytick.labelsize": 16,
    "axes.titleweight": "bold",
    "lines.linewidth": 2.0,
    "lines.markersize": 6,
    "axes.linewidth": 2.0,
    "axes.grid": True,
    "axes.grid.axis": "both",
    "axes.grid.which": "major",
    "grid.color": "#DDDDDD",
    "grid.linestyle": "--",
    "grid.linewidth": 1.2,
    "axes.labelweight": "bold",
    "xtick.major.size": 5,
    "ytick.major.size": 5,
    "xtick.major.width": 1.0,
    "ytick.major.width": 1.0,
    "figure.figsize": (10, 6),
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.transparent": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# Paths
papers_folder = os.path.join(PROJECT_ROOT, 'papers')
output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'analysis', 'cpu_analysis', 'cpu_usage_plots')
os.makedirs(output_dir, exist_ok=True)

# Load sorted APK order from class_based_sorted.csv (md5_hash column)
sorted_csv_path = os.path.join(PROJECT_ROOT, 'graphs', 'graphs', 'class_based_sorted.csv')
if os.path.exists(sorted_csv_path):
    sorted_df = pd.read_csv(sorted_csv_path)
    sorted_apk_md5s = list(sorted_df['md5_hash'].astype(str))
else:
    print(f"WARNING: Sorted CSV not found: {sorted_csv_path}")
    sorted_apk_md5s = []

include_devices = ["apk", "termux"]
paper_folders = [d for d in os.listdir(papers_folder)
                 if os.path.isdir(os.path.join(papers_folder, d))
                 and d not in ['graphs']]
print(f"Found {len(paper_folders)} paper folders: {paper_folders}")

# Collect max CPU value for each APK in each output.csv, for each paper and device (no aggregation across papers)
plot_lines = []  # Each item: (paper, device_type, apk_names, max_cpu_values)
all_apk_names_set = set()
for paper in sorted(paper_folders):
    for device_type in include_devices:
        device_path = os.path.join(papers_folder, paper, device_type)
        if not os.path.exists(device_path):
            continue
        for size in os.listdir(device_path):
            size_path = os.path.join(device_path, size)
            output_csv = os.path.join(size_path, "output.csv")
            if not os.path.exists(output_csv):
                continue
            print(f"Reading: {output_csv}")
            df = pd.read_csv(output_csv)
            # Find CPU column
            cpu_col = None
            for col in df.columns:
                if 'cpu' in col.lower() and ('usage' in col.lower() or 'percent' in col.lower()):
                    cpu_col = col
                    break
            if cpu_col is None:
                for col in df.columns:
                    if 'cpu' in col.lower():
                        cpu_col = col
                        break
            if cpu_col is None:
                print(f"  No CPU column found in {output_csv}")
                continue
            # Find APK name column
            apk_col = None
            for col in df.columns:
                if col.lower() in ['apk name', 'apk', 'name']:
                    apk_col = col
                    break
            if apk_col is None:
                print(f"  No APK name column found in {output_csv}")
                continue
            # Group by APK, get max CPU for each APK in this CSV
            group = df.groupby(apk_col)[cpu_col].max()
            apk_names = [apk[:-4] if isinstance(apk, str) and apk.lower().endswith('.apk') else apk for apk in group.index]
            max_cpu_values = list(group.values)
            # Use only first 4 chars for x-ticks
            apk_x_labels = [apk[:4] if isinstance(apk, str) else str(apk)[:4] for apk in apk_names]
            all_apk_names_set.update(apk_x_labels)
            plot_lines.append((paper, device_type, apk_x_labels, max_cpu_values))

# Order x-axis by sorted CSV
if sorted_apk_md5s:
    all_apk_x_labels = [md5[:4] for md5 in sorted_apk_md5s if md5[:4] in all_apk_names_set]
else:
    all_apk_x_labels = sorted(all_apk_names_set)

# Plot
color_map = {"apk": "#1f77b4", "termux": "#ff7f0e"}
fig, ax = plt.subplots(figsize=(14, 4))
for paper, device_type, apk_x_labels, max_cpu_values in plot_lines:
    # Align y-values to global x-axis
    y_values = [np.nan] * len(all_apk_x_labels)
    for i, apk in enumerate(apk_x_labels):
        if apk in all_apk_x_labels:
            idx = all_apk_x_labels.index(apk)
            y_values[idx] = max_cpu_values[i]
    # Only show device type in legend, use only two colors
    label = "APK" if device_type == "apk" else "Termux"
    ax.plot(all_apk_x_labels, y_values, marker='o', label=label, linewidth=2, color=color_map[device_type], linestyle='--')
# Remove duplicate legend entries
handles, labels = ax.get_legend_handles_labels()
unique = dict(zip(labels, handles))
ax.legend(unique.values(), unique.keys(), loc='best', frameon=True, fontsize=16)

ax.set_xlabel('Testing APK Hash', fontweight='bold')
ax.set_ylabel('CPU Usage (%)', fontweight='bold')
ax.grid(True, alpha=0.3)
plt.xticks(ticks=range(len(all_apk_x_labels)), labels=all_apk_x_labels, rotation=90, ha='right')
plt.tight_layout()
output_file = os.path.join(output_dir, "cpu_usage_max_per_apk.png")
plt.savefig(output_file)
plt.close()
print(f"Plot saved to: {output_file}")
