import pandas as pd
import matplotlib.pyplot as plt
import os
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
import numpy as np

plt.rcParams.update({
    # -------------------------
    # Font
    # -------------------------
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans"],
    "font.size": 18,   
    "font.weight": "bold",
    "axes.titlesize": 20,
    "axes.labelsize": 18,
    "legend.fontsize": 16,
    "xtick.labelsize": 14,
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

# Path to the input CSV
input_csv = os.path.join(PROJECT_ROOT, 'scripts', 'comparison', 'device_differences.csv')
output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'comparison', 'stage_boxplots_4gb_12gb_comparison')
os.makedirs(output_dir, exist_ok=True)

# Read the input CSV
df = pd.read_csv(input_csv)

print(f"Input CSV shape: {df.shape}")
print(f"Columns: {df.columns.tolist()}")

# Extract columns that are device differences (skip the first column which is the row identifier)
device_diff_columns = [col for col in df.columns if col != 'paper_stage_apkname']

# Define stages to extract from the row names
stages = ['decompilation', 'feature extraction 1', 'feature extraction 2', 'feature saving', 'testing']

# Extract papers from the row names
papers = set()
for row_name in df['paper_stage_apkname']:
    parts = row_name.split('_')
    if parts:
        papers.add(parts[0])

papers = sorted(list(papers))
print(f"Found {len(papers)} papers: {papers}")

# Define device pairs for comparison (4gb and 12gb versions)
device_pairs = [
    ('server-4gb_apk', 'server-12gb_apk', '4GB APK vs 12GB APK'),
    ('server-4gb_termux', 'server-12gb_termux', '4GB Termux vs 12GB Termux'),
]

# For each device pair, create plots organized by stage
for device_4gb, device_12gb, pair_label in device_pairs:
    if device_4gb not in device_diff_columns or device_12gb not in device_diff_columns:
        print(f"Skipping pair: {pair_label} (columns not found)")
        continue
    
    print(f"\nProcessing device pair: {pair_label}")
    
    # Create output folder for this device pair
    pair_output_dir = os.path.join(output_dir, pair_label.replace(' ', '_').replace('vs', 'vs'))
    os.makedirs(pair_output_dir, exist_ok=True)
    
    # For each stage, create a plot with boxplots for each paper (4gb and 12gb side by side)
    for stage in stages:
        print(f"  Creating plot for stage: {stage}")
        
        # Create figure with a single plot
        fig, ax = plt.subplots(figsize=(13, 4.5))
        
        # For each paper, extract the data for this stage and devices
        paper_data_4gb = {paper: [] for paper in papers}
        paper_data_12gb = {paper: [] for paper in papers}
        
        for idx, row in df.iterrows():
            row_name = row['paper_stage_apkname']
            value_4gb = row[device_4gb]
            value_12gb = row[device_12gb]
            
            # Extract paper and stage from row name
            parts = row_name.split('_')
            if not parts:
                continue
            
            paper = parts[0]
            
            # Check if this row contains the current stage
            if stage.lower() in row_name.lower() and paper in papers:
                if pd.notna(value_4gb):
                    paper_data_4gb[paper].append(value_4gb)
                if pd.notna(value_12gb):
                    paper_data_12gb[paper].append(value_12gb)
        
        # Prepare data for boxplot (interleave 4gb and 12gb for each paper)
        data_to_plot = []
        labels = []
        
        for paper in papers:
            if len(paper_data_4gb[paper]) > 0:
                data_to_plot.append(paper_data_4gb[paper])
                labels.append(f"{paper.capitalize()}\n4GB")
            if len(paper_data_12gb[paper]) > 0:
                data_to_plot.append(paper_data_12gb[paper])
                labels.append(f"{paper.capitalize()}\n12GB")
        
        if len(data_to_plot) > 0:
            bp = ax.boxplot(data_to_plot, labels=labels, patch_artist=True, showfliers=False,
                       boxprops=dict(facecolor='lightblue', color='black'),
                       whiskerprops=dict(color='black', linewidth=2),
                       capprops=dict(color='black'),
                       medianprops=dict(color='red', linewidth=2))
            
            # Color alternating boxplots differently for better visualization
            colors = ['lightblue', 'lightcoral']
            for patch, label in zip(bp['boxes'], labels):
                if '4GB' in label:
                    patch.set_facecolor('lightblue')
                else:
                    patch.set_facecolor('lightcoral')
            
            # Get the current y-axis limits
            y_min, y_max = ax.get_ylim()
            y_position = y_max * 0.95  # Position at 95% of the max y value
            
            # Add median values at a fixed height (highest y tick)
            for i, data in enumerate(data_to_plot):
                median_val = np.median(data)
                ax.text(i + 1, y_position, f'{median_val:.0f}', 
                       ha='center', va='bottom', fontsize=18, fontweight='bold', color='red')
            
            ax.set_ylabel('Memory\nDifference (MB)', fontweight='bold')
            ax.grid(axis='y', alpha=0.3)
            
            # Rotate x-axis labels for better readability
            plt.xticks(rotation=30, ha='right')
        else:
            ax.text(0.5, 0.5, 'No data', ha='center', va='center', transform=ax.transAxes)
        
        # Overall title removed to save space
        plt.tight_layout()
        
        # Save the plot
        output_file = os.path.join(pair_output_dir, f"boxplot_{stage.replace(' ', '_')}.png")
        plt.savefig(output_file)
        plt.close()
        
        print(f"    Plot saved to: {output_file}")

print(f"\nAll plots saved to: {output_dir}")
