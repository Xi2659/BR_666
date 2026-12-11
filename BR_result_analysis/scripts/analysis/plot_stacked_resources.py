import pandas as pd
import matplotlib.pyplot as plt
import os
import glob
from matplotlib.ticker import FuncFormatter
import numpy as np


def format_trimmed_decimal(value):
    return f'{value:.2f}'.rstrip('0').rstrip('.')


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


# Path to the folders relative to this script, so the plot works in this workspace
script_dir = os.path.dirname(os.path.abspath(__file__))
input_folder = os.path.join(script_dir, "output_summaries")
output_dir = os.path.join(script_dir, "stacked_subplots_temp")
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

    # Create a figure for all resources and stages in this CSV
    num_resources = len(resources)
    is_server_csv = "server" in csv_file.lower()
    if is_server_csv:
        resources_to_plot = [res for res in resources if res != 'battery']  # Exclude battery for server CSVs
    else:
        resources_to_plot = resources

    num_resources = len(resources_to_plot)

    num_stages = len(stages)
    
    # First pass: determine actual columns that will be plotted
    max_columns = 0
    for resource in resources_to_plot:
        stage_columns = []
        for stage in stages:
            if stage == 'feature extraction':
                if f"feature extraction {resource}" in data.columns:
                    stage_columns.append(f"feature extraction {resource}")
                elif f"feature extraction 1 {resource}" in data.columns:
                    stage_columns.append(f"feature extraction 1 {resource}")
            else:
                col = f"{stage} {resource}"
                if col in data.columns:
                    stage_columns.append(col)
        max_columns = max(max_columns, len(stage_columns))
    
    # Create figure with actual number of columns needed
    fig, axes = plt.subplots(num_resources, max_columns, figsize=(5 * max_columns, 4 * num_resources), sharey='row')

    for i, resource in enumerate(resources_to_plot):
        # Combine FE1 and FE2 columns based on resource type
        fe1_col = f"feature extraction 1 {resource}"
        fe2_col = f"feature extraction 2 {resource}"
        combined_col = f"feature extraction {resource}"
        
        if fe1_col in data.columns and fe2_col in data.columns:
            # Convert to numeric to ensure proper arithmetic
            data[fe1_col] = pd.to_numeric(data[fe1_col], errors='coerce')
            data[fe2_col] = pd.to_numeric(data[fe2_col], errors='coerce')
            
            # For time, energy, battery: add FE1 + FE2
            if resource in ['time', 'energy', 'battery']:
                data[combined_col] = data[fe1_col] + data[fe2_col]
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

        for j, stage in enumerate(existing_columns):
            ax = axes[i, j] if num_resources > 1 and num_stages > 1 else axes[max(i, j)]
            bar_colors = [paper_colors[paper] for paper in data_to_plot.index]
            ax.barh(data_to_plot.index, data_to_plot[stage], color=bar_colors)
            ax.set_yticks([])
            
            # Use 2 decimal places for battery.
            if resource == 'battery':
                def format_decimal(x, pos):
                    return f'{x:.0f}' if float(x).is_integer() else format_trimmed_decimal(x)
                ax.xaxis.set_major_formatter(FuncFormatter(format_decimal))
            else:
                # Use K notation for thousands
                def format_k(x, pos):
                    if x >= 1000:
                        thousands = x / 1000
                        return f'{thousands:.0f}K' if thousands.is_integer() else f'{format_trimmed_decimal(thousands)}K'
                    return f'{x:.0f}' if x.is_integer() else format_trimmed_decimal(x)
                ax.xaxis.set_major_formatter(FuncFormatter(format_k))

            # Update the title and labels
            if i == 0:  # Add stage title only for the top row
                stage_name = ' '.join(stage.split(' ')[:-1]).capitalize()
                # Remove trailing "1" or "2" from feature extraction (if present)
                stage_name = stage_name.replace(' 1', '').replace(' 2', '')
                # Capitalize E in Extraction and S in Saving
                stage_name = stage_name.replace('extraction', 'Extraction').replace('saving', 'Saving')
                ax.set_title(stage_name)

            if j == 0:  # Add resource label only for the first column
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
                ax.set_ylabel(label)
                

    # Add a legend for the paper colors
    handles = [plt.Line2D([0], [0], color=color, lw=8) for color in paper_colors.values()]
    labels = paper_colors.keys()

    
    if(is_server_csv):
        fig.legend(handles, labels, loc='lower center', ncol=5, frameon=False, fontsize=25)  # Set 5 labels per line
    else:
        fig.legend(handles, labels, loc='lower center', ncol=5, frameon=False, fontsize=25)  # Set 5 labels per line
    # Adjust layout and reduce space between plot and legend
    plt.tight_layout(rect=[0, 0.05, 1, 0.95])
    plt.subplots_adjust(hspace=0.2, wspace=0.08)
    file_name = os.path.basename(csv_file).replace(".csv", "_resources_stages_grid_with_legend.png")
    output_file = os.path.join(output_dir, file_name)
    plt.savefig(output_file)
    plt.close()

    print(f"Plot saved to {output_file}")

