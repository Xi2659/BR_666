import os

# Define the folder structure
main_folders = [
    "family",
    "package",
    "graphs",
    "class",
    "apk_logs",
    "Features"
]

subfolders_in_features = [
    "Features/Families",
    "Features/Packages"
]

# Create main folders
for folder in main_folders:
    os.makedirs(folder, exist_ok=True)

# Create subfolders under Features
for subfolder in subfolders_in_features:
    os.makedirs(subfolder, exist_ok=True)

print("Folders created successfully.")
