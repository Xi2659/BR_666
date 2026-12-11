import pandas as pd
import matplotlib.pyplot as plt
import os
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

# Load the CSV files
data_path = os.path.join(PROJECT_ROOT, 'master_cv_with_ci.csv')
icc_data_path = os.path.join(PROJECT_ROOT, 'icc_fixed.csv')
df = pd.read_csv(data_path)
icc_df = pd.read_csv(icc_data_path)

# Define resources and their corresponding column keywords
resources = {
    "time": ["Time"],
    "cpu": ["CPU"],
    "memory": ["Memory"],
    "battery": ["Battery"],
    "energy": ["Energy"],
    "disk": ["Disk"],
    "temperature": ["Temperature"]
}

# Create output directory for plots
output_dir = os.path.join(PROJECT_ROOT, 'graphs', 'resource_plots_new')
os.makedirs(output_dir, exist_ok=True)

# Function to extract columns for a resource
def get_resource_columns(resource_keywords):
    return [col for col in df.columns if any(keyword in col for keyword in resource_keywords)]

# Function to plot metrics for a resource
def plot_resource_metrics(resource, columns):
    # Extract the last 5 rows (mean, median, 95th percentile, CI upper, CI lower)
    metrics = df.loc[df.index[-5:], columns]
    metric_labels = ["Mean", "Median", "95th Percentile", "CI Upper", "CI Lower"]

    # Sort columns by paper name
    sorted_columns = sorted(columns, key=lambda col: col.split("_")[0])

    # Create the plot
    plt.figure(figsize=(12, 8))
    for i, metric_label in enumerate(metric_labels):
        # Update x-axis labels with min and max values from icc_fixed.csv
        updated_columns = []
        for col in sorted_columns:
            if col in icc_df['metric'].values:
                min_val = icc_df.loc[icc_df['metric'] == col, 'min_value'].values[0]
                max_val = icc_df.loc[icc_df['metric'] == col, 'max_value'].values[0]
                updated_columns.append(f"{col} (min: {min_val}, max: {max_val})")
            else:
                updated_columns.append(col)  # Fallback to original column name if no match found
        plt.scatter(updated_columns, metrics.iloc[i], label=metric_label)

    plt.ylim(0, 1)
    plt.yticks([i * 0.1 for i in range(11)])
    plt.title(f"{resource.capitalize()} Resource Metrics")
    plt.xlabel("Columns")
    plt.ylabel("Values")
    plt.xticks(rotation=90)
    plt.legend(title="Metric")
    plt.grid(axis='both', which='major', linestyle='--', linewidth=0.5)
    plt.tight_layout()

    # Save the plot
    plot_path = os.path.join(output_dir, f"{resource}_metrics.png")
    plt.savefig(plot_path)
    plt.close()

# Generate plots for each resource
for resource, keywords in resources.items():
    resource_columns = get_resource_columns(keywords)
    if resource_columns:
        plot_resource_metrics(resource, resource_columns)

print("Plots generated successfully!")