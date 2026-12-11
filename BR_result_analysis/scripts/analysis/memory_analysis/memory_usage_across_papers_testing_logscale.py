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
    "axes.labelsize": 17,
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
    "figure.figsize": (14, 4),
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.transparent": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# Mapping for pretty paper names
paper_real_names = {
    'andmaldetect': 'AndMalDetect',
    'dexray': 'DexRay',
    'mamadroid': 'MaMaDroid',
    'revealdroid': 'RevealDroid',
    'droidevolver': 'DroidEvolver',
    'drebin': 'Drebin',
    'malscan': 'MalScan',
    'robust': 'Robust',
    'mapas': 'Mapas',
    'hawk': 'Hawk',
}
# Mapping for learning algorithm from the provided table
paper_learning_algorithm = {
    'drebin': 'ML - SVM',
    'mamadroid': 'ML - RF',
    'revealdroid': 'ML - CART, Linear SVC',
    'droidevolver': 'ML - PA, OGD, AROW, RDA, Ada-FOBOS',
    'malscan': 'ML - RF',
    'dexray': 'DL - CNN',
    'andmaldetect': 'DL - MultiLayer GCN',
    'robust': 'ML - CGMM',
    'mapas': 'DL - CNN, Jaccard’s Similarity',
    'hawk': 'ML - DT / RF, DL - msGAT',
}

# Load sorted APK order from class_based_sorted.csv (md5_hash column)
sorted_csv_path = os.path.join(PROJECT_ROOT, 'graphs', 'graphs', 'class_based_sorted.csv')
if os.path.exists(sorted_csv_path):
    sorted_df = pd.read_csv(sorted_csv_path)
    sorted_apk_md5s = list(sorted_df['md5_hash'].astype(str))
else:
    print(f"WARNING: Sorted CSV not found: {sorted_csv_path}")
    sorted_apk_md5s = []

# Define device types and their paths
device_specs = [
    ('apk', '4gb', 'apk_4gb'),
    ('apk', '6gb', 'apk_6gb'),
    ('apk', '8gb', 'apk_8gb'),
    ('apk', '12gb', 'apk_12gb'),
    ('termux', '4gb', 'termux_4gb'),
    ('termux', '6gb', 'termux_6gb'),
    ('termux', '8gb', 'termux_8gb'),
    ('termux', '12gb', 'termux_12gb'),
    ('server', None, 'server'),
]

papers_folder = os.path.join(PROJECT_ROOT, 'papers')
output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'analysis', 'memory_analysis', 'memory_usage_plots_logscale')
os.makedirs(output_dir, exist_ok=True)

paper_folders = [d for d in os.listdir(papers_folder)
                 if os.path.isdir(os.path.join(papers_folder, d))
                 and d not in ['graphs']]

print(f"Found {len(paper_folders)} paper folders: {paper_folders}")

colors = plt.cm.tab20(np.linspace(0, 1, len(paper_folders)))
paper_colors = {paper: colors[i] for i, paper in enumerate(sorted(paper_folders))}

for device_type, device_size, device_label in device_specs:
    print(f"\nProcessing device: {device_label}")
    fig, ax = plt.subplots(figsize=(14, 4))
    paper_data = {paper: {} for paper in paper_folders}
    for paper in sorted(paper_folders):
        if device_type =="apk" and paper == "malscan":
            continue
        if device_size is not None:
            device_path = os.path.join(papers_folder, paper, device_type, device_size)
        else:
            device_path = os.path.join(papers_folder, paper, device_type)
        output_csv = os.path.join(device_path, "output.csv")
        if os.path.exists(output_csv):
            print(f"  Reading: {output_csv}")
            df = pd.read_csv(output_csv)
            # Find memory column for testing stage
            mem_col = None
            for col in df.columns:
                if 'testing' in col.lower() and 'memory' in col.lower() and 'mb' in col.lower():
                    mem_col = col
                    break
            if mem_col is None:
                for col in df.columns:
                    if 'test' in col.lower() and 'memory' in col.lower() and 'mb' in col.lower():
                        mem_col = col
                        break
            if mem_col is None:
                print(f"    No 'testing memory' column found")
                continue
            apk_col = None
            for col in df.columns:
                if col.lower() in ['apk name', 'apk', 'name']:
                    apk_col = col
                    break
            if apk_col is None:
                print(f"    No APK name column found")
                continue
            for idx, row in df.iterrows():
                apk_name = row[apk_col]
                mem_value = row[mem_col]
                if pd.isna(mem_value):
                    continue
                if isinstance(apk_name, str) and apk_name.lower().endswith('.apk'):
                    apk_name = apk_name[:-4]
                apk_first_4 = apk_name[:4] if isinstance(apk_name, str) else str(apk_name)[:4]
                paper_data[paper][apk_first_4] = mem_value
        else:
            print(f"    Not found: {output_csv}")
    all_apk_prefixes = set(apk for paper_dict in paper_data.values() for apk in paper_dict.keys())
    if sorted_apk_md5s:
        ordered_apk_prefixes = [md5[:4] for md5 in sorted_apk_md5s if md5[:4] in all_apk_prefixes]
    else:
        ordered_apk_prefixes = sorted(all_apk_prefixes)
    if not ordered_apk_prefixes:
        print(f"  No data found for device {device_label}")
        plt.close()
        continue
    for paper in sorted(paper_folders):
        y_values = [paper_data[paper].get(apk, np.nan) for apk in ordered_apk_prefixes]
        max_value = max(y_values)
        pretty_name = paper_real_names.get(paper, paper)
        learning_algo = paper_learning_algorithm.get(paper.lower(), 'unknown')
        ax.plot(
            ordered_apk_prefixes,
            y_values,
            marker='o',
            # label=f'{pretty_name} ({learning_algo}, max: {max_value:.2f})',
            label=f'{pretty_name}',
            color=paper_colors[paper],
            linewidth=2,
            linestyle='--'
        )
    ax.set_xlabel('Testing APK Hash', fontweight='bold')
    ax.set_ylabel('Memory Usage (MB)', fontweight='bold')
    ax.grid(True, alpha=0.3)
    ax.set_yscale('log')  # LOG SCALE
    ax.legend(loc='best', frameon=True, fontsize=18)
    plt.xticks(rotation=90, ha='right')
    plt.tight_layout()
    output_file = os.path.join(output_dir, f"memory_usage_{device_label}_logscale.png")
    plt.savefig(output_file)
    plt.close()
    print(f"  Plot saved to: {output_file}")
    print(f"  APK prefixes found: {len(ordered_apk_prefixes)}")

print(f"\nAll plots saved to: {output_dir}")
