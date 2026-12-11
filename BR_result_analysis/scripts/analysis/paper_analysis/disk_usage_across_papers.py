import pandas as pd
import matplotlib.pyplot as plt
import os
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
import numpy as np

plt.rcParams.update({
    # -------------------------
    # Font
    # -------------------------
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans"],
    "font.size": 16,   
    "font.weight": "bold",
    "axes.titlesize": 18,
    "axes.labelsize": 16,
    "legend.fontsize": 14,
    "xtick.labelsize": 12,
    "ytick.labelsize": 14,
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
output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'analysis', 'paper_analysis', 'disk_usage_plots')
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
    fig, ax = plt.subplots(figsize=(14, 6))
    
    # Dictionary to store data for each paper: {paper: {apk_first_4_chars: disk_value}}
    paper_data = {paper: {} for paper in paper_folders}
    
    # Iterate through each paper
    for paper in sorted(paper_folders):
        # Construct the path based on device type
        if device_size is not None:
            device_path = os.path.join(papers_folder, paper, device_type, device_size)
        else:
            device_path = os.path.join(papers_folder, paper, device_type)
        
        output_csv = os.path.join(device_path, "output.csv")
        
        if os.path.exists(output_csv):
            print(f"  Reading: {output_csv}")
            df = pd.read_csv(output_csv)
            
            # Look for feature saving disk column
            disk_col = None
            for col in df.columns:
                if 'feature saving' in col.lower() and 'disk' in col.lower():
                    disk_col = col
                    break
            
            if disk_col is None:
                print(f"    No 'feature saving disk' column found")
                continue
            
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
    
    # Get all unique APK prefixes and sort them
    all_apk_prefixes = sorted(set(apk for paper_dict in paper_data.values() for apk in paper_dict.keys()))
    
    if not all_apk_prefixes:
        print(f"  No data found for device {device_label}")
        plt.close()
        continue
    
    # Plot lines for each paper
    for paper in sorted(paper_folders):
        y_values = [paper_data[paper].get(apk, np.nan) for apk in all_apk_prefixes]
        valid_values = [v for v in y_values if not np.isnan(v)]
        max_value = max(valid_values) if valid_values else 0
        ax.plot(all_apk_prefixes, y_values, marker='o', label=f'{paper} (max: {max_value:.0f})', 
                color=paper_colors[paper], linewidth=2, linestyle='--')
    
    # Set labels and title
    ax.set_xlabel('APK Name (First 4 chars)', fontweight='bold')
    ax.set_ylabel('Disk\nUsage (MB)', fontweight='bold')
    ax.grid(True, alpha=0.3)
    
    # Add legend
    ax.legend(loc='best', frameon=True, fontsize=12)
    
    # Rotate x-axis labels for better readability
    plt.xticks(rotation=45, ha='right')
    
    plt.tight_layout()
    
    # Save the plot
    output_file = os.path.join(output_dir, f"disk_usage_{device_label}.png")
    plt.savefig(output_file)
    plt.close()
    
    print(f"  Plot saved to: {output_file}")
    print(f"  APK prefixes found: {len(all_apk_prefixes)}")

print(f"\nAll plots saved to: {output_dir}")
