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
    "font.size": 16,   
    "font.weight": "bold",
    "axes.titlesize": 18,
    "axes.labelsize": 20,
    "legend.fontsize": 14,
    "xtick.labelsize": 20,
    "ytick.labelsize": 20,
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
base_output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'comparison', 'stage_boxplots_by_device')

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

# For each device difference column, create plots organized by stage and device
for device_col in device_diff_columns:
    print(f"\nProcessing device column: {device_col}")
    
    # Create output folder for this device
    device_output_dir = os.path.join(base_output_dir, device_col.replace('-', '_'))
    os.makedirs(device_output_dir, exist_ok=True)
    
    # For each stage, create a plot with boxplots for each paper
    for stage in stages:
        print(f"  Creating plot for stage: {stage}")
        
        # Create figure with a single plot
        fig, ax = plt.subplots(figsize=(10, 5))
        
        # For each paper, extract the data for this stage and device
        paper_data = {paper: [] for paper in papers}
        
        for idx, row in df.iterrows():
            row_name = row['paper_stage_apkname']
            value = row[device_col]
            
            # Skip NaN values
            if pd.isna(value):
                continue
            
            # Extract paper and stage from row name
            # Row name format: paper_stage_apkname, e.g., "andmaldetect_decompilation memory_apk_1"
            parts = row_name.split('_')
            if not parts:
                continue
            
            paper = parts[0]
            
            # Check if this row contains the current stage
            if stage.lower() in row_name.lower() and paper in papers:
                paper_data[paper].append(value)
        
        # Prepare data for boxplot
        data_to_plot = [paper_data[paper] for paper in papers if len(paper_data[paper]) > 0]
        labels = [paper.capitalize() for paper in papers if len(paper_data[paper]) > 0]
        
        if len(data_to_plot) > 0:
            bp = ax.boxplot(data_to_plot, labels=labels, patch_artist=True, showfliers=False,
                       boxprops=dict(facecolor='lightblue', color='black'),
                       whiskerprops=dict(color='black', linewidth=2),
                       capprops=dict(color='black'),
                       medianprops=dict(color='red', linewidth=2))
            ax.set_ylabel('Memory\nDifference (MB)', fontweight='bold')
            ax.grid(axis='y', alpha=0.3)
            
            # Get the current y-axis limits
            y_min, y_max = ax.get_ylim()
            y_position = y_max * 0.9 # Position at 95% of the max y value
            
            # Add median values at a fixed height (highest y tick)
            for i, data in enumerate(data_to_plot):
                median_val = np.median(data)
                ax.text(i + 1, y_position, f'{median_val:.0f}', 
                       ha='center', va='bottom', fontsize=20, fontweight='bold', color='red')
            
            # Rotate x-axis labels for better readability
            plt.xticks(rotation=30, ha='right')
        else:
            ax.text(0.5, 0.5, 'No data', ha='center', va='center', transform=ax.transAxes)
        
        # Removed title and x-label to save space
        plt.tight_layout()
        
        # Save the plot
        output_file = os.path.join(device_output_dir, f"boxplot_{stage.replace(' ', '_')}.png")
        plt.savefig(output_file)
        plt.close()
        
        print(f"    Plot saved to: {output_file}")
        print(f"    Paper data counts: {[(paper, len(paper_data[paper])) for paper in papers]}")

print(f"\nAll plots saved to: {base_output_dir}")
