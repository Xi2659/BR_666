import os
import pandas as pd
import numpy as np
from pathlib import Path

# Configuration
RESOURCES_ROOT = Path("resources")
STATS_OUTPUT_ROOT = Path("statistics")

# Devices and resources
DEVICE_MAP = {
    'APK_1': 'APK_4gb',
    'APK_2': 'APK_6gb',
    'APK_3': 'APK_8gb',
    'APK_4': 'APK_12gb',
    'Server': 'Server',
    'Termux_1': 'Termux_4gb',
    'Termux_2': 'Termux_6gb',
    'Termux_3': 'Termux_8gb',
    'Termux_4': 'Termux_12gb',
}

DEVICES = list(DEVICE_MAP.keys())
RESOURCES = ['time', 'memory', 'cpu', 'battery', 'energy', 'temperature', 'disk']

def calculate_statistics(values):
    """Calculate mean, median, 90th percentile, min, and max for values."""
    # Filter out NaN and None values
    valid_values = [v for v in values if pd.notna(v) and v is not None]
    
    if not valid_values:
        return {
            'min': np.nan,
            'mean': np.nan,
            'median': np.nan,
            '90th_percentile': np.nan,
            'max': np.nan,
            'count': 0
        }
    
    valid_values = np.array(valid_values, dtype=float)
    
    return {
        'min': np.min(valid_values),
        'mean': np.mean(valid_values),
        'median': np.median(valid_values),
        '90th_percentile': np.percentile(valid_values, 90),
        'max': np.max(valid_values),
        'count': len(valid_values)
    }

def process_device(device_name):
    """Process all resources for a device and create statistics CSV."""
    
    stats_data = {}
    
    # For each resource, read its CSV and extract statistics
    for resource in RESOURCES:
        csv_path = RESOURCES_ROOT / resource / f"{device_name}.csv"
        
        if not csv_path.exists():
            print(f"  Warning: {csv_path} not found, skipping")
            continue
        
        print(f"  Processing {resource}...")
        df = pd.read_csv(csv_path)
        
        # Get paper names from columns (all except first column)
        papers = [col for col in df.columns if col != 'APK_Hash_Stage']
        
        # For each paper, calculate statistics
        for paper in papers:
            if paper not in stats_data:
                stats_data[paper] = {}
            
            # Get all values for this paper
            values = df[paper].tolist()
            
            # Calculate statistics
            stats = calculate_statistics(values)
            
            # Store in the data structure
            stats_data[paper][f"{resource}_min"] = stats['min']
            stats_data[paper][f"{resource}_mean"] = stats['mean']
            stats_data[paper][f"{resource}_median"] = stats['median']
            stats_data[paper][f"{resource}_90th_percentile"] = stats['90th_percentile']
            stats_data[paper][f"{resource}_max"] = stats['max']
    
    # Create DataFrame from stats_data
    rows = []
    for paper in sorted(stats_data.keys()):
        row = {'Paper': paper}
        row.update(stats_data[paper])
        rows.append(row)
    
    df_stats = pd.DataFrame(rows)
    
    # Reorder columns: Paper, then for each resource: min, mean, median, 90th_percentile, max
    columns = ['Paper']
    for resource in RESOURCES:
        columns.append(f"{resource}_min")
        columns.append(f"{resource}_mean")
        columns.append(f"{resource}_median")
        columns.append(f"{resource}_90th_percentile")
        columns.append(f"{resource}_max")
    
    # Keep only columns that exist
    columns = [col for col in columns if col in df_stats.columns]
    df_stats = df_stats[columns]
    
    # Save to output
    os.makedirs(STATS_OUTPUT_ROOT, exist_ok=True)
    device_display_name = DEVICE_MAP[device_name]
    output_path = STATS_OUTPUT_ROOT / f"{device_display_name}_stats.csv"
    df_stats.to_csv(output_path, index=False)
    
    print(f"  Created: {output_path}")
    return output_path

# Process all devices
print("Generating statistics CSVs...\n")
for device in DEVICES:
    print(f"Processing device: {device}")
    process_device(device)

print(f"\n✓ Statistics CSVs created in {STATS_OUTPUT_ROOT}/")
