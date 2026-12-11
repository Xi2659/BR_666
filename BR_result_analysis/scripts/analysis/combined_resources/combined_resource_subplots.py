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
    "legend.fontsize": 16,
    "xtick.labelsize": 12,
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
    "figure.figsize": (14, 8),
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.transparent": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# Device types and their paths
# (device_type, size, label)
device_specs = [
    ("apk", "4gb", "apk_4gb"),
    ("apk", "6gb", "apk_6gb"),
    ("apk", "8gb", "apk_8gb"),
    ("apk", "12gb", "apk_12gb"),
    ("termux", "4gb", "termux_4gb"),
    ("termux", "6gb", "termux_6gb"),
    ("termux", "8gb", "termux_8gb"),
    ("termux", "12gb", "termux_12gb"),
    ("server", None, "server"),
]

# Load sorted APK order from class_based_sorted.csv
sorted_csv_path = os.path.join(PROJECT_ROOT, 'graphs', 'graphs', 'class_based_sorted.csv')
sorted_apk_x = []
if os.path.exists(sorted_csv_path):
    sorted_df = pd.read_csv(sorted_csv_path)
    # sorted_apk_x = [os.path.basename(p)[:4] for p in sorted_df['path'] if p.endswith('.apk')]
    sorted_apk_x = [os.path.basename(p)[:4] for p in sorted_df['md5_hash']]
else:
    print(f"WARNING: Sorted CSV not found at {sorted_csv_path}, using unsorted order.")

# Resource columns to plot (case-insensitive substring match)
resource_info = [
    {"label": "Decompilation Memory", "col": "decompilation memory"},
    {"label": "Decompilation Time", "col": "decompilation time"},
    {"label": "Feature Saving Time", "col": "feature saving time"},
    {"label": "Testing Time", "col": "testing time"},
]

papers_folder = os.path.join(PROJECT_ROOT, 'papers')
output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'analysis', 'combined_resources', 'combined_resource_plots')
os.makedirs(output_dir, exist_ok=True)

def combine_fe_values(df, fe1_col, fe2_col, resource_type):
    """
    Combine feature extraction 1 and 2 values based on resource type.
    For time, energy, battery: add them
    For cpu, memory, temperature: take max
    """
    fe1_vals = df[fe1_col].dropna().values if fe1_col in df.columns else np.array([])
    fe2_vals = df[fe2_col].dropna().values if fe2_col in df.columns else np.array([])
    
    # If only one exists, use it
    if len(fe1_vals) == 0:
        return fe2_vals.tolist() if len(fe2_vals) > 0 else []
    if len(fe2_vals) == 0:
        return fe1_vals.tolist()
    
    # Combine based on resource type
    if resource_type in ["time", "energy", "battery"]:
        # Add them
        combined = fe1_vals + fe2_vals
    else:  # cpu, memory, temperature - take max
        combined = np.maximum(fe1_vals, fe2_vals)
    
    return combined.tolist()

paper_folders = [d for d in os.listdir(papers_folder)
                 if os.path.isdir(os.path.join(papers_folder, d))
                 and d not in ['graphs']]

colors = plt.cm.tab20(np.linspace(0, 1, len(paper_folders)))
paper_colors = {paper: colors[i] for i, paper in enumerate(sorted(paper_folders))}

for device_type, device_size, device_label in device_specs:
    print(f"\nProcessing device: {device_label}")
    fig, axs = plt.subplots(2, 2, figsize=(18, 10))
    all_apk_names_set = set()
    # For each resource, collect values per paper
    resource_data = [{paper: {} for paper in paper_folders} for _ in resource_info]
    for paper in sorted(paper_folders):
        if device_type == "server":
            device_path = os.path.join(papers_folder, paper, device_type)
        else:
            device_path = os.path.join(papers_folder, paper, device_type, device_size)
        if not os.path.exists(device_path):
            continue
        output_csv = os.path.join(device_path, "output.csv")
        if not os.path.exists(output_csv):
            continue
        print(f"Reading: {output_csv}")
        df = pd.read_csv(output_csv)
        # Find APK name column
        apk_col = None
        for col in df.columns:
            if col.lower() in ['apk name', 'apk', 'name']:
                apk_col = col
                break
        if apk_col is None:
            print(f"  No APK name column found in {output_csv}")
            continue
        for idx, row in df.iterrows():
            apk_name = row[apk_col]
            if isinstance(apk_name, str) and apk_name.lower().endswith('.apk'):
                apk_name = apk_name[:-4]
            apk_x = apk_name[:4] if isinstance(apk_name, str) else str(apk_name)[:4]
            for i, res in enumerate(resource_info):
                # Check if this is a feature extraction column
                if "feature" in res["col"].lower() and "extraction" in res["col"].lower():
                    # Find both FE1 and FE2 columns
                    fe1_col = None
                    fe2_col = None
                    for col in df.columns:
                        if "feature extraction 1" in col.lower() and res["col"].split()[-1] in col.lower():
                            fe1_col = col
                        if "feature extraction 2" in col.lower() and res["col"].split()[-1] in col.lower():
                            fe2_col = col
                    
                    # Determine resource type (time, energy, battery, etc.)
                    resource_type = res["col"].split()[-1]  # last word is the resource type
                    
                    if fe1_col and fe2_col:
                        fe1_val = row[fe1_col] if not pd.isna(row[fe1_col]) else 0
                        fe2_val = row[fe2_col] if not pd.isna(row[fe2_col]) else 0
                        
                        # Combine based on resource type
                        if resource_type in ["time", "energy", "battery"]:
                            combined_val = fe1_val + fe2_val
                        else:  # cpu, memory, temperature - take max
                            combined_val = max(fe1_val, fe2_val)
                        
                        resource_data[i][paper][apk_x] = combined_val
                        all_apk_names_set.add(apk_x)
                    elif fe1_col and not pd.isna(row[fe1_col]):
                        resource_data[i][paper][apk_x] = row[fe1_col]
                        all_apk_names_set.add(apk_x)
                    elif fe2_col and not pd.isna(row[fe2_col]):
                        resource_data[i][paper][apk_x] = row[fe2_col]
                        all_apk_names_set.add(apk_x)
                else:
                    # Find matching column for non-FE stages
                    res_col = None
                    for col in df.columns:
                        if res["col"] in col.lower():
                            res_col = col
                            break
                    if res_col is not None and not pd.isna(row[res_col]):
                        resource_data[i][paper][apk_x] = row[res_col]
                        all_apk_names_set.add(apk_x)
    # Order x-axis by sorted CSV if available, else by sorted set
    if sorted_apk_x:
        all_apk_x_labels = [apk for apk in sorted_apk_x if apk in all_apk_names_set]
        all_apk_x_labels += [apk for apk in sorted(all_apk_names_set) if apk not in all_apk_x_labels]
    else:
        all_apk_x_labels = sorted(all_apk_names_set)
    # Plot each resource in a subplot
    for i, res in enumerate(resource_info):
        ax = axs[i//2, i%2]
        time_unit = '(s)'  # default
        # Determine if time conversion is needed for time subplots
        if i in [1, 2, 3]:
            # Check max value for all papers first
            all_values = []
            for paper in sorted(paper_folders):
                all_values.extend([resource_data[i][paper].get(apk, np.nan) for apk in all_apk_x_labels])
            max_time = np.nanmax(all_values) if len(all_values) > 0 else 0
            if max_time > 100:
                time_unit = '(min)'
        # Plot lines
        for paper in sorted(paper_folders):
            y_values = [resource_data[i][paper].get(apk, np.nan) for apk in all_apk_x_labels]
            # Convert memory to GB for subplot (0,0)
            if i == 0:
                y_values = [v / 1024 if not pd.isna(v) else np.nan for v in y_values]  # MB to GB
            # Convert time to minutes for time subplots if needed
            if i in [1, 2, 3] and time_unit == '(min)':
                y_values = [v / 60 if not pd.isna(v) else np.nan for v in y_values]
            ax.plot(all_apk_x_labels, y_values, marker='o', label=paper, linewidth=2, color=paper_colors[paper], linestyle='--')
        # Set y-axis label with units
        if i == 0:
            ax.set_ylabel('Decompilation Memory (GB)', fontweight='bold')
        elif i == 1:
            ax.set_ylabel(f'Decompilation Time {time_unit}', fontweight='bold')
        elif i == 2:
            ax.set_ylabel(f'Feature Saving Time {time_unit}', fontweight='bold')
        elif i == 3:
            ax.set_ylabel(f'Testing Time {time_unit}', fontweight='bold')
        # ax.set_title(res["label"], fontweight='bold')
        ax.grid(True, alpha=0.3)
        ax.legend(loc='best', frameon=True)
        # Only set xticks/labels for bottom row
        if i//2 == 1:
            ax.set_xlabel('Testing APK Hash', fontweight='bold')
            xticks_idx = list(range(0, len(all_apk_x_labels)))
            ax.set_xticks([all_apk_x_labels[j] for j in xticks_idx])
            ax.set_xticklabels([all_apk_x_labels[j] for j in xticks_idx], rotation=90, ha='right')
        else:
            ax.set_xticks([])
            ax.set_xticklabels([])
    plt.tight_layout()
    output_file = os.path.join(output_dir, f"combined_resource_subplots_{device_label}.png")
    plt.savefig(output_file)
    plt.close()
    print(f"  Plot saved to: {output_file}")

print(f"\nAll combined resource plots saved to: {output_dir}")
