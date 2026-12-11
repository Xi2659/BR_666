import os
import pandas as pd

def load_summary_csvs(base_dir, resource, device):
    """Load the min and max summary CSVs for a specific resource and device."""
    min_file = os.path.join(base_dir, f"min_values_summary_{device}.csv")
    max_file = os.path.join(base_dir, f"max_values_summary_{device}.csv")

    if not os.path.exists(min_file) or not os.path.exists(max_file):
        print(f"Warning: Missing summary files for {device}. Skipping...")
        return None, None

    min_df = pd.read_csv(min_file)
    max_df = pd.read_csv(max_file)

    return min_df, max_df

def generate_resource_csvs(output_dir, base_dir, resources, devices, stages):
    """Generate CSVs for each resource with rows as papers and columns as stages with devices."""
    for resource in resources:
        resource_dir = os.path.join(output_dir, f"{resource}")
        os.makedirs(resource_dir, exist_ok=True)
        for device_group in ["4gb", "6gb", "8gb", "12gb"]:
            # Initialize the result DataFrame for the resource and device group
            combined_result = pd.DataFrame()
            for stage in stages:
                for device in devices:
                    if device_group in device:
                        min_df, max_df = load_summary_csvs(base_dir, resource, device)
                        if min_df is None or max_df is None:
                            continue

                        if "paper name" not in combined_result:
                            # Use server file to decide the paper name column
                            server_min_df, server_max_df = load_summary_csvs(base_dir, resource, "server")
                            if server_min_df is not None:
                                combined_result["paper name"] = server_min_df["paper name"].reset_index(drop=True)
                            else:
                                print(f"Warning: Server file missing for {resource}. Cannot populate paper names.")

                        min_col = next((col for col in min_df.columns if stage.lower() in col.lower() and resource.lower() in col.lower()), None)
                        max_col = next((col for col in max_df.columns if stage.lower() in col.lower() and resource.lower() in col.lower()), None)

                        if min_col and max_col:
                            combined_result = combined_result.merge(
                                pd.DataFrame({
                                    "paper name": min_df["paper name"],
                                    f"{stage}_{device}_range": min_df[min_col].astype(str) + " - " + max_df[max_col].astype(str)
                                }),
                                on="paper name",
                                how="outer"
                            )

                        # Add server values only once after processing apk and termux devices
                        if device.startswith("apk") or device.startswith("termux"):
                            server_min_col = next((col for col in server_min_df.columns if stage.lower() in col.lower() and resource.lower() in col.lower()), None)
                            server_max_col = next((col for col in server_max_df.columns if stage.lower() in col.lower() and resource.lower() in col.lower()), None)

                            if server_min_col and server_max_col:
                                server_range_col = f"{stage}_server_range"
                                if server_range_col not in combined_result.columns:
                                    combined_result = combined_result.merge(
                                        pd.DataFrame({
                                            "paper name": server_min_df["paper name"],
                                            server_range_col: server_min_df[server_min_col].astype(str) + " - " + server_max_df[server_max_col].astype(str)
                                        }),
                                        on="paper name",
                                        how="outer"
                                    )
                            else:
                                print(f"Warning: Missing server columns for {stage} {resource}. Skipping...")
                        else:
                            print(f"Warning: Missing columns for {stage} {resource} in {device}. Skipping...")

            # Save the combined result to a CSV file for the resource and device group
            output_file = os.path.join(resource_dir, f"{resource}_{device_group}.csv")
            combined_result.to_csv(output_file, index=False)
            print(f"Generated: {output_file}")

if __name__ == "__main__":
    base_dir = "scripts/analysis/output_summaries"  # Directory containing summary CSVs
    output_dir = "scripts/analysis/output_resources"  # Directory to store the resource CSVs

    resources = ["time", "battery", "memory", "energy", "disk", "cpu", "temperature"]
    devices = ["apk_4gb", "apk_6gb", "apk_8gb", "apk_12gb", "server", "termux_4gb", "termux_6gb", "termux_8gb", "termux_12gb"]
    stages = ["decompilation", "feature extraction 1", "feature extraction 2", "feature saving", "testing"]

    generate_resource_csvs(output_dir, base_dir, resources, devices, stages)