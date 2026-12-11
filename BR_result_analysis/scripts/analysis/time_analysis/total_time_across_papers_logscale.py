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
    "axes.titlesize": 18,
    "axes.labelsize": 20,
    "legend.fontsize": 12,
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
    # Use first 4 chars of the APK name from the path column
    # sorted_apk_x = [os.path.basename(p)[:4] for p in sorted_df['md5_hash'] if p.endswith('.apk')]
    sorted_apk_x = [os.path.basename(p)[:4] for p in sorted_df['md5_hash']]
else:
    print(f"WARNING: Sorted CSV not found at {sorted_csv_path}, using unsorted order.")

# Stages to sum for total time (case-insensitive substring match)
stage_keywords = [
    "decompilation time", "feature extraction 1 time", "feature extraction 2 time", "feature saving time", "testing time"
]

papers_folder = os.path.join(PROJECT_ROOT, 'papers')
output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'analysis', 'time_analysis', 'total_time_plots_logscale')
os.makedirs(output_dir, exist_ok=True)

# Mapping for paper folder names to proper display names
paper_name_map = {
    'andmaldetect': 'AndMalDetect',
    'dexray': 'DexRay',
    'drebin': 'Drebin',
    'droidevolver': 'DroidEvolver',
    'hawk': 'Hawk',
    'malscan': 'MalScan',
    'mamadroid': 'MaMaDroid',
    'mapas': 'Mapas',
    'revealdroid': 'RevealDroid',
    'robust': 'Robust',
}

def get_paper_display_name(folder_name):
    return paper_name_map.get(folder_name.lower(), folder_name)

def sum_fe_times(row, df_cols):
    """
    Sum feature extraction 1 and 2 times.
    Returns the sum if both exist, or the single value if only one exists.
    """
    fe1_time = None
    fe2_time = None
    
    for col in df_cols:
        if "feature extraction 1" in col.lower() and "time" in col.lower():
            if not pd.isna(row[col]):
                fe1_time = row[col]
        elif "feature extraction 2" in col.lower() and "time" in col.lower():
            if not pd.isna(row[col]):
                fe2_time = row[col]
    
    if fe1_time is not None and fe2_time is not None:
        return fe1_time + fe2_time
    elif fe1_time is not None:
        return fe1_time
    elif fe2_time is not None:
        return fe2_time
    else:
        return None

paper_folders = [d for d in os.listdir(papers_folder)
                 if os.path.isdir(os.path.join(papers_folder, d))
                 and d not in ['graphs']]

# Colors for each paper
colors = plt.cm.tab20(np.linspace(0, 1, len(paper_folders)))
paper_colors = {paper: colors[i] for i, paper in enumerate(sorted(paper_folders))}

for device_type, device_size, device_label in device_specs:
    print(f"\nProcessing device: {device_label}")
    fig, ax = plt.subplots(figsize=(14, 4))
    all_apk_names_set = set()
    paper_apk_time = {paper: {} for paper in paper_folders}
    for paper in sorted(paper_folders):
        # Construct the path based on device type
        if device_type == "server":
            device_path = os.path.join(papers_folder, paper, device_type)
        else:
            device_path = os.path.join(papers_folder, paper, device_type, device_size)
        if not os.path.exists(device_path):
            continue
        for size in ([None] if device_type == "server" else [device_size]):
            size_path = device_path if size is None else device_path
            output_csv = os.path.join(size_path, "output.csv")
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
            # For each row, sum all stage time columns that exist
            for idx, row in df.iterrows():
                apk_name = row[apk_col]
                if isinstance(apk_name, str) and apk_name.lower().endswith('.apk'):
                    apk_name = apk_name[:-4]
                apk_x = apk_name[:4] if isinstance(apk_name, str) else str(apk_name)[:4]
                # apk_x = str(apk_name)
                total_time = 0.0
                found_any = False
                
                # Add decompilation time
                for col in df.columns:
                    if "decompilation" in col.lower() and "time" in col.lower():
                        if not pd.isna(row[col]):
                            total_time += row[col]
                            found_any = True
                        break
                
                # Add summed feature extraction times
                fe_time = sum_fe_times(row, df.columns)
                if fe_time is not None:
                    total_time += fe_time
                    found_any = True
                
                # Add feature saving time
                for col in df.columns:
                    if "feature saving" in col.lower() and "time" in col.lower():
                        if not pd.isna(row[col]):
                            total_time += row[col]
                            found_any = True
                        break
                
                # Add testing time
                for col in df.columns:
                    if "testing" in col.lower() and "time" in col.lower():
                        if not pd.isna(row[col]):
                            total_time += row[col]
                            found_any = True
                        break
                
                if found_any:
                    paper_apk_time[paper][apk_x] = total_time
                    all_apk_names_set.add(apk_x)
    # Order x-axis by sorted CSV if available, else by sorted set
    if sorted_apk_x:
        all_apk_x_labels = [apk for apk in sorted_apk_x if apk in all_apk_names_set]
        # Add any APKs not in sorted CSV at the end
        all_apk_x_labels += [apk for apk in sorted(all_apk_names_set) if apk not in all_apk_x_labels]
    else:
        all_apk_x_labels = sorted(all_apk_names_set)
    # Plot each paper as a line
    for paper in sorted(paper_folders):
        y_values = [paper_apk_time[paper].get(apk, np.nan) for apk in all_apk_x_labels]
        display_name = get_paper_display_name(paper)
        ax.plot(all_apk_x_labels, y_values, marker='o', label=display_name, linewidth=2, color=paper_colors[paper], linestyle='--')
    ax.set_xlabel('Testing APK Hash', fontweight='bold')
    ax.set_ylabel('Total Time (s)', fontweight='bold')
    ax.set_yscale('log')
    ax.grid(True, alpha=0.3)
    ax.legend(loc='best', frameon=True, fontsize=10)
    plt.xticks(ticks=range(len(all_apk_x_labels)), labels=all_apk_x_labels, rotation=90, ha='right')
    plt.tight_layout()
    output_file = os.path.join(output_dir, f"total_time_{device_label}_logscale.png")
    plt.savefig(output_file)
    plt.close()
    print(f"  Plot saved to: {output_file}")

print(f"\nAll plots saved to: {output_dir}")
