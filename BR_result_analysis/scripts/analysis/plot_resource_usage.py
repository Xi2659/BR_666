import pandas as pd
import matplotlib.pyplot as plt
import os
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
import glob



plt.rcParams.update({

    # -------------------------
    # Font
    # -------------------------
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans"],  # or: Arial, Helvetica, Liberation Sans
    "font.size": 14,   
    "font.weight": "bold",      # base font size
    "axes.titlesize": 14,     # title font
    "axes.labelsize": 14,     # axis label font
    "legend.fontsize": 11,
    "xtick.labelsize": 11,
    "ytick.labelsize": 14,
    "axes.labelweight": "bold",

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
output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'analysis', 'plots')
os.makedirs(output_dir, exist_ok=True)

# Define the stages and resources to plot
stages = ['decompilation', 'feature extraction 1', 'feature extraction 2', 'feature saving', 'testing']
resources = ['time', 'cpu', 'memory', 'disk', 'battery', 'temperature', 'energy']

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

for resource in resources:
    # Create a subfolder for the resource
    resource_output_dir = os.path.join(output_dir, resource)
    os.makedirs(resource_output_dir, exist_ok=True)

    for csv_file in csv_files:
        # Read the CSV file
        data = pd.read_csv(csv_file)

        # Replace paper names with their real names in the DataFrame
        data['paper name'] = data['paper name'].apply(lambda x: paper_real_names.get(x, x))

        # Extract relevant columns for the selected resource
        columns_to_plot = [f"{stage} {resource}" for stage in stages]
        existing_columns = [col for col in columns_to_plot if col in data.columns]

        if not existing_columns:
            print(f"No columns found for resource '{resource}' in file {csv_file}. Skipping.")
            continue

        data_to_plot = data[['paper name'] + existing_columns]

        # Normalize values to percentages
        # for col in existing_columns:
        #     max_value = data_to_plot[col].max()
        #     if max_value > 0:
        #         data_to_plot[col] = (data_to_plot[col] / max_value) * 100

        # Set the paper name as the index for plotting
        data_to_plot.set_index('paper name', inplace=True)

        # Assign colors to papers
        unique_papers = data_to_plot.index.unique()
        color_palette = colors_10[:len(unique_papers)]
        paper_colors = {paper: color for paper, color in zip(unique_papers, color_palette)}

        # Create subplots for each stage
        num_stages = len(existing_columns)
        fig, axes = plt.subplots(1, num_stages, figsize=(5 * num_stages, len(data_to_plot) * 0.5), sharey=True)
        plt.subplots_adjust(wspace=0.9, bottom=0.3)

        for i, (stage, ax) in enumerate(zip(existing_columns, axes)):
            bar_colors = [paper_colors[paper] for paper in data_to_plot.index]
            ax.barh(data_to_plot.index, data_to_plot[stage], color=bar_colors)

            # Update the title to show only the stage name
            stage_name = ' '.join(stage.split(' ')[0:-1]).capitalize()
            ax.set_title(stage_name, fontsize=14, fontweight='bold')

        # for bar in ax.patches:
        #     plt.plot(
        #         [bar.get_x() + bar.get_width() / 2, bar.get_x() + bar.get_width() / 2],  # X-coordinates (vertical line)
        #         [bar.get_height() - 0.02, bar.get_height() + 0.02],  # Y-coordinates (small vertical range around the bar top)
        #         color='black',  # Line color
        #         linewidth=1  # Line width
        #     )
        # Add a legend
        handles = [plt.Line2D([0], [0], color=color, lw=8) for color in paper_colors.values()]
        labels = paper_colors.keys()
        # fig.legend(handles, labels, loc='lower center', ncol=len(labels), frameon=False, fontsize=14)

        # Adjust layout
        plt.tight_layout(rect=[0, 0.1, 1, 1])

        # Save the plot
        file_name = os.path.basename(csv_file).replace(".csv", f"_{resource}_percent_subplots_colored.png")
        output_file = os.path.join(resource_output_dir, file_name)
        plt.savefig(output_file)
        plt.close()

        print(f"Plot saved to {output_file}")


output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'analysis', 'plots_log_scaled')
os.makedirs(output_dir, exist_ok=True)
# Path to the folder for logarithmic scaled plots
log_output_dir = os.path.join(output_dir, "log_scaled")
os.makedirs(log_output_dir, exist_ok=True)

for resource in resources:
    # Create a subfolder for the resource in the log-scaled directory
    log_resource_output_dir = os.path.join(log_output_dir, resource)
    os.makedirs(log_resource_output_dir, exist_ok=True)

    for csv_file in csv_files:
        # Read the CSV file
        data = pd.read_csv(csv_file)

        # Replace paper names with their real names in the DataFrame
        data['paper name'] = data['paper name'].apply(lambda x: paper_real_names.get(x, x))

        # Extract relevant columns for the selected resource
        columns_to_plot = [f"{stage} {resource}" for stage in stages]
        existing_columns = [col for col in columns_to_plot if col in data.columns]

        if not existing_columns:
            print(f"No columns found for resource '{resource}' in file {csv_file}. Skipping.")
            continue

        data_to_plot = data[['paper name'] + existing_columns]

        # Set the paper name as the index for plotting
        data_to_plot.set_index('paper name', inplace=True)

        # Assign colors to papers
        unique_papers = data_to_plot.index.unique()
        color_palette = colors_10[:len(unique_papers)]
        paper_colors = {paper: color for paper, color in zip(unique_papers, color_palette)}

        # Create subplots for each stage
        num_stages = len(existing_columns)
        fig, axes = plt.subplots(1, num_stages, figsize=(5 * num_stages, len(data_to_plot) * 0.5), sharey=True)
        plt.subplots_adjust(wspace=0.9, bottom=0.3)

        for i, (stage, ax) in enumerate(zip(existing_columns, axes)):
            bar_colors = [paper_colors[paper] for paper in data_to_plot.index]
            ax.barh(data_to_plot.index, data_to_plot[stage], color=bar_colors)

            # Update the title to show only the stage name
            stage_name = ' '.join(stage.split(' ')[0:-1]).capitalize()
            ax.set_title(stage_name, fontsize=14, fontweight='bold')

            # Set x-axis to logarithmic scale
            ax.set_xscale('log')

        # Add a legend
        handles = [plt.Line2D([0], [0], color=color, lw=8) for color in paper_colors.values()]
        labels = paper_colors.keys()
        # fig.legend(handles, labels, loc='lower center', ncol=len(labels), frameon=False, fontsize=14)

        # Adjust layout
        plt.tight_layout(rect=[0, 0.1, 1, 1])

        # Save the plot
        file_name = os.path.basename(csv_file).replace(".csv", f"_{resource}_log_scaled_subplots_colored.png")
        output_file = os.path.join(log_resource_output_dir, file_name)
        plt.savefig(output_file)
        plt.close()

        print(f"Log-scaled plot saved to {output_file}")
