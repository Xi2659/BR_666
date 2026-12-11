import pandas as pd
import os
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

# Define device types and their paths
device_specs = [
    ('apk', '4gb', 'apk_4gb'),
    ('apk', '6gb', 'apk_6gb'),
    ('apk', '8gb', 'apk_8gb'),
    ('apk', '12gb', 'apk_12gb'),
    ('termux', '4gb', 'termux_4gb'),
    ('termux', '6gb', 'termux_6gb'),
    ('termux', '8gb', 'termux_8gb'),
    ('termux', '12gb', 'termux_12gb'),
    ('server', None, 'server'),
]

# Path to papers folder
papers_folder = os.path.join(PROJECT_ROOT, 'papers')
output_dir = os.path.join(PROJECT_ROOT, 'scripts', 'comparison')
os.makedirs(output_dir, exist_ok=True)

# Find all paper folders
paper_folders = [d for d in os.listdir(papers_folder) 
                 if os.path.isdir(os.path.join(papers_folder, d)) 
                 and d not in ['graphs']]

print(f"Found {len(paper_folders)} paper folders: {paper_folders}")

# Dictionary to store all data: {(paper, stage, apkname): {device: memory_value}}
all_rows = {}

# Iterate over each paper folder
for paper in paper_folders:
    print(f"\nProcessing paper: {paper}")
    
    for device_type, device_size, device_label in device_specs:
        # Construct the path based on device type
        if device_size is not None:
            device_path = os.path.join(papers_folder, paper, device_type, device_size)
        else:
            device_path = os.path.join(papers_folder, paper, device_type)
        
        output_csv = os.path.join(device_path, "output.csv")
        
        if os.path.exists(output_csv):
            print(f"  Reading: {output_csv}")
            df = pd.read_csv(output_csv)
            
            # Extract memory columns (looking for columns with 'memory' in the name)
            memory_cols = [col for col in df.columns if 'memory' in col.lower()]
            
            # For each row in the dataframe (each APK)
            for idx, row_data in df.iterrows():
                # Assuming there's an APK name column or we use the index
                # Check for APK name column (case-insensitive)
                apk_name = None
                for col in df.columns:
                    if col.lower() in ['apk name', 'apk', 'name']:
                        apk_name = row_data[col]
                        break
                if apk_name is None:
                    apk_name = f"apk_{idx}"
                
                # Remove .apk extension if present
                if isinstance(apk_name, str) and apk_name.lower().endswith('.apk'):
                    apk_name = apk_name[:-4]
                
                # For each memory column (each stage)
                for mem_col in memory_cols:
                    # Create row identifier: paper_stage_apkname
                    row_id = f"{paper}_{mem_col}_{apk_name}"
                    
                    # Initialize if not exists
                    if row_id not in all_rows:
                        all_rows[row_id] = {}
                    
                    # Store the value for this device
                    all_rows[row_id][device_label] = row_data[mem_col]
        else:
            print(f"  Not found: {output_csv}")

print(f"\nFound {len(all_rows)} unique paper_stage_apkname combinations")

# Define device labels in order
devices = ['apk_4gb', 'apk_6gb', 'apk_8gb', 'apk_12gb', 'termux_4gb', 'termux_6gb', 'termux_8gb', 'termux_12gb', 'server']

# Create output dataframe with rows as paper_stage_apkname and columns as devices
output_data = []
for row_id in sorted(all_rows.keys()):
    row_dict = {'paper_stage_apkname': row_id}
    for device in devices:
        row_dict[device] = all_rows[row_id].get(device, None)
    output_data.append(row_dict)

# Create dataframe from output data
output_df = pd.DataFrame(output_data)

# Save to CSV
output_file = os.path.join(output_dir, "memory_across_devices.csv")
output_df.to_csv(output_file, index=False)
print(f"\nOutput saved to: {output_file}")
print(f"Shape: {output_df.shape}")
print("\nFirst few rows:")
print(output_df.head())
