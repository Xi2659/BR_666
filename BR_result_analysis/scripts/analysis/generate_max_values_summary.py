import os
import pandas as pd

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

def extract_max_values(file_path):
    """Extract the maximum values for each column in the given CSV file."""
    try:
        df = pd.read_csv(file_path)

        # Define the known stages and resources
        stages = ["decompilation", "feature extraction 1", "feature extraction 2", "feature saving", "testing"]
        resources = ["time", "battery", "memory", "energy", "disk", "cpu", "temperature"]

        # Normalize column names to ensure consistency without losing specificity
        def normalize_column_name(col):
            col = col.lower()
            # Only replace "feature extraction" if it's not already followed by a number
            if "feature extraction" in col and "feature extraction 1" not in col and "feature extraction 2" not in col:
                col = col.replace("feature extraction", "feature extraction 1")
            for stage in stages:
                if stage in col:
                    for resource in resources:
                        if resource in col:
                            return f"{stage} {resource}"  # Standardized format
            return col  # Return original column name if no match found

        # Apply normalization to column names
        df.columns = [normalize_column_name(col) for col in df.columns]

        max_values = df.max(numeric_only=True)  # Only consider numeric columns
        return max_values
    except Exception as e:
        print(f"Error reading {file_path}: {e}")
        return None

def create_summary_csv(output_files, summary_file):
    """Create a summary CSV with maximum values for each paper."""
    summary_data = []

    for file_path in output_files:
        # Extract the paper name as the folder immediately after the base folder
        base_folder = "papers"
        parts = file_path.split(os.sep)
        if base_folder in parts:
            paper_name = parts[parts.index(base_folder) + 1]  # Get the folder after 'papers'
        else:
            paper_name = "unknown"  # Default if base folder is not found

        max_values = extract_max_values(file_path)
        if max_values is not None:
            max_values = max_values.to_dict()  # Convert to dictionary for easier handling
            max_values["paper name"] = paper_name
            summary_data.append(max_values)

    # Create a DataFrame from the summary data
    summary_df = pd.DataFrame(summary_data)
    summary_df.set_index("paper name", inplace=True)

    # Write the summary DataFrame to a CSV file
    summary_df.to_csv(summary_file)
    print(f"Summary CSV created at: {summary_file}")

def create_summary_csv_per_device(output_files, base_output_dir):
    """Create separate summary CSVs for each device."""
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

    # Group files by checking if specific subdirectories exist in the file path
    for file_path in output_files:
        for device in device_files.keys():
            if device.replace("_", "/") in file_path:
                device_files[device].append(file_path)

    # Process each device separately
    for device, files in device_files.items():
        if files:  # Only create a summary if there are files for the device
            summary_file = os.path.join(base_output_dir, f"max_values_summary_{device}.csv")
            create_summary_csv(files, summary_file)

if __name__ == "__main__":
    base_directory = "papers"  # Change this to the directory containing paper folders
    base_output_dir = "scripts/analysis/output_summaries"  # Directory to store the output CSVs

    # Ensure the output directory exists
    os.makedirs(base_output_dir, exist_ok=True)

    # Find all output.csv files in server folders
    output_csv_files = find_all_output_csv_files(base_directory)

    # Create separate summary CSVs for each device
    create_summary_csv_per_device(output_csv_files, base_output_dir)