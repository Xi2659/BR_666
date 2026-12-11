import os

def delete_apk_files(folder_path):
    # Traverse the folder and find all .apk files
    for filename in os.listdir(folder_path):
        # Check if the file has a .apk extension
        if filename.endswith('.apk'):
            file_path = os.path.join(folder_path, filename)
            try:
                os.remove(file_path)
                print(f"Deleted: {file_path}")
            except Exception as e:
                print(f"Error deleting {file_path}: {e}")

# Specify the folder path
folder_path = "./"
delete_apk_files(folder_path)
