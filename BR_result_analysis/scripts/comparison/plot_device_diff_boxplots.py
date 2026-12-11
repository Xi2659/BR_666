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
    "font.size": 25,   
    "font.weight": "bold",
    "axes.titlesize": 25,
    "axes.labelsize": 25,
    "legend.fontsize": 25,
    "xtick.labelsize": 20,
    "ytick.labelsize": 25,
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
output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'comparison', 'device_diff_boxplots')
os.makedirs(output_dir, exist_ok=True)

# Read the input CSV
df = pd.read_csv(input_csv)

print(f"Input CSV shape: {df.shape}")
print(f"Columns: {df.columns.tolist()}")

# Extract columns that are device differences (skip the first column which is the row identifier)
device_diff_columns = [col for col in df.columns if col != 'paper_stage_apkname']

# Define stages to extract from the row names
stages = ['decompilation', 'feature extraction 1', 'feature extraction 2', 'feature saving', 'testing']

# For each device difference column, create a plot with boxplots for each stage
for device_col in device_diff_columns:
    print(f"\nProcessing column: {device_col}")
    
    # Create figure with subplots for each stage
    fig, axes = plt.subplots(1, len(stages), figsize=(5 * len(stages), 6))
    
    if len(stages) == 1:
        axes = [axes]
    
    # For each stage, extract the data and create a boxplot
    stage_data = {stage: [] for stage in stages}
    
    for idx, row in df.iterrows():
        row_name = row['paper_stage_apkname']
        value = row[device_col]
        
        # Skip NaN values
        if pd.isna(value):
            continue
        
        # Extract stage from row name
        # Row name format: paper_stage_apkname, e.g., "andmaldetect_decompilation memory_apk_1"
        for stage in stages:
            if stage.lower() in row_name.lower():
                stage_data[stage].append(value)
                break
    
    # Create boxplots
    for ax, stage in zip(axes, stages):
        data_to_plot = stage_data[stage]
        
        if len(data_to_plot) > 0:
            ax.boxplot(data_to_plot, patch_artist=True, widths=0.6,
                      boxprops=dict(facecolor='lightblue', color='black'),
                      whiskerprops=dict(color='black', linewidth=2),
                      capprops=dict(color='black'),
                      medianprops=dict(color='red', linewidth=2))
            ax.set_ylabel('Memory\nDifference (MB)', fontweight='bold')
            ax.set_title(stage.capitalize(), fontweight='bold', fontsize=18)
            ax.set_xticklabels([''])
            ax.grid(axis='y', alpha=0.3)
        else:
            ax.text(0.5, 0.5, 'No data', ha='center', va='center', transform=ax.transAxes)
            ax.set_title(stage.capitalize(), fontweight='bold', fontsize=18)
    
    # Overall title
    fig.suptitle(f'Memory Difference: {device_col}', fontsize=28, fontweight='bold', y=1.02)
    plt.tight_layout()
    
    # Save the plot
    output_file = os.path.join(output_dir, f"boxplot_{device_col.replace('-', '_')}.png")
    plt.savefig(output_file)
    plt.close()
    
    print(f"  Plot saved to: {output_file}")
    print(f"  Stage data counts: {[(stage, len(stage_data[stage])) for stage in stages]}")

print(f"\nAll plots saved to: {output_dir}")
