import pandas as pd
import matplotlib.pyplot as plt
import os
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
import numpy as np

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans"],
    "font.size": 14,
    "font.weight": "bold",
    "axes.titlesize": 18,
    "axes.labelsize": 18,
    "legend.fontsize": 12,
    "xtick.labelsize": 10,
    "ytick.labelsize": 16,
    "axes.titleweight": "bold",
    "lines.linewidth": 2.0,
    "lines.markersize": 6,
    "axes.linewidth": 2.0,
    "axes.grid": True,
    "axes.grid.axis": "y",
    "axes.grid.which": "major",
    "grid.color": "#DDDDDD",
    "grid.linestyle": "--",
    "grid.linewidth": 1.2,
    "axes.labelweight": "bold",
    "xtick.major.size": 5,
    "ytick.major.size": 5,
    "xtick.major.width": 1.0,
    "ytick.major.width": 1.0,
    "figure.figsize": (16, 8),
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.transparent": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# Device types and their paths
device_specs = [
    ("apk", "4gb"),
    ("apk", "6gb"),
    ("apk", "8gb"),
    ("apk", "12gb"),
    ("termux", "4gb"),
    ("termux", "6gb"),
    ("termux", "8gb"),
    ("termux", "12gb"),
    ("server", None),
]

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

# Resources to extract - organized by type (memory vs time)
resource_stages = {
    "memory": [
        "decompilation memory",
        "feature extraction memory",
        "feature saving memory",
        "testing memory",
    ],
    "time": [
        "decompilation time",
        "feature extraction time",
        "feature saving time",
        "testing time",
    ],
    "cpu": [
        "decompilation cpu",
        "feature extraction cpu",
        "feature saving cpu",
        "testing cpu",
    ],
    "temperature": [
        "decompilation temperature",
        "feature extraction temperature",
        "feature saving temperature",
        "testing temperature",
    ],
    "energy": [
        "decompilation energy",
        "feature extraction energy",
        "feature saving energy",
        "testing energy",
    ],
    "battery": [
        "decompilation battery",
        "feature extraction battery",
        "feature saving battery",
        "testing battery",
    ],
}

papers_folder = os.path.join(PROJECT_ROOT, 'papers')
output_base = os.path.join(PROJECT_ROOT, 'scripts', 'analysis', 'combined_resources', 'boxplots_by_paper')
os.makedirs(output_base, exist_ok=True)

paper_folders = [d for d in os.listdir(papers_folder)
                 if os.path.isdir(os.path.join(papers_folder, d))
                 and d not in ['graphs']]

print(f"Found {len(paper_folders)} paper folders")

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

for paper in sorted(paper_folders):
    print(f"\n{'='*60}")
    print(f"Processing paper: {paper}")
    print(f"{'='*60}")
    
    paper_output_dir = os.path.join(output_base, paper)
    os.makedirs(paper_output_dir, exist_ok=True)
    
    paper_real_name = paper_real_names.get(paper, paper)
    
    # Create separate plots for memory and time
    for resource_type, resource_list in resource_stages.items():
        print(f"  Creating {resource_type} plot...")
        
        # Collect data: {stage_device: [values]}
        stage_device_data = {}  # {stage_device_label: [values]}
        stage_device_labels = []  # For x-axis labels (ordered)
        
        for device_type, device_size in device_specs:
            if device_type == "server":
                device_path = os.path.join(papers_folder, paper, device_type)
                device_label = "server"
            else:
                device_path = os.path.join(papers_folder, paper, device_type, device_size)
                device_label = f"{device_type}_{device_size}"
            
            if not os.path.exists(device_path):
                continue
            
            output_csv = os.path.join(device_path, "output.csv")
            if not os.path.exists(output_csv):
                continue
            
            df = pd.read_csv(output_csv)
            
            # For each stage in this resource type, extract matching columns
            for resource_pattern in resource_list:
                # Special handling for feature extraction - combine FE1 and FE2
                if "feature extraction" in resource_pattern.lower():
                    fe1_pattern = resource_pattern.replace("feature extraction", "feature extraction 1")
                    fe2_pattern = resource_pattern.replace("feature extraction", "feature extraction 2")
                    
                    fe1_col = None
                    fe2_col = None
                    for col in df.columns:
                        if fe1_pattern in col.lower():
                            fe1_col = col
                        if fe2_pattern in col.lower():
                            fe2_col = col
                    
                    if fe1_col is None and fe2_col is None:
                        continue
                    
                    # Combine the values
                    values = combine_fe_values(df, fe1_col, fe2_col, resource_type)
                    stage_key = resource_pattern  # Use the generic pattern as key
                else:
                    # Find matching column for non-FE stages
                    matching_col = None
                    for col in df.columns:
                        if resource_pattern in col.lower():
                            matching_col = col
                            break
                    
                    if matching_col is None:
                        continue
                    
                    values = df[matching_col].dropna().values.tolist()
                    stage_key = resource_pattern
                
                if len(values) > 0:
                    stage_device_key = f"{stage_key}_{device_label}"
                    stage_device_data[stage_device_key] = values
                    
                    # Add to labels list (avoid duplicates)
                    if stage_device_key not in stage_device_labels:
                        stage_device_labels.append(stage_device_key)
        
        # Create combined boxplot for this resource type (memory or time)
        if not stage_device_data:
            print(f"    No data found for {resource_type}")
            continue
        
        fig, ax = plt.subplots(figsize=(14, 4))
        
        # Prepare data for boxplot
        box_data = [stage_device_data.get(label, []) for label in stage_device_labels]
        
        # Remove empty boxes
        non_empty_labels = []
        non_empty_data = []
        for i, label in enumerate(stage_device_labels):
            if len(box_data[i]) > 0:
                non_empty_labels.append(label)
                non_empty_data.append(box_data[i])
        
        if not non_empty_data:
            print(f"    No data to plot for {resource_type}")
            plt.close()
            continue
        
        # Create boxplot
        bp = ax.boxplot(non_empty_data, labels=non_empty_labels, patch_artist=True,
                       whiskerprops=dict(linewidth=2))
        
        # Color the boxes by stage (not by device)
        stage_colors = {}
        color_map = plt.cm.tab20(np.linspace(0, 1, len(resource_list)))
        for i, stage in enumerate(resource_list):
            stage_colors[stage] = color_map[i]
        
        for i, (patch, label) in enumerate(zip(bp['boxes'], non_empty_labels)):
            # Extract stage from label (e.g., "decompilation memory" from "decompilation memory_apk_4gb")
            stage = label.rsplit('_', maxsplit=1)[0] if '_' in label else label
            color = stage_colors.get(stage, 'lightblue')
            patch.set_facecolor(color)
        
        ax.set_xlabel(f'{paper_real_name}', fontweight='bold')
        ax.set_ylabel(f'{resource_type.title()} Values', fontweight='bold')
        # ax.set_title(f"{paper.upper()} - {resource_type.title()} by Stage and Device", fontweight='bold')
        ax.grid(True, alpha=0.3, axis='y')
        
        ax.set_xticklabels([])
        plt.tight_layout()
        
        # Save figure
        output_file = os.path.join(paper_output_dir, f"all_stages_{resource_type}.png")
        plt.savefig(output_file)
        plt.close()
        print(f"    Saved: {output_file}")

print(f"\n{'='*60}")
print(f"All boxplots saved to: {output_base}")
print(f"{'='*60}")
