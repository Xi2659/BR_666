import os
import pandas as pd
import sys

def convert_excel_to_csv(root_directory):
    """
    Recursively finds all .xls and .xlsx files in the given directory,
    reads the first sheet, and saves it as a .csv file with the same name.
    """
    excel_files = []
    for dirpath, _, filenames in os.walk(root_directory):
        for f in filenames:
            if f.lower().endswith(('.xlsx', '.xls')):
                excel_files.append(os.path.join(dirpath, f))

    if not excel_files:
        print("No Excel files found to convert.")
        return

    print(f"Found {len(excel_files)} Excel files to convert...")

    for excel_path in excel_files:
        try:
            # Create the new CSV file path
            csv_path = os.path.splitext(excel_path)[0] + '.csv'

            # Check if the CSV file already exists
            if os.path.exists(csv_path):
                print(f"Skipping '{excel_path}': CSV file '{csv_path}' already exists.")
                continue
            
            # Read the first sheet of the Excel file
            df = pd.read_excel(excel_path, sheet_name=0)
            
            # Save the DataFrame to a CSV file
            df.to_csv(csv_path, index=False)
            
            print(f"Successfully converted '{excel_path}' to '{csv_path}'")
        except Exception as e:
            print(f"Error converting '{excel_path}': {e}")

if __name__ == "__main__":
    # The script is in 'scripts', so we go up one level to the workspace root, then to 'papers'
    papers_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'papers'))
    if not os.path.isdir(papers_dir):
        print(f"Error: The directory '{papers_dir}' does not exist.")
        sys.exit(1)
    convert_excel_to_csv(papers_dir)
