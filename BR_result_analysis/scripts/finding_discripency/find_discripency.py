import os
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
import pandas as pd

# Define the 5 stages and 7 resources
stages = ['decompilation', 'feature extraction 1', 'feature extraction 2', 'feature saving', 'testing']
resources = ['time', 'cpu', 'memory', 'disk', 'battery', 'temperature', 'energy']

# Path to the papers folder
papers_folder = os.path.join(PROJECT_ROOT, 'papers')

# List to store results
results = []

# Function to check discrepancies in a CSV file
def check_csv_discrepancies(file_path):
    try:
        # Load the CSV file
        df = pd.read_csv(file_path)
        columns = df.columns.tolist()  # Get all column names as a list
        
        # Iterate over stages and resources
        for stage in stages:
            for resource in resources:
                # Check if a column contains both stage and resource
                column_found = any(stage in col.lower() and resource in col.lower() for col in columns)
                
                # If no such column exists, report it as missing
                if not column_found:
                    results.append({
                        'file': os.path.relpath(file_path, papers_folder),  # Relative path from papers folder
                        'missing_stage': stage,
                        'missing_resource': resource
                    })
    except Exception as e:
        results.append({
            'file': os.path.relpath(file_path, papers_folder),  # Relative path from papers folder
            'missing_stage': f'Error: {e}',
            'missing_resource': ''
        })

# Traverse the papers folder and check all CSV files
for root, dirs, files in os.walk(papers_folder):
    dirs[:] = [d for d in dirs if d.lower() not in ['reserve']]
    for file in files:
        if file.lower() == 'output.csv':  # Only process output.csv files
            file_path = os.path.join(root, file)
            check_csv_discrepancies(file_path)

# Save results to a CSV file
output_csv = os.path.join(PROJECT_ROOT, 'scripts', 'finding_discripency', 'discrepency_report.csv')
results_df = pd.DataFrame(results)
results_df.to_csv(output_csv, index=False)
print(f"Discrepancy report saved to {output_csv}")