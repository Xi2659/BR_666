# Plotting/image saving removed from this script.
# If you want figures, create a separate plotting script that reads the Excel/CSV outputs and generates graphs.
#!/usr/bin/env python3
"""
Multi-Stage Correlation Analyzer
Analyzes correlation matrices to find correlations for each stage across three categories:
1. Time vs CPU correlations
2. Time vs Energy/Battery correlations  
3. Memory vs Disk Usage correlations
Adds summaries below the matrix with conditional formatting.
"""

import os
import pandas as pd
import numpy as np
from openpyxl import load_workbook
from openpyxl.styles import PatternFill, Font
from openpyxl.utils.dataframe import dataframe_to_rows
from openpyxl.chart import ScatterChart, Reference, Series
from openpyxl.chart.axis import ChartLines
import warnings

# Suppress warnings
warnings.filterwarnings("ignore", category=UserWarning)


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAPERS_DIR = os.path.join(ROOT, 'papers')

# Global: ordered list of md5_hash from class_based_sorted.csv
apk_name_ordered = []
try:
    class_csv_path = os.path.join(ROOT, 'graphs', 'graphs', 'class_based_sorted.csv')
    class_df = pd.read_csv(class_csv_path)
    apk_name_ordered = class_df['md5_hash'].astype(str).tolist()
except Exception:
    apk_name_ordered = []

stages = [
    'Decompilation',
    'Feature Extraction 1', 
    'Feature Extraction 2',
    'Feature Saving',
    'Testing'
]

def find_correlation_matrices(root):
    """Find all correlation_matrix.xlsx files"""
    matrices = []
    for dirpath, _, filenames in os.walk(root):
        for f in filenames:
            if f == 'correlation_matrix.xlsx':
                matrices.append(os.path.join(dirpath, f))
    return matrices

def identify_stages_and_correlations(df):
    """
    Identify stages and find Time vs CPU correlations
    Returns dict with stage -> correlation value
    """

    
    results = {}
    
    for stage in stages:
        # Find time and CPU columns for this stage
        time_cols = [col for col in df.columns if stage in col and 'time' in col.lower()]
        cpu_cols = [col for col in df.columns if stage in col and 'cpu' in col.lower()]
        
        # If we don't find CPU, try looking for Memory or Temperature as proxy (case-insensitive)
        # if not cpu_cols:
        #     cpu_cols = [col for col in df.columns if stage in col and ('memory' in col.lower() or 'temperature' in col.lower())]
        
        if time_cols and cpu_cols:
            # Take first match of each
            time_col = time_cols[0]
            cpu_col = cpu_cols[0]
            
            try:
                correlation = df.loc[time_col, cpu_col]
                if not np.isnan(correlation):
                    results[stage] = {
                        'correlation': correlation,
                        'time_col': time_col,
                        'cpu_col': cpu_col
                    }
            except KeyError:
                continue
    
    return results

def identify_time_battery_correlations(df):
    """
    Identify stages and find Time vs Battery correlations
    Returns dict with stage -> correlation value
    """
    results = {}
    for stage in stages:
        time_cols = [col for col in df.columns if stage in col and 'time' in col.lower()]
        battery_cols = [col for col in df.columns if stage in col and 'battery' in col.lower()]
        if time_cols and battery_cols:
            time_col = time_cols[0]
            battery_col = battery_cols[0]
            try:
                correlation = df.loc[time_col, battery_col]
                if not np.isnan(correlation):
                    results[stage] = {
                        'correlation': correlation,
                        'time_col': time_col,
                        'battery_col': battery_col
                    }
            except KeyError:
                continue
    return results

def identify_battery_energy_correlations(df):
    """
    Identify stages and find Battery vs Energy correlations
    Returns dict with stage -> correlation value
    """

    results = {}
    for stage in stages:
        battery_cols = [col for col in df.columns if stage in col and 'battery' in col.lower()]
        energy_cols = [col for col in df.columns if stage in col and 'energy' in col.lower()]
        if battery_cols and energy_cols:
            battery_col = battery_cols[0]
            energy_col = energy_cols[0]
            try:
                correlation = df.loc[battery_col, energy_col]
                if not np.isnan(correlation):
                    results[stage] = {
                        'correlation': correlation,
                        'battery_col': battery_col,
                        'energy_col': energy_col
                    }
            except KeyError:
                continue
    return results

def identify_energy_temperature_correlations(df):
    """
    Identify stages and find Energy vs Temperature correlations
    Returns dict with stage -> correlation value
    """

    results = {}
    for stage in stages:
        energy_cols = [col for col in df.columns if stage in col and 'energy' in col.lower()]
        temperature_cols = [col for col in df.columns if stage in col and 'temperature' in col.lower()]
        if energy_cols and temperature_cols:
            energy_col = energy_cols[0]
            temperature_col = temperature_cols[0]
            try:
                correlation = df.loc[energy_col, temperature_col]
                if not np.isnan(correlation):
                    results[stage] = {
                        'correlation': correlation,
                        'energy_col': energy_col,
                        'temperature_col': temperature_col
                    }
            except KeyError:
                continue
    return results

def identify_memory_disk_correlations(df):
    """
    Identify stages and find Memory vs Disk usage correlations
    Returns dict with stage -> correlation value
    """
    
    results = {}
    
    for stage in stages:
        # Find Memory columns for this stage (case-insensitive)
        memory_cols = [col for col in df.columns if stage in col and 'memory' in col.lower()]
        # Find Disk usage columns for this stage (case-insensitive)
        disk_cols = [col for col in df.columns if stage in col and 'disk' in col.lower()]
        if memory_cols and disk_cols:
            memory_col = memory_cols[0]
            disk_col = disk_cols[0]
            try:
                correlation = df.loc[memory_col, disk_col]
                if not np.isnan(correlation):
                    results[stage] = {
                        'correlation': correlation,
                        'memory_col': memory_col,
                        'disk_col': disk_col
                    }
            except KeyError:
                continue
    
    return results

# --- NEW: Identify Time vs Power correlations ---

# --- NEW: Identify Power vs Temperature correlations ---
def identify_power_temperature_correlations(df):
    """
    Identify stages and find Power vs Temperature correlations
    Returns dict with stage -> correlation value
    """
    results = {}
    for stage in stages:
        power_cols = [col for col in df.columns if stage in col and 'power' in col.lower()]
        temp_cols = [col for col in df.columns if stage in col and 'temperature' in col.lower()]
        if power_cols and temp_cols:
            power_col = power_cols[0]
            temp_col = temp_cols[0]
            try:
                correlation = df.loc[power_col, temp_col]
                if not np.isnan(correlation):
                    results[stage] = {
                        'correlation': correlation,
                        'power_col': power_col,
                        'temp_col': temp_col
                    }
            except KeyError:
                continue
    return results

def read_output_csv(excel_path):
    matrix_dir = os.path.dirname(excel_path)
    csv_path = os.path.join(matrix_dir, 'output.csv')
    if os.path.exists(csv_path):
        try:
            df = pd.read_csv(csv_path)
            return df
        except Exception:
            return None
    return None



def add_correlation_table(ws, current_row, threshold, title, correlations, col1_name, col2_name, col1_key, col2_key, deeper_check_logic, output_df, excel_path):
    ws.cell(row=current_row, column=1, value=title)
    ws.cell(row=current_row, column=1).font = Font(bold=True, size=12)
    current_row += 2
    if correlations:
        ws.cell(row=current_row, column=1, value="Stage")
        ws.cell(row=current_row, column=2, value=col1_name)
        ws.cell(row=current_row, column=3, value=col2_name)
        ws.cell(row=current_row, column=4, value="Correlation")
        ws.cell(row=current_row, column=5, value="Assessment")
        ws.cell(row=current_row, column=6, value="Needs deeper check")
        for col in range(1, 7):
            ws.cell(row=current_row, column=col).font = Font(bold=True)
        current_row += 1
        for stage, data in correlations.items():
            correlation = data['correlation']
            col1_val = data[col1_key]
            col2_val = data[col2_key]
            ws.cell(row=current_row, column=1, value=stage)
            ws.cell(row=current_row, column=2, value=col1_val)
            ws.cell(row=current_row, column=3, value=col2_val)
            ws.cell(row=current_row, column=4, value=f"{correlation:.4f}")
            if abs(correlation) >= threshold:
                assessment = "HIGH"
                fill_color = PatternFill(start_color="FFCCCC", end_color="FFCCCC", fill_type="solid")
                font_color = Font(color="CC0000", bold=True)
            else:
                assessment = "LOW"
                fill_color = PatternFill(start_color="CCE5FF", end_color="CCE5FF", fill_type="solid")
                font_color = Font(color="0066CC", bold=True)
            assessment_cell = ws.cell(row=current_row, column=5, value=assessment)
            assessment_cell.fill = fill_color
            assessment_cell.font = font_color
            deeper_check = deeper_check_logic(correlation)
            ws.cell(row=current_row, column=6, value=deeper_check)
            # Plotting removed from this script; generate graphs with a separate plotting script if desired.
            current_row += 1
        current_row += 1
        ws.cell(row=current_row, column=1, value=f"Threshold: {threshold}")
        ws.cell(row=current_row, column=1).font = Font(italic=True, size=10)
        current_row += 2
    else:
        ws.cell(row=current_row, column=1, value="No correlations found for this analysis")
        ws.cell(row=current_row, column=1).font = Font(italic=True, color="666666")
        current_row += 3
    return current_row

def add_summary_to_excel(excel_path, time_cpu_corr, time_battery_corr, battery_energy_corr, energy_temperature_corr, memory_disk_corr, threshold=0.5):
    wb = load_workbook(excel_path)
    ws = wb.active
    last_row = ws.max_row
    last_col = ws.max_column
    ws.cell(row=last_row + 2, column=1, value="**********New Correlation Analysis Summary************")
    ws.cell(row=last_row + 2, column=1).font = Font(bold=True, size=14)
    summary_start_row = last_row + 5
    current_row = summary_start_row
    output_df = read_output_csv(excel_path)
    # Table logic lambdas
    time_cpu_logic = lambda corr: "NO" if corr > 0.5 else "YES"
    time_battery_logic = lambda corr: "NO" if corr > 0.5 else "YES"
    battery_energy_logic = lambda corr: "NO" if corr > 0.5 else "YES"
    energy_temp_logic = lambda corr: "YES" if corr > 0.5 else "NO"
    disk_memory_logic = lambda corr: "NO" if -0.5 < corr < 0.5 else "YES"
    add_correlation_table_fn = add_correlation_table


    # --- NEW: Power vs Temperature ---
    power_temp_corr = None
    try:
        df = pd.read_excel(excel_path, index_col=0)
        power_temp_corr = identify_power_temperature_correlations(df)
    except Exception:
        power_temp_corr = None
    power_temp_logic = lambda corr: "NO" if corr > 0.5 else "YES"

    current_row = add_correlation_table_fn(ws, current_row, threshold,
        "Time-CPU Correlation Analysis", 
        time_cpu_corr, 
        "Time Column", 
        "CPU/Memory Column", 
        "time_col", 
        "cpu_col",
        time_cpu_logic,
        output_df,
        excel_path
    )
    current_row = add_correlation_table_fn(ws, current_row, threshold,
        "Time-Battery Correlation Analysis", 
        time_battery_corr, 
        "Time Column", 
        "Battery Column", 
        "time_col", 
        "battery_col",
        time_battery_logic,
        output_df,
        excel_path
    )
    # --- NEW: Add Power-Temperature Correlation Table ---
    current_row = add_correlation_table_fn(ws, current_row, threshold,
        "Power-Temperature Correlation Analysis",
        power_temp_corr,
        "Power Column",
        "Temperature Column",
        "power_col",
        "temp_col",
        power_temp_logic,
        output_df,
        excel_path
    )
    current_row = add_correlation_table_fn(ws, current_row, threshold,
        "Battery-Energy Correlation Analysis", 
        battery_energy_corr, 
        "Battery Column", 
        "Energy Column", 
        "battery_col", 
        "energy_col",
        battery_energy_logic,
        output_df,
        excel_path
    )
    current_row = add_correlation_table_fn(ws, current_row, threshold,
        "Energy-Temperature Correlation Analysis", 
        energy_temperature_corr, 
        "Energy Column", 
        "Temperature Column", 
        "energy_col", 
        "temperature_col",
        energy_temp_logic,
        output_df,
        excel_path
    )
    current_row = add_correlation_table_fn(ws, current_row, threshold,
        "Memory-Disk Usage Correlation Analysis", 
        memory_disk_corr, 
        "Memory Column", 
        "Disk Usage Column", 
        "memory_col", 
        "disk_col",
        disk_memory_logic,
        output_df,
        excel_path
    )
    wb.save(excel_path)

def process_correlation_matrix(matrix_path):
    """Process a single correlation matrix file"""
    try:
        # Read the correlation matrix
        df = pd.read_excel(matrix_path, index_col=0)
        
        # Find all four types of stage correlations
        time_cpu_corr = identify_stages_and_correlations(df)
        time_battery_corr = identify_time_battery_correlations(df)
        battery_energy_corr = identify_battery_energy_correlations(df)
        energy_temperature_corr = identify_energy_temperature_correlations(df)
        memory_disk_corr = identify_memory_disk_correlations(df)
        power_temp_corr = identify_power_temperature_correlations(df)
        # Add summary to Excel file if any correlations found
        if time_cpu_corr or time_battery_corr or battery_energy_corr or energy_temperature_corr or memory_disk_corr or power_temp_corr:
            add_summary_to_excel(matrix_path, time_cpu_corr, time_battery_corr, battery_energy_corr, energy_temperature_corr, memory_disk_corr)

            print(f"Processed {matrix_path}")
            if time_cpu_corr:
                print("  Time-CPU Correlations:")
                for stage, data in time_cpu_corr.items():
                    corr_val = data['correlation']
                    status = "HIGH" if abs(corr_val) >= 0.7 else "LOW"
                    print(f"    {stage}: {corr_val:.4f} ({status})")
            if time_battery_corr:
                print("  Time-Battery Correlations:")
                for stage, data in time_battery_corr.items():
                    corr_val = data['correlation']
                    status = "HIGH" if abs(corr_val) >= 0.7 else "LOW"
                    print(f"    {stage}: {corr_val:.4f} ({status})")
            if power_temp_corr:
                print("  Power-Temperature Correlations:")
                for stage, data in power_temp_corr.items():
                    corr_val = data['correlation']
                    status = "HIGH" if abs(corr_val) >= 0.7 else "LOW"
                    print(f"    {stage}: {corr_val:.4f} ({status})")
            if battery_energy_corr:
                print("  Battery-Energy Correlations:")
                for stage, data in battery_energy_corr.items():
                    corr_val = data['correlation']
                    status = "HIGH" if abs(corr_val) >= 0.7 else "LOW"
                    print(f"    {stage}: {corr_val:.4f} ({status})")
            if energy_temperature_corr:
                print("  Energy-Temperature Correlations:")
                for stage, data in energy_temperature_corr.items():
                    corr_val = data['correlation']
                    status = "HIGH" if abs(corr_val) >= 0.7 else "LOW"
                    print(f"    {stage}: {corr_val:.4f} ({status})")
            if memory_disk_corr:
                print("  Memory-Disk Usage Correlations:")
                for stage, data in memory_disk_corr.items():
                    corr_val = data['correlation']
                    status = "HIGH" if abs(corr_val) >= 0.7 else "LOW"
                    print(f"    {stage}: {corr_val:.4f} ({status})")
        else:
            print(f"No stage correlations found in {matrix_path}")
            
    except Exception as e:
        print(f"Error processing {matrix_path}: {e}")

def main():
    matrices = find_correlation_matrices(PAPERS_DIR)
    
    if not matrices:
        print("No correlation_matrix.xlsx files found!")
        return
    
    print(f"Found {len(matrices)} correlation matrices to analyze...")
    
    for matrix_path in matrices:
        process_correlation_matrix(matrix_path)
    
    print("\nDone! Check the Excel files for updated summaries.")

if __name__ == '__main__':
    main()