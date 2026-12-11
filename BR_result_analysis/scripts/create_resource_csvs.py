#!/usr/bin/env python3
"""
Create resource-based CSV files organized by device.

Structure:
  resources/
  ├── time/
  │   ├── APK_1.csv
  │   ├── APK_2.csv
  │   ├── [...]
  │   └── Server.csv
  ├── memory/
  │   └── [same structure]
  └── [other resources...]

Each CSV has:
  - Rows: Stages (Decompilation, Feature Extraction 1, etc.)
  - Columns: Paper names (andmaldetect, dexray, etc.)
  - Values: Resource values from output.csv
"""

import os
import pandas as pd
import re
from pathlib import Path
from collections import defaultdict

# Configuration
PAPERS_ROOT = os.path.join(os.path.dirname(__file__), '..', 'papers')
OUTPUT_ROOT = os.path.join(os.path.dirname(__file__), '..', 'resources')

# Device mapping: (device_type, memory_size) -> device_name
DEVICE_MAPPING = {
    ('apk', '4gb'): 'APK_1',
    ('apk', '6gb'): 'APK_2',
    ('apk', '8gb'): 'APK_3',
    ('apk', '12gb'): 'APK_4',
    ('termux', '4gb'): 'Termux_1',
    ('termux', '6gb'): 'Termux_2',
    ('termux', '8gb'): 'Termux_3',
    ('termux', '12gb'): 'Termux_4',
    ('server', None): 'Server',
}

# Resources to extract: (resource_name, keywords to match)
RESOURCES = {
    'disk': ['disk usage', 'disk space'],
    'time': ['time', 'second', 's)'],
    'memory': ['memory', 'mem'],
    'cpu': ['cpu', 'processor'],
    'temperature': ['temperature', 'temp', '°c', '_c)'],
    'battery': ['battery', 'drain'],
    'energy': ['energy', '_j)', 'joule'],
}

# Stages to look for
STAGES = [
    'Decompilation',
    'Feature Extraction 1',
    'Feature Extraction 2',
    'Feature Saving',
    'Testing',
]

def find_paper_name(csv_path):
    """Extract paper name from CSV path.
    
    Path structure: papers/<paper>/<device>/<memory>/output.csv
    or: papers/<paper>/<device>/output.csv
    """
    parts = Path(csv_path).parts
    try:
        papers_idx = parts.index('papers')
        if papers_idx + 1 < len(parts):
            return parts[papers_idx + 1]
    except (ValueError, IndexError):
        pass
    return None

def extract_device_info(csv_path):
    """Extract device type and memory from path.
    
    Returns: (device_type, memory_size) where device_type is 'apk', 'termux', 'server'
    """
    parts = Path(csv_path).parts
    
    # Look for device type (apk, termux, server)
    device_type = None
    memory_size = None
    
    try:
        papers_idx = parts.index('papers')
        if papers_idx + 2 < len(parts):
            device_type = parts[papers_idx + 2].lower()
        if papers_idx + 3 < len(parts):
            potential_memory = parts[papers_idx + 3].lower()
            # Check if it looks like a memory size
            if any(m in potential_memory for m in ['4gb', '6gb', '8gb', '12gb']):
                memory_size = potential_memory
    except (ValueError, IndexError):
        pass
    
    return device_type, memory_size

def normalize_stage(stage_name):
    """Normalize stage names to match across different papers."""
    stage_lower = stage_name.lower()
    
    if 'decompil' in stage_lower:
        return 'Decompilation'
    elif 'feature' in stage_lower and '1' in stage_lower:
        return 'Feature Extraction 1'
    elif 'feature' in stage_lower and '2' in stage_lower:
        return 'Feature Extraction 2'
    elif 'feature' in stage_lower:
        if 'saving' in stage_lower or 'save' in stage_lower:
            return 'Feature Saving'
        else:
            return 'Feature Extraction 1'
    elif 'saving' in stage_lower or 'save' in stage_lower:
        return 'Feature Saving'
    elif 'test' in stage_lower:
        return 'Testing'
    elif 'data' in stage_lower and 'gen' in stage_lower:
        return 'Data Generation'
    elif 'image' in stage_lower and 'generat' in stage_lower:
        return 'Image Generation'
    elif 'image' in stage_lower and 'sav' in stage_lower:
        return 'Image Saving'
    elif 'call' in stage_lower:
        return 'Call Graph Extraction'
    
    return stage_name

def match_resource(column_name):
    """Determine which resource this column measures."""
    col_lower = column_name.lower()
    
    for resource, keywords in RESOURCES.items():
        if any(kw in col_lower for kw in keywords):
            return resource
    return None

def extract_stage_from_column(column_name):
    """Extract stage name from column name."""
    for stage in STAGES:
        if stage.lower() in column_name.lower():
            return normalize_stage(stage)
    return None

def find_output_csvs(root_path):
    """Find all output.csv files in papers directory (excluding reserve/archive folders)."""
    csv_files = []
    if not os.path.exists(root_path):
        print(f"Root path does not exist: {root_path}")
        return csv_files
    
    for dirpath, dirnames, filenames in os.walk(root_path):
        # Skip reserve and archive folders
        if 'reserve' in dirpath.lower() or 'archive' in dirpath.lower():
            continue
        
        if 'output.csv' in filenames:
            csv_files.append(os.path.join(dirpath, 'output.csv'))
    
    return csv_files

def process_csv(csv_path, paper_name, device_name):
    """
    Process a single output.csv and extract resource/stage data for all APKs.
    
    Returns: dict[apk_hash][resource][stage] = value
    """
    data = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: None)))
    
    try:
        df = pd.read_csv(csv_path)
    except Exception as e:
        print(f"Error reading {csv_path}: {e}")
        return data
    
    if len(df) == 0:
        return data
    
    # Get APK hash column (usually first column)
    apk_col = None
    for col in df.columns:
        if col.lower() in ('apk name', 'apk_name', 'hash', 'md5_hash', 'apk hash'):
            apk_col = col
            break
    if apk_col is None:
        apk_col = df.columns[0]
    
    # Process each row (each APK)
    for idx, row in df.iterrows():
        try:
            apk_hash = str(row[apk_col]).strip()
            # Remove .apk extension if present
            if apk_hash.lower().endswith('.apk'):
                apk_hash = apk_hash[:-4]
        except:
            apk_hash = f"row_{idx}"
        
        for col in df.columns:
            if col == apk_col:
                continue
            
            resource = match_resource(col)
            stage = extract_stage_from_column(col)
            
            if resource and stage:
                value = row[col]
                try:
                    value = float(value) if value is not None and str(value).strip() else None
                except (ValueError, TypeError):
                    value = None
                
                data[apk_hash][resource][stage] = value
    
    return data

def create_resource_csvs():
    """Main function to create all resource CSVs."""
    # Dictionary to store all data: data[device][resource][apk_hash][stage][paper] = value
    all_data = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: None)))))
    
    # Find and process all output.csv files
    csv_files = find_output_csvs(PAPERS_ROOT)
    print(f"Found {len(csv_files)} output.csv files")
    
    for csv_path in csv_files:
        # Get paper name
        paper_name = find_paper_name(csv_path)
        
        # Get device info
        device_type, memory_size = extract_device_info(csv_path)
        
        # Map to device name
        device_name = DEVICE_MAPPING.get((device_type, memory_size))
        
        if not paper_name or not device_name:
            # print(f"Skipping {csv_path}: paper={paper_name}, device=({device_type}, {memory_size})")
            continue
        
        # print(f"Processing: {paper_name} {device_name} from {csv_path}")
        
        # Process this CSV - returns data[apk_hash][resource][stage] = value
        apk_data = process_csv(csv_path, paper_name, device_name)
        
        # Merge into our main data structure
        for apk_hash, resource_data in apk_data.items():
            for resource, stage_data in resource_data.items():
                for stage, value in stage_data.items():
                    all_data[device_name][resource][apk_hash][stage][paper_name] = value
    
    # Create output CSVs
    os.makedirs(OUTPUT_ROOT, exist_ok=True)
    
    created_files = []
    
    # Get all unique papers and stages
    all_papers = set()
    all_stages = set()
    for device_dict in all_data.values():
        for resource_dict in device_dict.values():
            for apk_dict in resource_dict.values():
                for stage_dict in apk_dict.values():
                    all_papers.update(stage_dict.keys())
                    all_stages.update(apk_dict.keys())
    all_papers = sorted(list(all_papers))
    all_stages = sorted(list(all_stages))
    
    print(f"Found papers: {all_papers}")
    print(f"Found stages: {all_stages}")
    
    for device in sorted(DEVICE_MAPPING.values()):
        for resource in sorted(RESOURCES.keys()):
            if device in all_data and resource in all_data[device]:
                # Create resource folder
                resource_dir = os.path.join(OUTPUT_ROOT, resource)
                os.makedirs(resource_dir, exist_ok=True)
                
                # Prepare data for this CSV
                apk_data = all_data[device][resource]
                
                if apk_data:
                    # Get all unique APK hashes
                    all_apks = sorted(list(apk_data.keys()))
                    
                    # Create rows: one per apk_hash_stage combination
                    rows = []
                    for apk_hash in all_apks:
                        for stage in all_stages:
                            row = {'APK_Hash_Stage': f"{apk_hash}_{stage}"}
                            
                            # For each paper, get the value
                            for paper in all_papers:
                                value = apk_data[apk_hash].get(stage, {}).get(paper, None)
                                row[paper] = value
                            
                            rows.append(row)
                    
                    if rows:
                        df_output = pd.DataFrame(rows)
                        
                        # Save CSV
                        output_path = os.path.join(resource_dir, f"{device}.csv")
                        df_output.to_csv(output_path, index=False)
                        created_files.append(output_path)
                        print(f"Created: {output_path} with {len(all_apks)} APKs and {len(all_papers)} papers")
    
    print(f"\nTotal files created: {len(created_files)}")
    return created_files

if __name__ == '__main__':
    create_resource_csvs()
