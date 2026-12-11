import pandas as pd
import matplotlib.pyplot as plt
import os
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
import seaborn as sns

# Load data
data_path = os.path.join(PROJECT_ROOT, 'scripts', 'stability_scripts', 'master_cv.csv')
df = pd.read_csv(data_path)
df.columns = df.columns.str.lower()

# Resources to plot
resources = ["time", "cpu", "memory", "disk", "battery", "energy", "temperature"]

stages = ['decompilation', 'feature_extraction']
# The row that contains CI-Upper (you used last row)
ci_row = df.index[-1]

# Extract paper names from column names
paper_names = {col: col.split('_')[0] for col in df.columns}

# Output directory
output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'stability_scripts', 'resource_plots_colored')
os.makedirs(output_dir, exist_ok=True)

# Prepare figure
plt.figure(figsize=(30, 5))   # Wide figure for 7 plots
filtered_df = df[[col for col in df.columns if any(stage in col for stage in stages)]]

# Assign pastel colors based on paper names
unique_papers = list(set(paper_names.values()))
color_palette = sns.color_palette("pastel", len(unique_papers))
paper_colors = {paper: color for paper, color in zip(unique_papers, color_palette)}

for i, resource in enumerate(resources, 1):
    # Extract columns containing the resource name
    cols = [col for col in filtered_df.columns if resource in col]

    if not cols:
        print(f"No columns found for: {resource}")
        continue

    # Extract CI upper values and sort by y-axis value in increasing order
    ci_values = df.loc[ci_row, cols].sort_values(ascending=True)

    # Assign colors to bars based on paper names
    bar_colors = [paper_colors[paper_names[col]] for col in cols]

    # Subplot for this resource
    plt.subplot(1, 7, i)
    ci_values.plot(kind='bar', color=bar_colors)
    
    plt.title(resource.capitalize())
    plt.ylim(0, 1)   # Remove if these values aren't normalized
    plt.xticks([], [])   # Remove x-axis labels
    plt.tight_layout()

# Show all subplots together
plt.show()

# Save combined plot
plot_path = os.path.join(output_dir, "ci_upper_colored_by_paper_pastel.png")
plt.savefig(plot_path)
plt.close()
