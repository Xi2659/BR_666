import pandas as pd
import matplotlib.pyplot as plt
import os
import glob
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

    "xtick.minor.size": 3,
    "ytick.minor.size": 3,
    "xtick.minor.width": 0.8,
    "ytick.minor.width": 0.8,

    # -------------------------
    # Legends
    # -------------------------
    "legend.frameon": False,
    "legend.handlelength": 1.0,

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

# Path to the folder containing papers
base_directory = "papers"
output_dir = "scripts/analysis/boxplot_grid_output"
os.makedirs(output_dir, exist_ok=True)

# Define the stages and resources to plot
stages = ['decompilation', 'feature extraction', 'feature saving', 'testing']
resources = ['time', 'cpu', 'memory', 'battery', 'temperature', 'energy']

# Define colors and paper names
colors_10 = [
    "#A6CEE3",
    "#C0C0C0",
    "#A0522D",
    "#AAA662",
    "#FB9A99",
    "#DBB40C",
    "#FF796C",
    "#D1B26F",
    "#029386",
    "#06C2AC",
]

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

# Process files grouped by device
device_files = {
    "apk_4gb": [],
    "apk_6gb": [],
    "apk_8gb": [],
    "apk_12gb": [],
    "server": [],
    "termux_4gb": [],
    "termux_6gb": [],
    "termux_8gb": [],
    "termux_12gb": []
}

# Find all output.csv files and group them by device
for root, dirs, files in os.walk(base_directory):
    for sub_dir in ["apk/4gb", "apk/6gb", "apk/8gb", "apk/12gb", "server", "termux/4gb", "termux/6gb", "termux/8gb", "termux/12gb"]:
        target_dir = os.path.join(root, sub_dir)
        if os.path.exists(target_dir):
            for file in os.listdir(target_dir):
                if file.lower() == "output.csv":
                    file_path = os.path.join(target_dir, file)
                    # Extract paper name
                    parts = file_path.split(os.sep)
                    if "papers" in parts:
                        paper_name = parts[parts.index("papers") + 1]
                    else:
                        paper_name = "unknown"
                    
                    # Determine device
                    if "apk/4gb" in file_path:
                        device = "apk_4gb"
                    elif "apk/6gb" in file_path:
                        device = "apk_6gb"
                    elif "apk/8gb" in file_path:
                        device = "apk_8gb"
                    elif "apk/12gb" in file_path:
                        device = "apk_12gb"
                    elif "server" in file_path:
                        device = "server"
                    elif "termux/4gb" in file_path:
                        device = "termux_4gb"
                    elif "termux/6gb" in file_path:
                        device = "termux_6gb"
                    elif "termux/8gb" in file_path:
                        device = "termux_8gb"
                    elif "termux/12gb" in file_path:
                        device = "termux_12gb"
                    
                    device_files[device].append((file_path, paper_name))

# Process each device
for device, files in device_files.items():
    if not files:
        continue
    
    print(f"\nProcessing {device}...")
    
    # Load and combine all data for this device
    all_data = []
    for file_path, paper_name in files:
        try:
            df = pd.read_csv(file_path)
            df['paper'] = paper_real_names.get(paper_name, paper_name)
            all_data.append(df)
        except Exception as e:
            print(f"  Error reading {file_path}: {e}")
    
    if not all_data:
        continue
    
    combined_data = pd.concat(all_data, ignore_index=True)
    
    # Normalize column names - match the summary script logic exactly
    def normalize_column_name(col):
        col = col.lower()
        all_stages = ['decompilation', 'feature extraction 1', 'feature extraction 2', 'feature saving', 'testing']
        all_resources = ['time', 'battery', 'memory', 'energy', 'disk', 'cpu', 'temperature']
        
        # Only replace "feature extraction" if it's not already followed by a number
        if "feature extraction" in col and "feature extraction 1" not in col and "feature extraction 2" not in col:
            col = col.replace("feature extraction", "feature extraction 1")
        
        for stage in all_stages:
            if stage in col:
                for resource in all_resources:
                    if resource in col:
                        return f"{stage} {resource}"  # Keep FE1/FE2 separation!
        return col
    
    combined_data.columns = [normalize_column_name(col) for col in combined_data.columns]
    # print(f"  Normalized columns: {combined_data.columns.tolist()}")
    
    # Remove duplicate columns - keep the one with most non-NaN values
    unique_cols = combined_data.columns.unique()
    cols_to_keep = []
    for col in unique_cols:
        if list(combined_data.columns).count(col) > 1:
            # Multiple columns with same name - keep the one with most data
            matching = [i for i, c in enumerate(combined_data.columns) if c == col]
            best_idx = max(matching, key=lambda i: combined_data.iloc[:, i].notna().sum())
            cols_to_keep.append(best_idx)
        else:
            # Single column with this name
            cols_to_keep.append(list(combined_data.columns).index(col))
    
    combined_data = combined_data.iloc[:, sorted(set(cols_to_keep))]
    
    # Determine resources to plot
    is_server = device == "server"
    resources_to_plot = [res for res in resources if res != 'battery'] if is_server else resources
    
    # Create grid
    num_resources = len(resources_to_plot)
    num_stages = len(stages)
    fig, axes = plt.subplots(num_stages, num_resources, figsize=(5 * num_resources, 4 * num_stages), sharex=False)
    
    for j, resource in enumerate(resources_to_plot):
        # Combine FE1 and FE2
        fe1_col = f"feature extraction 1 {resource}"
        fe2_col = f"feature extraction 2 {resource}"
        combined_col = f"feature extraction {resource}"
        
        if fe1_col in combined_data.columns and fe2_col in combined_data.columns:
            if resource in ['time', 'energy', 'battery']:
                # For additive metrics: add both if both exist, otherwise use whichever exists
                fe1_vals = pd.to_numeric(combined_data[fe1_col], errors='coerce')
                fe2_vals = pd.to_numeric(combined_data[fe2_col], errors='coerce')
                # Where both exist, add them; where only one exists, use that one
                combined_data[combined_col] = fe1_vals.fillna(0) + fe2_vals.fillna(0)
                # But if both were NaN, result should be NaN
                combined_data[combined_col] = combined_data[combined_col].where((fe1_vals.notna()) | (fe2_vals.notna()), np.nan)
            else:
                combined_data[combined_col] = combined_data[[fe1_col, fe2_col]].max(axis=1)
        elif fe1_col in combined_data.columns:
            combined_data[combined_col] = combined_data[fe1_col]
        elif fe2_col in combined_data.columns:
            combined_data[combined_col] = combined_data[fe2_col]
        
        # Get stage columns for this resource
        stage_columns = []
        for stage in stages:
            if stage == 'feature extraction':
                if f"feature extraction {resource}" in combined_data.columns:
                    stage_columns.append(f"feature extraction {resource}")
                elif f"feature extraction 1 {resource}" in combined_data.columns:
                    stage_columns.append(f"feature extraction 1 {resource}")
            else:
                col = f"{stage} {resource}"
                if col in combined_data.columns:
                    stage_columns.append(col)
        
        if not stage_columns:
            continue
        
        # Get unique papers
        unique_papers = sorted(combined_data['paper'].unique())
        color_palette = colors_10[:len(unique_papers)]
        paper_colors = {paper: color for paper, color in zip(unique_papers, color_palette)}
        
        for i, stage_col in enumerate(stage_columns):
            if num_resources > 1:
                ax = axes[i, j]
            else:
                ax = axes[i]
            
            # Prepare data for box plot - include all papers, use 0 for missing data
            plot_data = []
            for paper in unique_papers:
                paper_data = combined_data[combined_data['paper'] == paper]
                
                # Access the column
                if stage_col in paper_data.columns:
                    col_data = paper_data[stage_col]
                    if isinstance(col_data, pd.Series):
                        values = pd.to_numeric(col_data, errors='coerce').values
                        # If all values are NaN, add a single 0 to represent missing data
                        if len(values) == 0 or pd.isna(values).all():
                            plot_data.append([0])
                        else:
                            # Keep non-NaN values, or use 0 for NaN
                            non_nan_values = values[~pd.isna(values)]
                            if len(non_nan_values) > 0:
                                plot_data.append(non_nan_values)
                            else:
                                plot_data.append([0])
            
            # Skip if no data
            if not plot_data or len(plot_data) == 0:
                continue
            
            # Create horizontal box plot (vert=False for horizontal orientation, matching barh)
            bp = ax.boxplot(plot_data, vert=False, patch_artist=True,
                           whiskerprops=dict(linewidth=2))
            
            # Color the boxes - match colors to papers in order
            for patch, paper in zip(bp['boxes'], unique_papers):
                patch.set_facecolor(paper_colors[paper])
            
            # Remove both x and y axis ticks - match bar graph script
            ax.set_yticklabels([])
            
            # Set log scale for x-axis
            ax.set_xscale('log')
            
            # Set y-axis label only for first column (j == 0) - match bar graph
            if j == 0:
                stage_name = ' '.join(stage_col.split(' ')[:-1]).capitalize()
                stage_name = stage_name.replace(' 1', '').replace(' 2', '')
                stage_name = stage_name.replace('extraction', 'Extraction').replace('saving', 'Saving')
                ax.set_ylabel(stage_name, fontweight='bold')
            
            # Set title only for top row (i == 0)
            if i == 0:
                resource_units = {
                    'time': 'Time (s)',
                    'cpu': 'CPU (%)',
                    'memory': 'Memory (MB)',
                    'battery': 'Battery (%)',
                    'temperature': 'Temperature (°C)',
                    'energy': 'Energy (J)'
                }
                label = resource_units.get(resource, resource.capitalize())
                ax.set_title(label, fontsize=25, fontweight='bold')
    
    # Add legend
    handles = [plt.Line2D([0], [0], color=color, lw=8) for color in paper_colors.values()]
    labels = paper_colors.keys()
    fig.legend(handles, labels, loc='lower center', ncol=9, frameon=False, fontsize=25)
    
    # Save
    plt.tight_layout(rect=[0, 0.05, 1, 0.95])
    plt.subplots_adjust(hspace=0.3, wspace=0.005)
    output_file = os.path.join(output_dir, f"boxplot_grid_{device}.png")
    plt.savefig(output_file, dpi=300)
    plt.close()
    
    print(f"  Saved: boxplot_grid_{device}.png")
