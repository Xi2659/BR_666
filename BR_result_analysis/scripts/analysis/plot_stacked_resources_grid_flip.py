import pandas as pd
import matplotlib.pyplot as plt
import os
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
import glob
from matplotlib.ticker import FuncFormatter
import numpy as np



plt.rcParams.update({

    # -------------------------
    # Font
    # -------------------------
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans"],  # or: Arial, Helvetica, Liberation Sans
    "font.size": 25,   
    "font.weight": "bold",      # base font size
    "axes.titlesize": 25,     # title font
    "axes.labelsize": 25,     # axis label font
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
    "savefig.dpi": 300,          # high-resolution export
    "savefig.bbox": "tight",
    "savefig.transparent": False,

    # -------------------------
    # PDF/PS output (important for research papers)
    # -------------------------
    "pdf.fonttype": 42,     # TrueType fonts — keeps text editable
    "ps.fonttype": 42,
})



# Path to the folder containing max_values_summary CSV files
input_folder = os.path.join(PROJECT_ROOT, 'scripts', 'analysis', 'output_summaries')
output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'analysis', 'stacked_subplots_grid_flip')
os.makedirs(output_dir, exist_ok=True)

# Define the stages and resources to plot
stages = ['decompilation', 'feature extraction', 'feature saving', 'testing']
resources = ['time', 'cpu', 'memory', 'battery', 'temperature', 'energy']

# Define colors and paper names
colors_10 = [
    "#A6CEE3",  # pastel sky blue
    "#C0C0C0",  # pastel orange
    "#A0522D",  # pastel green
    "#AAA662",  # pastel lavender
    "#FB9A99",  # pastel red
    "#DBB40C",  # pastel yellow
    "#FF796C",  # muted blue (non-pastel but works in print)
    "#D1B26F",  # muted green
    "#029386",  # muted red
    "#06C2AC",  # muted orange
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

# Process all max_values_summary_*.csv files in the folder
csv_files = glob.glob(os.path.join(input_folder, "max_values_summary_*.csv"))

# Iterate over each CSV file first
for csv_file in csv_files:
    # Read the CSV file
    data = pd.read_csv(csv_file)

    # Replace paper names with their real names in the DataFrame
    data['paper name'] = data['paper name'].apply(lambda x: paper_real_names.get(x, x))

    # Create a figure for all stages and resources in this CSV (flipped grid)
    num_resources = len(resources)
    is_server_csv = "server" in csv_file.lower()
    if is_server_csv:
        resources_to_plot = [res for res in resources if res != 'battery']  # Exclude battery for server CSVs
    else:
        resources_to_plot = resources

    num_resources = len(resources_to_plot)
    num_stages = len(stages)
    fig, axes = plt.subplots(num_stages, num_resources, figsize=(5 * num_resources, 4 * num_stages), sharex=False)
    # plt.subplots_adjust(hspace=0.3, wspace=0.3)  # Adjust spacing for flipped grid

    for j, resource in enumerate(resources_to_plot):
        # Combine FE1 and FE2 columns based on resource type
        fe1_col = f"feature extraction 1 {resource}"
        fe2_col = f"feature extraction 2 {resource}"
        combined_col = f"feature extraction {resource}"
        
        if fe1_col in data.columns and fe2_col in data.columns:
            # For time, energy, battery: add FE1 + FE2
            if resource in ['time', 'energy', 'battery']:
                data[combined_col] = pd.to_numeric(data[fe1_col], errors='coerce') + pd.to_numeric(data[fe2_col], errors='coerce')
            # For cpu, memory, temperature: take max(FE1, FE2)
            elif resource in ['cpu', 'memory', 'temperature']:
                data[combined_col] = data[[fe1_col, fe2_col]].max(axis=1)
            # For disk: take max(FE1, FE2)
            elif resource == 'disk':
                data[combined_col] = data[[fe1_col, fe2_col]].max(axis=1)
        
        # Extract relevant columns for the selected resource
        # Map stages to actual columns (handling FE1 and FE2 combination)
        stage_columns = []
        for stage in stages:
            if stage == 'feature extraction':
                # Look for the combined column we just created
                if f"feature extraction {resource}" in data.columns:
                    stage_columns.append(f"feature extraction {resource}")
                elif f"feature extraction 1 {resource}" in data.columns:
                    stage_columns.append(f"feature extraction 1 {resource}")
            else:
                col = f"{stage} {resource}"
                if col in data.columns:
                    stage_columns.append(col)
        
        existing_columns = stage_columns

        if not existing_columns:
            print(f"No columns found for resource '{resource}' in file {csv_file}. Skipping.")
            continue

        data_to_plot = data[['paper name'] + existing_columns].copy()
        
        # Convert all columns to numeric
        for col in existing_columns:
            data_to_plot[col] = pd.to_numeric(data_to_plot[col], errors='coerce')

        # Set the paper name as the index for plotting
        data_to_plot.set_index('paper name', inplace=True)

        # Assign colors to papers
        unique_papers = data_to_plot.index.unique()
        color_palette = colors_10[:len(unique_papers)]
        paper_colors = {paper: color for paper, color in zip(unique_papers, color_palette)}

        for i, stage in enumerate(existing_columns):
            if num_resources > 1:
                ax = axes[i, j]
            else:
                ax = axes[i]
            bar_colors = [paper_colors[paper] for paper in data_to_plot.index]
            ax.barh(data_to_plot.index, data_to_plot[stage], color=bar_colors)
            ax.set_yticks([])
            
            # Format x-axis using 2 decimal places for battery, K notation for others
            if resource == 'battery':
                # Use 2 decimal places for battery
                def format_decimal(x, pos):
                    return f'{x:.2f}'
                ax.xaxis.set_major_formatter(FuncFormatter(format_decimal))
            else:
                # Use K notation for thousands
                def format_k(x, pos):
                    if x >= 1000:
                        return f'{int(x/1000)}K'
                    return f'{int(x)}'
                ax.xaxis.set_major_formatter(FuncFormatter(format_k))
            
            # Update the title and labels
            if j == 0:  # Add stage title only for the first column
                stage_name = ' '.join(stage.split(' ')[:-1]).capitalize()
                # Remove trailing "1" or "2" from feature extraction (if present)
                stage_name = stage_name.replace(' 1', '').replace(' 2', '')
                # Capitalize E in Extraction and S in Saving
                stage_name = stage_name.replace('extraction', 'Extraction').replace('saving', 'Saving')
                ax.set_ylabel(stage_name, fontweight='bold')

            if i == 0:  # Add resource label only for the top row
                # Add units to resource labels
                resource_units = {
                    'time': 'Time (s)',
                    'cpu': 'CPU (%)',
                    'memory': 'Memory (MB)',
                    'battery': 'Battery (%)',
                    'temperature': 'Temperature (°C)',
                    'energy': 'Energy (J)',
                    'disk': 'Disk (MB)'
                }
                label = resource_units.get(resource, resource.capitalize())
                ax.set_title(label, fontsize=25, fontweight='bold')

            # Set x-ticks for each plot
            # ax.set_xticks(range(0, int(data_to_plot[stage].max()) + 1, max(1, int(data_to_plot[stage].max() // 5))))
            # ax.tick_params(axis='x', labelsize=12)

    # Add a legend for the paper colors
    handles = [plt.Line2D([0], [0], color=color, lw=8) for color in paper_colors.values()]
    labels = paper_colors.keys()
    fig.legend(handles, labels, loc='lower center', ncol=9, frameon=False, fontsize=25)  # Set 5 labels per line

    # Adjust layout and save the plot
    plt.tight_layout(rect=[0, 0.05, 1, 0.95])
    plt.subplots_adjust(hspace=0.3, wspace=0.01)  # Adjust spacing for flipped grid
    file_name = os.path.basename(csv_file).replace(".csv", "_flipped_resources_stages_grid.png")
    output_file = os.path.join(output_dir, file_name)
    plt.savefig(output_file)
    plt.close()

    print(f"Plot saved to {output_file}")

