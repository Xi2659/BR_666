#!/usr/bin/env python3
"""
Multi-Stage Correlation Analyzer
Analyzes correlation matrices to find correlations for each stage across four categories:
1. Time vs CPU/Memory correlations
2. Time vs Battery correlations
3. Battery vs Energy correlations  
4. Memory vs Disk Usage correlations
Adds summaries below the matrix with conditional formatting.
"""

import os
import pandas as pd
import numpy as np
from openpyxl import load_workbook
from openpyxl.styles import PatternFill, Font
from openpyxl.utils.dataframe import dataframe_to_rows
import warnings

# Suppress warnings
warnings.filterwarnings("ignore", category=UserWarning)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAPERS_DIR = os.path.join(ROOT, 'papers')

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
    stages = [
        'Decompilation',
        'Call Graph', 
        'Feature Extraction',
        'Data gen',
        'Testing'
    ]
    
    results = {}
    
    for stage in stages:
        # Find time and CPU columns for this stage
        time_cols = [col for col in df.columns if stage in col and 'Time' in col]
        cpu_cols = [col for col in df.columns if stage in col and ('CPU' in col or 'cpu' in col)]
        
        # If we don't find CPU, try looking for Memory or Temperature as proxy
        # if not cpu_cols:
        #     cpu_cols = [col for col in df.columns if stage in col and ('Memory' in col or 'Temperature' in col)]
        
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
    stages = [
        'Decompilation',
        'Call Graph', 
        'Feature Extraction',
        'Data gen',
        'Testing'
    ]
    
    results = {}
    
    for stage in stages:
        # Find time columns for this stage
        time_cols = [col for col in df.columns if stage in col and 'Time' in col]
        
        # Find battery columns for this stage
        battery_cols = [col for col in df.columns if stage in col and 'Battery' in col]
        
        if time_cols and battery_cols:
            # Take first match of each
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
    stages = [
        'Decompilation',
        'Call Graph', 
        'Feature Extraction',
        'Data gen',
        'Testing'
    ]
    
    results = {}
    
    for stage in stages:
        # Find battery columns for this stage
        battery_cols = [col for col in df.columns if stage in col and 'Battery' in col]
        
        # Find energy columns for this stage
        energy_cols = [col for col in df.columns if stage in col and 'energy' in col]
        
        if battery_cols and energy_cols:
            # Take first match of each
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

def identify_memory_disk_correlations(df):
    """
    Identify stages and find Memory vs Disk usage correlations
    Returns dict with stage -> correlation value
    """
    stages = [
        'Decompilation',
        'Call Graph', 
        'Feature Extraction',
        'Data gen',
        'Testing'
    ]
    
    results = {}
    
    for stage in stages:
        # Find Memory columns for this stage
        memory_cols = [col for col in df.columns if stage in col and ('Memory' in col)]
        
        # Find Disk usage columns for this stage
        disk_cols = [col for col in df.columns if stage in col and ('disk' in col or 'Storage' in col)]
        
        if memory_cols and disk_cols:
            # Take first match of each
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

def add_summary_to_excel(excel_path, time_cpu_corr, time_battery_corr, battery_energy_corr, memory_disk_corr, threshold=0.7):
    """
    Add summary rows below the correlation matrix with conditional formatting
    """
    wb = load_workbook(excel_path)
    ws = wb.active
    
    # Marker text to identify where our analysis starts
    ANALYSIS_MARKER = "=== CORRELATION ANALYSIS TABLES START ==="
    
    # Check if marker already exists and find its position
    marker_row = None
    for row in range(1, ws.max_row + 1):
        cell_value = ws.cell(row=row, column=1).value
        if cell_value == ANALYSIS_MARKER:
            marker_row = row
            break
    
    if marker_row is not None:
        # Marker exists - delete everything from marker row onwards
        for row in range(marker_row, ws.max_row + 1):
            for col in range(1, ws.max_column + 1):
                ws.cell(row=row, column=col).value = None
                ws.cell(row=row, column=col).fill = PatternFill()  # Clear formatting
                ws.cell(row=row, column=col).font = Font()  # Clear font
        summary_start_row = marker_row
    else:
        # No marker exists - find end of data and add spacing
        last_row = ws.max_row
        summary_start_row = last_row + 3
    
    # Place the marker
    ws.cell(row=summary_start_row, column=1, value=ANALYSIS_MARKER)
    ws.cell(row=summary_start_row, column=1).font = Font(bold=True, color="808080", size=10)
    
    # Start tables after marker
    current_row = summary_start_row + 2
    
    # Function to add a correlation table
    def add_correlation_table(title, correlations, col1_name, col2_name, col1_key, col2_key):
        nonlocal current_row
        
        # Add header
        ws.cell(row=current_row, column=1, value=title)
        ws.cell(row=current_row, column=1).font = Font(bold=True, size=12)
        current_row += 2
        
        if correlations:
            # Add headers for summary table
            ws.cell(row=current_row, column=1, value="Stage")
            ws.cell(row=current_row, column=2, value=col1_name)
            ws.cell(row=current_row, column=3, value=col2_name)
            ws.cell(row=current_row, column=4, value="Correlation")
            ws.cell(row=current_row, column=5, value="Assessment")
            
            # Make headers bold
            for col in range(1, 6):
                ws.cell(row=current_row, column=col).font = Font(bold=True)
            
            current_row += 1
            
            # Add data rows
            for stage, data in correlations.items():
                correlation = data['correlation']
                col1_val = data[col1_key]
                col2_val = data[col2_key]
                
                ws.cell(row=current_row, column=1, value=stage)
                ws.cell(row=current_row, column=2, value=col1_val)
                ws.cell(row=current_row, column=3, value=col2_val)
                ws.cell(row=current_row, column=4, value=f"{correlation:.4f}")
                
                # Assessment and conditional formatting
                if abs(correlation) >= threshold:
                    assessment = "HIGH"
                    fill_color = PatternFill(start_color="FFCCCC", end_color="FFCCCC", fill_type="solid")  # Light red
                    font_color = Font(color="CC0000", bold=True)  # Dark red
                else:
                    assessment = "LOW"
                    fill_color = PatternFill(start_color="CCE5FF", end_color="CCE5FF", fill_type="solid")  # Light blue
                    font_color = Font(color="0066CC", bold=True)  # Dark blue
                
                assessment_cell = ws.cell(row=current_row, column=5, value=assessment)
                assessment_cell.fill = fill_color
                assessment_cell.font = font_color
                
                current_row += 1
            
            # Add threshold info
            current_row += 1
            ws.cell(row=current_row, column=1, value=f"Threshold: {threshold}")
            ws.cell(row=current_row, column=1).font = Font(italic=True, size=10)
            current_row += 2
        else:
            ws.cell(row=current_row, column=1, value="No correlations found for this analysis")
            ws.cell(row=current_row, column=1).font = Font(italic=True, color="666666")
            current_row += 3
    
    # Add all four correlation tables
    add_correlation_table(
        "Time-CPU Correlation Analysis", 
        time_cpu_corr, 
        "Time Column", 
        "CPU/Memory Column", 
        "time_col", 
        "cpu_col"
    )
    
    add_correlation_table(
        "Time-Battery Correlation Analysis", 
        time_battery_corr, 
        "Time Column", 
        "Battery Column", 
        "time_col", 
        "battery_col"
    )
    
    add_correlation_table(
        "Battery-Energy Correlation Analysis", 
        battery_energy_corr, 
        "Battery Column", 
        "Energy Column", 
        "battery_col", 
        "energy_col"
    )
    
    add_correlation_table(
        "Memory-Disk Usage Correlation Analysis", 
        memory_disk_corr, 
        "Memory Column", 
        "Disk Usage Column", 
        "memory_col", 
        "disk_col"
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
        memory_disk_corr = identify_memory_disk_correlations(df)
        
        # Add summary to Excel file if any correlations found
        if time_cpu_corr or time_battery_corr or battery_energy_corr or memory_disk_corr:
            add_summary_to_excel(matrix_path, time_cpu_corr, time_battery_corr, battery_energy_corr, memory_disk_corr)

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

            if battery_energy_corr:
                print("  Battery-Energy Correlations:")
                for stage, data in battery_energy_corr.items():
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