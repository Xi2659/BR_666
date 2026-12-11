import os
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np

plt.rcParams.update({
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
    "xtick.minor.size": 3,
    "ytick.minor.size": 3,
    "xtick.minor.width": 0.8,
    "ytick.minor.width": 0.8,
    "legend.frameon": False,
    "legend.handlelength": 1.0,
    "figure.figsize": (6, 4),
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.transparent": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# Configuration
base_directory = "papers"
output_dir = "scripts/analysis/boxplot_grid_output_flipped"
os.makedirs(output_dir, exist_ok=True)

stages = ['decompilation', 'feature extraction', 'feature saving', 'testing']
resources = ['time', 'cpu', 'memory', 'battery', 'temperature', 'energy']

colors_10 = [
    "#A6CEE3", "#C0C0C0", "#A0522D", "#AAA662", "#FB9A99",
    "#DBB40C", "#FF796C", "#D1B26F", "#029386", "#06C2AC",
]

paper_real_names = {
    'andmaldetect': 'AndMalDetect', 'dexray': 'DexRay', 'mamadroid': 'MaMaDroid',
    'revealdroid': 'RevealDroid', 'droidevolver': 'DroidEvolver', 'drebin': 'Drebin',
    'malscan': 'MalScan', 'robust': 'Robust', 'mapas': 'Mapas', 'hawk': 'Hawk',
}

device_configs = {
    "apk_4gb": "apk/4gb", "apk_6gb": "apk/6gb", "apk_8gb": "apk/8gb", "apk_12gb": "apk/12gb",
    "server": "server", "termux_4gb": "termux/4gb", "termux_6gb": "termux/6gb",
    "termux_8gb": "termux/8gb", "termux_12gb": "termux/12gb"
}


def find_all_output_csv_files(base_dir):
    """Find all output.csv files grouped by device."""
    device_files = {device: [] for device in device_configs.keys()}
    
    for root, dirs, files in os.walk(base_dir):
        for file in files:
            if file.lower() == "output.csv":
                file_path = os.path.join(root, file)
                # Extract paper name
                parts = file_path.split(os.sep)
                if "papers" in parts:
                    paper_name = parts[parts.index("papers") + 1]
                else:
                    paper_name = "unknown"
                
                # Determine device
                for device, sub_path in device_configs.items():
                    # Normalize path separators
                    norm_path = file_path.replace("\\", "/")
                    norm_sub_path = sub_path.replace("\\", "/")
                    if norm_sub_path in norm_path:
                        device_files[device].append((file_path, paper_name))
                        break
    
    return device_files


def normalize_column_name(col):
    """Normalize column names to standardized format."""
    col = col.lower()
    all_stages = ['decompilation', 'feature extraction 1', 'feature extraction 2', 'feature saving', 'testing']
    all_resources = ['time', 'battery', 'memory', 'energy', 'disk', 'cpu', 'temperature']
    
    if "feature extraction" in col and "feature extraction 1" not in col and "feature extraction 2" not in col:
        col = col.replace("feature extraction", "feature extraction 1")
    
    for stage in all_stages:
        if stage in col:
            for resource in all_resources:
                if resource in col:
                    return f"{stage} {resource}"
    return col


def extract_column_vectors(file_path, paper_name):
    """Extract all values for each column from a single CSV file."""
    try:
        df = pd.read_csv(file_path)
        df['paper'] = paper_real_names.get(paper_name, paper_name)
        
        # Normalize columns
        df.columns = [normalize_column_name(col) for col in df.columns]
        
        return df
    except Exception as e:
        print(f"  Error reading {file_path}: {e}")
        return None


def combine_data_per_device(device_files):
    """Combine data from all papers for a device, handling duplicate columns intelligently."""
    all_data = []
    
    for file_path, paper_name in device_files:
        df = extract_column_vectors(file_path, paper_name)
        if df is not None:
            all_data.append(df)
    
    if not all_data:
        return None
    
    combined_data = pd.concat(all_data, ignore_index=True)
    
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
    
    return combined_data


def create_boxplots_flipped_for_device(device, combined_data):
    """Create flipped boxplot grid (resources as rows, stages as columns) for a single device."""
    
    # Determine resources to plot
    is_server = device == "server"
    resources_to_plot = [res for res in resources if res != 'battery'] if is_server else resources
    
    # Get unique papers and colors
    unique_papers = sorted(combined_data['paper'].unique())
    color_palette = colors_10[:len(unique_papers)]
    paper_colors = {paper: color for paper, color in zip(unique_papers, color_palette)}
    
    # First pass: combine all FE1 and FE2 columns for all resources
    for resource in resources_to_plot:
        fe1_col = f"feature extraction 1 {resource}"
        fe2_col = f"feature extraction 2 {resource}"
        combined_col = f"feature extraction {resource}"
        
        if fe1_col in combined_data.columns and fe2_col in combined_data.columns:
            if resource in ['time', 'energy', 'battery']:
                fe1_vals = pd.to_numeric(combined_data[fe1_col], errors='coerce')
                fe2_vals = pd.to_numeric(combined_data[fe2_col], errors='coerce')
                combined_data[combined_col] = fe1_vals.fillna(0) + fe2_vals.fillna(0)
                combined_data[combined_col] = combined_data[combined_col].where((fe1_vals.notna()) | (fe2_vals.notna()), np.nan)
            else:
                combined_data[combined_col] = combined_data[[fe1_col, fe2_col]].max(axis=1)
        elif fe1_col in combined_data.columns:
            combined_data[combined_col] = combined_data[fe1_col]
        elif fe2_col in combined_data.columns:
            combined_data[combined_col] = combined_data[fe2_col]
    
    # Create grid (flipped: rows=resources, columns=stages)
    num_resources = len(resources_to_plot)
    num_stages = len(stages)
    fig, axes = plt.subplots(num_resources, num_stages, figsize=(5 * num_stages, 4 * num_resources), sharex=False)
    
    # Main loop: iterate resources as rows, stages as columns
    for i, resource in enumerate(resources_to_plot):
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
        
        for j, stage_col in enumerate(stage_columns):
            ax = axes[i, j]
            
            # Prepare data for box plot
            plot_data = []
            for paper in unique_papers:
                paper_data = combined_data[combined_data['paper'] == paper]
                
                if stage_col in paper_data.columns:
                    values = pd.to_numeric(paper_data[stage_col], errors='coerce').values
                    non_nan_values = values[~pd.isna(values)]
                    
                    if len(non_nan_values) > 0:
                        # Replace zeros with NaN
                        non_nan_values = non_nan_values.astype(float)
                        non_nan_values[non_nan_values == 0] = np.nan
                        # Remove NaNs again
                        final_values = non_nan_values[~pd.isna(non_nan_values)]
                        if len(final_values) > 0:
                            plot_data.append(final_values)
                        else:
                            plot_data.append([0])
                    else:
                        plot_data.append([0])
                else:
                    plot_data.append([0])
            
            if not plot_data or all(len(d) == 1 and d[0] == 0 for d in plot_data):
                # All papers have no data for this stage
                ax.text(0.5, 0.5, 'No Data', ha='center', va='center', transform=ax.transAxes)
            else:
                # Create horizontal box plot
                bp = ax.boxplot(plot_data, vert=False, patch_artist=True, whis=[0, 100],
                               whiskerprops=dict(linewidth=2))
                
                # Color the boxes
                for patch, paper in zip(bp['boxes'], unique_papers):
                    patch.set_facecolor(paper_colors[paper])
                
                # Set log scale for x-axis
                ax.set_xscale('log')
            
            # Format axes
            ax.set_yticklabels([])
            
            # Set labels
            if j == 0:
                resource_units = {
                    'time': 'Time (s)', 'cpu': 'CPU (%)', 'memory': 'Memory (MB)',
                    'battery': 'Battery (%)', 'temperature': 'Temperature (°C)',
                    'energy': 'Energy (J)'
                }
                label = resource_units.get(resource, resource.capitalize())
                ax.set_ylabel(label, fontweight='bold')
            
            if i == 0:
                stage_name = ' '.join(stage_col.split(' ')[:-1]).capitalize()
                stage_name = stage_name.replace(' 1', '').replace(' 2', '')
                stage_name = stage_name.replace('extraction', 'Extraction').replace('saving', 'Saving')
                ax.set_title(stage_name, fontsize=25, fontweight='bold')
    
    # Add legend
    handles = [plt.Line2D([0], [0], color=color, lw=8) for color in paper_colors.values()]
    fig.legend(handles, paper_colors.keys(), loc='lower center', ncol=5, frameon=False, fontsize=25)
    
    # Save
    plt.tight_layout(rect=[0, 0.08, 1, 0.95])
    plt.subplots_adjust(hspace=0.3, wspace=0.005, bottom=0.12)
    output_file = os.path.join(output_dir, f"boxplot_grid_flipped_{device}.png")
    plt.savefig(output_file, dpi=300)
    plt.close()
    
    print(f"  Saved: boxplot_grid_flipped_{device}.png")


# Main execution
if __name__ == "__main__":
    print("Finding output.csv files...")
    device_files = find_all_output_csv_files(base_directory)
    
    for device, files in device_files.items():
        if not files:
            continue
        
        print(f"\nProcessing {device}...")
        combined_data = combine_data_per_device(files)
        
        if combined_data is not None:
            create_boxplots_flipped_for_device(device, combined_data)
        else:
            print(f"  No data found for {device}")
    
    print("\nDone!")
