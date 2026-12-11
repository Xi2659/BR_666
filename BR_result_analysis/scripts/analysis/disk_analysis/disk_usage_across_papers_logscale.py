
import pandas as pd
import matplotlib.pyplot as plt
import os
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
import numpy as np

# Load sorted APK order from class_based_sorted.csv (md5_hash column)
sorted_csv_path = os.path.join(PROJECT_ROOT, 'graphs', 'graphs', 'class_based_sorted.csv')
if os.path.exists(sorted_csv_path):
    sorted_df = pd.read_csv(sorted_csv_path)
    sorted_apk_md5s = list(sorted_df['md5_hash'].astype(str))
else:
    print(f"WARNING: Sorted CSV not found: {sorted_csv_path}")
    sorted_apk_md5s = []

plt.rcParams.update({
    # -------------------------
    # Font
    # -------------------------
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans"],
    "font.size": 16,   
    "font.weight": "bold",
    "axes.titlesize": 20,
    "axes.labelsize": 18,
    "legend.fontsize": 14,
    "xtick.labelsize": 16,
    "ytick.labelsize": 16,
    "axes.titleweight": "bold",

    # -------------------------
    # Lines
    # -------------------------
    "lines.linewidth": 2.0,
    "lines.markersize": 6,

    # -------------------------
    # Axes
    # -------------------------
    "axes.linewidth": 2.0,
    "axes.grid": True,
    "axes.grid.axis": "both",
    "axes.grid.which": "major",
    "grid.color": "#DDDDDD",
    "grid.linestyle": "--",
    "grid.linewidth": 1.2,
    "axes.labelweight": "bold",
    
    # -------------------------
    # Ticks
    # -------------------------
    "xtick.major.size": 5,
    "ytick.major.size": 5,
    "xtick.major.width": 1.0,
    "ytick.major.width": 1.0,

    # -------------------------
    # Figure
    # -------------------------
    "figure.figsize": (6, 4),
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.transparent": False,

    # -------------------------
    # PDF/PS output
    # -------------------------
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
# Mapping for feature type from the provided table
paper_feature_type = {
    'drebin': 'text',
    'mamadroid': 'graph',
    'revealdroid': 'text',
    'droidevolver': 'text',
    'malscan': 'graph',
    'dexray': 'image',
    'andmaldetect': 'graph',
    'errica et al.': 'graph',
    'mapas': 'graph',
    'hawk': 'graph',
}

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

# Path to papers folder
papers_folder = os.path.join(PROJECT_ROOT, 'papers')
output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'analysis', 'disk_analysis', 'disk_usage_plots_logscale')
os.makedirs(output_dir, exist_ok=True)

# Find all paper folders
paper_folders = [d for d in os.listdir(papers_folder) 
                 if os.path.isdir(os.path.join(papers_folder, d)) 
                 and d not in ['graphs']]

print(f"Found {len(paper_folders)} paper folders: {paper_folders}")

# Define colors for each paper
colors = plt.cm.tab20(np.linspace(0, 1, len(paper_folders)))
paper_colors = {paper: colors[i] for i, paper in enumerate(sorted(paper_folders))}

# Collect data for each device
for device_type, device_size, device_label in device_specs:
    print(f"\nProcessing device: {device_label}")
    
    # Create figure
    fig, ax = plt.subplots(figsize=(14, 4))
    
    # Dictionary to store data for each paper: {paper: {apk_first_4_chars: disk_value}}
    paper_data = {paper: {} for paper in paper_folders}
    
    # Iterate through each paper
    for paper in sorted(paper_folders):
        if device_type =="apk" and paper == "malscan":
            continue  # Skip malscan for apk devices

        # Construct the path based on device type
        if device_size is not None:
            device_path = os.path.join(papers_folder, paper, device_type, device_size)
        else:
            device_path = os.path.join(papers_folder, paper, device_type)
        
        output_csv = os.path.join(device_path, "output.csv")
        
        if os.path.exists(output_csv):
            print(f"  Reading: {output_csv}")
            df = pd.read_csv(output_csv)
            
            # Look for feature saving disk column first
            disk_col = None
            for col in df.columns:
                if ('feature saving' in col.lower() or 'data gen' in col.lower()) and 'disk' in col.lower() and 'mb' in col.lower():
                    print(f"    Found feature saving disk column: {col}")
                    disk_col = col
                    break
            
            # If no feature saving disk, look for combined FE1+FE2
            if disk_col is None:
                fe1_col = None
                fe2_col = None
                for col in df.columns:
                    if 'feature extraction 1' in col.lower() and 'disk' in col.lower() and 'mb' in col.lower():
                        fe1_col = col
                    elif 'feature extraction 2' in col.lower() and 'disk' in col.lower() and 'mb' in col.lower():
                        fe2_col = col
                
                if fe1_col is not None and fe2_col is not None:
                    print(f"    Found FE1 and FE2 disk columns, combining with max...")
                    disk_col = "combined_fe_disk"  # Placeholder name
                    df[disk_col] = np.maximum(df[fe1_col], df[fe2_col])
                elif fe1_col is not None:
                    print(f"    Found FE1 disk column (no FE2): {fe1_col}")
                    disk_col = fe1_col
                elif fe2_col is not None:
                    print(f"    Found FE2 disk column (no FE1): {fe2_col}")
                    disk_col = fe2_col

            if disk_col is None:
                print(f"    No disk column found (feature saving, FE1, or FE2)")
                continue
            
            print(f"    Using disk column: {disk_col}, max value: {df[disk_col].max()}")
            if(paper == "mapas"):
                print(df[disk_col])
            
            # Extract APK name column (case-insensitive)
            apk_col = None
            for col in df.columns:
                if col.lower() in ['apk name', 'apk', 'name']:
                    apk_col = col
                    break
            
            if apk_col is None:
                print(f"    No APK name column found")
                continue
            
            # Process each row
            for idx, row in df.iterrows():
                apk_name = row[apk_col]
                disk_value = row[disk_col]
                
                # Skip NaN values
                if pd.isna(disk_value):
                    continue
                
                # Remove .apk extension if present
                if isinstance(apk_name, str) and apk_name.lower().endswith('.apk'):
                    apk_name = apk_name[:-4]
                
                # Get first 4 characters of APK name
                apk_first_4 = apk_name[:4] if isinstance(apk_name, str) else str(apk_name)[:4]
                
                paper_data[paper][apk_first_4] = disk_value
        else:
            print(f"    Not found: {output_csv}")
    
    # Get all unique APK prefixes (first 4 chars of md5) present in the data
    all_apk_prefixes = set(apk for paper_dict in paper_data.values() for apk in paper_dict.keys())
    # Intersect with sorted_apk_md5s to keep only those present in both, and preserve CSV order
    if sorted_apk_md5s:
        ordered_apk_prefixes = [md5[:4] for md5 in sorted_apk_md5s if md5[:4] in all_apk_prefixes]
    else:
        ordered_apk_prefixes = sorted(all_apk_prefixes)

    if not ordered_apk_prefixes:
        print(f"  No data found for device {device_label}")
        plt.close()
        continue
    
    # Plot lines for each paper
    for paper in sorted(paper_folders):
        y_values = [paper_data[paper].get(apk, np.nan) for apk in ordered_apk_prefixes]
        # Filter out NaN values for max calculation
        valid_values = [v for v in y_values if not np.isnan(v)]
        max_value = max(valid_values) if valid_values else 0
        pretty_name = paper_real_names.get(paper, paper)
        feature_type = paper_feature_type.get(paper.lower(), 'unknown')
        ax.plot(
            ordered_apk_prefixes,
            y_values,
            marker='o',
            # label=f'{pretty_name} ({feature_type}, max: {max_value:.2f})',
            # label =f'{pretty_name}',
            label = f'{pretty_name} (max: {max_value:.3f} MB)',
            color=paper_colors[paper],
            linewidth=2,
            linestyle='--'
        )
    
    # Set labels and title
    ax.set_xlabel('Testing APK Hash', fontweight='bold')
    ax.set_ylabel('Feature Size (MB)', fontweight='bold')
    ax.grid(True, alpha=0.3)
    ax.set_yscale('log')  # <--- LOG SCALE
    
    # Add legend
    ax.legend(loc='best', frameon=True, fontsize=12)
    
    # Rotate x-axis labels for better readability
    plt.xticks(rotation=90, ha='right')
    
    plt.tight_layout()
    
    # Save the plot
    output_file = os.path.join(output_dir, f"disk_usage_{device_label}_logscale.png")
    plt.savefig(output_file)
    plt.close()
    
    print(f"  Plot saved to: {output_file}")
    print(f"  APK prefixes found: {len(all_apk_prefixes)}")
    
    # Save the actual paper_data used for this device's plot
    output_data_dir = os.path.join(output_dir, "paper_data_dumps")
    os.makedirs(output_data_dir, exist_ok=True)
    data_file = os.path.join(output_data_dir, f"paper_data_{device_label}.txt")
    with open(data_file, 'w') as f:
        f.write(f"paper_data for device: {device_label}\n")
        f.write("="*80 + "\n\n")
        f.write(str(paper_data))
    print(f"  Paper data saved to: {data_file}")

print(f"\nAll plots saved to: {output_dir}")
