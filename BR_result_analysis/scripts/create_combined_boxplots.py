import pandas as pd
import matplotlib.pyplot as plt
import os
import numpy as np
from pathlib import Path

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans"],
    "font.size": 14,   
    "font.weight": "bold",
    "axes.titlesize": 16,
    "axes.labelsize": 14,
    "legend.fontsize": 12,
    "xtick.labelsize": 12,
    "ytick.labelsize": 12,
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
    "figure.figsize": (14, 6),
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.transparent": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# Configuration
RESOURCES_ROOT = Path("resources")
OUTPUT_ROOT = Path("boxplots")

DEVICE_MAP = {
    'APK_1': 'APK_4gb',
    'APK_2': 'APK_6gb',
    'APK_3': 'APK_8gb',
    'APK_4': 'APK_12gb',
    'Server': 'Server',
    'Termux_1': 'Termux_4gb',
    'Termux_2': 'Termux_6gb',
    'Termux_3': 'Termux_8gb',
    'Termux_4': 'Termux_12gb',
}

DEVICES = list(DEVICE_MAP.keys())
RESOURCES = ['time', 'memory', 'cpu', 'battery', 'energy', 'temperature', 'disk']

# Stage ordering
STAGES = ['Decompilation', 'Feature Extraction 1', 'Feature Extraction 2', 'Feature Saving', 'Testing']

def extract_stage_from_row(apk_hash_stage):
    """Extract stage from APK_Hash_Stage column."""
    # Format: hash_stage, e.g., "06e0a959f..._Decompilation"
    parts = apk_hash_stage.rsplit('_', 1)
    if len(parts) == 2:
        return parts[1]
    return None

def create_combined_boxplots():
    """Create combined boxplots with all stage values combined for each paper."""
    
    for device_name in DEVICES:
        print(f"\nProcessing device: {device_name}")
        device_display_name = DEVICE_MAP[device_name]
        
        for resource in RESOURCES:
            resource_csv = RESOURCES_ROOT / resource / f"{device_name}.csv"
            
            if not resource_csv.exists():
                print(f"  Skipping {resource}: file not found")
                continue
            
            print(f"  Creating combined boxplot for {resource}...")
            
            # Read CSV
            df = pd.read_csv(resource_csv)
            
            # Extract papers (all columns except APK_Hash_Stage)
            papers = sorted([col for col in df.columns if col != 'APK_Hash_Stage'])
            
            # Extract stage for filtering
            df['Stage'] = df['APK_Hash_Stage'].apply(extract_stage_from_row)
            
            # For disk resource, only use Feature Saving stage values
            if resource == 'disk':
                df = df[df['Stage'] == 'Feature Saving']
            
            # Prepare data for boxplot - combine all stage values for each paper
            data_to_plot = []
            labels = []
            
            for paper in papers:
                # Get all values for this paper (across all stages) and combine them
                values = df[paper].dropna().values
                # Filter out non-numeric or invalid values
                values = [v for v in values if isinstance(v, (int, float)) and not np.isnan(v)]
                
                if len(values) > 0:
                    data_to_plot.append(values)
                    labels.append(paper)
            
            if len(data_to_plot) == 0:
                print(f"    No data found for {resource}")
                continue
            
            # Create figure
            fig, ax = plt.subplots(figsize=(14, 6))
            
            # Create boxplot with all combined values
            bp = ax.boxplot(data_to_plot, tick_labels=labels, patch_artist=True, 
                       showfliers=False,
                       boxprops=dict(facecolor='lightblue', color='black', linewidth=1.5),
                       whiskerprops=dict(color='black', linewidth=2),
                       capprops=dict(color='black', linewidth=1.5),
                       medianprops=dict(color='red', linewidth=2.5))
            
            # Customize axis labels
            ax.set_xlabel('Papers', fontweight='bold', fontsize=14)
            ax.set_ylabel(f'{resource.capitalize()}', fontweight='bold', fontsize=14)
            ax.set_title(f'{resource.capitalize()}', fontweight='bold', fontsize=16)
            
            # Rotate x-axis labels
            ax.set_xticklabels(labels, rotation=45, ha='right', fontsize=12)
            
            # Add grid
            ax.grid(axis='y', alpha=0.3)
            
            # Add median values on top of boxes
            y_min, y_max = ax.get_ylim()
            y_position = y_max * 0.95
            
            for i, data in enumerate(data_to_plot):
                median_val = np.median(data)
                # Use 4 decimals for disk, 2 decimals for others
                decimal_places = 4 if resource == 'disk' else 2
                ax.text(i + 1, y_position, f'{median_val:.{decimal_places}f}', 
                       ha='center', va='bottom', fontsize=10, fontweight='bold', color='red')
            
            plt.tight_layout()
            
            # Save figure
            output_dir = OUTPUT_ROOT / device_display_name
            output_dir.mkdir(parents=True, exist_ok=True)
            
            output_file = output_dir / f"{resource}.png"
            
            plt.savefig(output_file, dpi=300, bbox_inches='tight')
            plt.close()
            
            print(f"    Created: {output_file}")

if __name__ == '__main__':
    print("Creating combined boxplots (all stages merged)...")
    create_combined_boxplots()
    print(f"\n✓ All combined boxplots saved to {OUTPUT_ROOT}/")
