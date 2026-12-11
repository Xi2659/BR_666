import os
import pandas as pd

def load_summary_csvs(base_dir, resource, device):
    """Load the max summary CSVs for a specific resource and device."""
    max_file = os.path.join(base_dir, f"max_values_summary_{device}.csv")

    if not os.path.exists(max_file):
        print(f"Warning: Missing summary file for {device}. Skipping...")
        return None

    max_df = pd.read_csv(max_file)

    return max_df

def generate_resource_csvs_max(output_dir, base_dir, resources, devices, stages):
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
                        max_df = load_summary_csvs(base_dir, resource, device)
                        if max_df is None:
                            continue

                        if "paper name" not in combined_result:
                            # Use server file to decide the paper name column
                            server_max_df = load_summary_csvs(base_dir, resource, "server")
                            if server_max_df is not None:
                                combined_result["paper name"] = server_max_df["paper name"].reset_index(drop=True)
                            else:
                                print(f"Warning: Server file missing for {resource}. Cannot populate paper names.")

                        max_col = next((col for col in max_df.columns if stage.lower() in col.lower() and resource.lower() in col.lower()), None)

                        if max_col:
                            combined_result = combined_result.merge(
                                pd.DataFrame({
                                    "paper name": max_df["paper name"],
                                    f"{stage}_{device}_max": max_df[max_col].astype(str)
                                }),
                                on="paper name",
                                how="outer"
                            )

                        # Add server values only once after processing apk and termux devices
                        if device.startswith("apk") or device.startswith("termux"):
                            server_max_col = next((col for col in server_max_df.columns if stage.lower() in col.lower() and resource.lower() in col.lower()), None)

                            if server_max_col:
                                server_max_col_name = f"{stage}_server_max"
                                if server_max_col_name not in combined_result.columns:
                                    combined_result = combined_result.merge(
                                        pd.DataFrame({
                                            "paper name": server_max_df["paper name"],
                                            server_max_col_name: server_max_df[server_max_col].astype(str)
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
    output_dir = "scripts/analysis/output_resources_max"  # Directory to store the resource CSVs

    resources = ["time", "battery", "memory", "energy", "disk", "cpu", "temperature"]
    devices = ["apk_4gb", "apk_6gb", "apk_8gb", "apk_12gb", "server", "termux_4gb", "termux_6gb", "termux_8gb", "termux_12gb"]
    stages = ["decompilation", "feature extraction 1", "feature extraction 2", "feature saving", "testing"]

    generate_resource_csvs_max(output_dir, base_dir, resources, devices, stages)