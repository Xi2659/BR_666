import os
import pandas as pd

def check_apk_presence(base_dir, class_based_sorted_file, output_dir, papers, devices):
    """
    Create a CSV where each row is an APK name, columns are paper_device combinations,
    and cells contain 'yes' or 'no' based on the presence of the APK in output.csv.
    """
    # Load APK names from the first column of class_based_sorted.csv
    class_based_sorted_df = pd.read_csv(class_based_sorted_file)
    apk_names = class_based_sorted_df.iloc[:, 0].str.replace('.apk', '', regex=False)  # First column

    # Initialize the result DataFrame
    result_df = pd.DataFrame({"APK Name": apk_names})

    for paper in papers:
        for device in devices:
            paper_device = f"{paper}_{device}"
            output_file = os.path.join(base_dir, paper, device, "output.csv")

            if os.path.exists(output_file):
                output_df = pd.read_csv(output_file)
                output_apks = output_df.iloc[:, 0].str.replace('.apk', '', regex=False)  # Strip '.apk' from output.csv APK names

                # Check presence of each APK name in the output.csv
                result_df[paper_device] = apk_names.apply(lambda apk: "yes" if apk in output_apks.values else "no")
            else:
                print(f"Warning: Missing output.csv for {paper_device}. Filling with 'no'.")
                result_df[paper_device] = "no"

    # Save the result to a CSV file
    os.makedirs(output_dir, exist_ok=True)
    output_file = os.path.join(output_dir, "apk_presence.csv")
    result_df.to_csv(output_file, index=False)
    print(f"Generated: {output_file}")

if __name__ == "__main__":
    base_dir = "papers"  # Base directory containing paper/device folders
    class_based_sorted_file = "graphs/graphs/class_based_sorted.csv"  # Path to class_based_sorted.csv
    output_dir = "scripts/analysis/output_apk_presence"  # Directory to store the result CSV

    papers = ["andmaldetect", "dexray", "drebin", "droidevolver", "malscan", "mamadroid", "mapas", "revealdroid", "robust"]
    devices = ["apk/4gb", "apk/6gb", "apk/8gb", "apk/12gb", "server", "termux/4gb", "termux/6gb", "termux/8gb", "termux/12gb"]

    check_apk_presence(base_dir, class_based_sorted_file, output_dir, papers, devices)