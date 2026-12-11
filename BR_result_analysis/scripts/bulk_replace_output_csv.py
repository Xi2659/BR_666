import os
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
import pandas as pd

def replace_in_csv(file_path, old_text, new_text):
    try:
        # Read the CSV file
        df = pd.read_csv(file_path)
        print(f"Before replacement in {file_path}:")
        print(df.head())  # Print the first few rows before replacement

        # Replace occurrences of old_text with new_text in all columns
        df = df.replace(old_text, new_text, regex=True)

        print(f"After replacement in {file_path}:")
        print(df.head())  # Print the first few rows after replacement

        # Save the updated DataFrame back to the CSV file
        df.to_csv(file_path, index=False)
        print(f"Updated: {file_path}")
    except Exception as e:
        print(f"Failed to update {file_path}: {e}")

def process_directory(directory, old_text, new_text):
    for root, _, files in os.walk(directory):
        for file in files:
            if file == "output.csv":
                file_path = os.path.join(root, file)
                replace_in_csv(file_path, old_text, new_text)

if __name__ == "__main__":
    # Define the directory and text to replace
    base_directory = os.path.join(PROJECT_ROOT, 'papers', 'drebin')
    old_text = "Data gen"
    new_text = "Feature Saving"

    # Process all output.csv files in the directory
    process_directory(base_directory, old_text, new_text)