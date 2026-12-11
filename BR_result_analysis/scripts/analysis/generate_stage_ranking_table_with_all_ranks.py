import pandas as pd
import os

def create_stage_ranking_table_with_all_ranks(input_csv, output_csv):
    """
    Create a table where each column is a stage (Decompilation, Feature Extraction, Feature Saving, Testing),
    each row is a paper, and each cell contains all resources and their ranks for that paper in the stage.
    """
    # Check if the input CSV exists
    if not os.path.exists(input_csv):
        print(f"Error: Input CSV file '{input_csv}' does not exist.")
        return

    # Read the max_values_summary.csv
    try:
        df = pd.read_csv(input_csv)
        df.columns = df.columns.str.strip().str.lower()  # Normalize column names to lowercase
        if "paper name" not in df.columns:
            raise ValueError("'Paper Name' column not found in the input CSV.")
        df.set_index("paper name", inplace=True)
    except Exception as e:
        print(f"Error reading input CSV: {e}")
        return

    # Define the stages and their corresponding columns
    stages = {
        "Decompilation": [
            "decompilation time (s)", "decompilation memory (mb)", "decompilation energy (j)", "decompilation max cpu usage (%)"
        ],
        "Feature Extraction": [
            "feature extraction 1 time (s)", "feature extraction 1 memory (mb)", "feature extraction 1 energy (j)", "feature extraction 1 max cpu usage (%)", "feature extraction 2 time (s)", "feature extraction 2 memory (mb)", "feature extraction 2 energy (j)", "feature extraction 2 max cpu usage (%)"
        ],
        "Feature Saving": [
            "feature saving time (s)", "feature saving memory (mb)", "feature saving energy (j)"
        ],
        "Testing": [
            "testing time (s)", "testing memory (mb)", "testing energy (j)", "testing max cpu usage (%)"
        ]
    }

    # Initialize the result DataFrame
    result = pd.DataFrame(index=df.index, columns=stages.keys())

    # Process each stage
    for stage, columns in stages.items():
        for paper in df.index:
            resource_ranks = []

            # Check all columns for the stage and collect ranks and values
            resource_rank_map = {}
            for col in columns:
                if col in df.columns:
                    # Rank the paper for this resource
                    ranked = df[col].rank(ascending=False, method="min")
                    rank = ranked[paper]
                    value = df.at[paper, col]
                    resource_rank_map[col] = (rank, value)

            # Sort resources by rank
            sorted_resources = sorted(resource_rank_map.items(), key=lambda x: x[1][0])

            # Format the sorted resources with their ranks and values
            for resource, (rank, value) in sorted_resources:
                resource_ranks.append(f"{resource}: Rank {rank}, Value {value}")

            # Fill the cell with all resources, their ranks, and values, sorted by rank
            if resource_ranks:
                result.at[paper, stage] = ", ".join(resource_ranks)

    # Save the result to a new CSV
    try:
        result.to_csv(output_csv)
        print(f"Stage ranking table with all ranks created at: {output_csv}")
    except Exception as e:
        print(f"Error writing output CSV: {e}")

def find_all_output_csv_files(base_dir):
    """Recursively find all output.csv files in specific subdirectories."""
    output_files = []
    for root, dirs, files in os.walk(base_dir):
        for sub_dir in ["apk/4gb", "apk/6gb", "apk/8gb", "apk/12gb", "server", "termux/4gb", "termux/6gb", "termux/8gb", "termux/12gb"]:
            target_dir = os.path.join(root, sub_dir)
            if os.path.exists(target_dir):
                for file in os.listdir(target_dir):
                    if file.lower() == "output.csv":  # Ignore case when matching file name
                        output_files.append(os.path.join(target_dir, file))
    return output_files

def create_stage_ranking_with_all_ranks_csv_per_device(output_summaries_dir, base_output_dir):
    """Create separate stage ranking CSVs with all ranks for each device."""
    device_files = {
        "apk_4gb": "max_values_summary_apk_4gb.csv",
        "apk_6gb": "max_values_summary_apk_6gb.csv",
        "apk_8gb": "max_values_summary_apk_8gb.csv",
        "apk_12gb": "max_values_summary_apk_12gb.csv",
        "server": "max_values_summary_server.csv",
        "termux_4gb": "max_values_summary_termux_4gb.csv",
        "termux_6gb": "max_values_summary_termux_6gb.csv",
        "termux_8gb": "max_values_summary_termux_8gb.csv",
        "termux_12gb": "max_values_summary_termux_12gb.csv"
    }

    # Process each device separately
    for device, file_name in device_files.items():
        input_file = os.path.join(output_summaries_dir, file_name)
        if not os.path.exists(input_file):
            print(f"Warning: File not found for device '{device}': {input_file}")
            continue

        output_file = os.path.join(base_output_dir, f"stage_ranking_table_with_all_ranks_{device}.csv")
        try:
            create_stage_ranking_table_with_all_ranks(input_file, output_file)
            print(f"Stage ranking table with all ranks created for device '{device}' at: {output_file}")
        except Exception as e:
            print(f"Error processing device '{device}': {e}")

if __name__ == "__main__":
    output_summaries_dir = "scripts/analysis/output_summaries"  # Corrected directory containing max_values_summary.csv files
    base_output_dir = "scripts/analysis/output_stage_rankings_with_all_ranks"  # Directory to store the output CSVs

    # Ensure the output directory exists
    os.makedirs(base_output_dir, exist_ok=True)

    # Create separate stage ranking CSVs with all ranks for each device
    create_stage_ranking_with_all_ranks_csv_per_device(output_summaries_dir, base_output_dir)