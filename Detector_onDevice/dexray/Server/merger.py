import pandas as pd
from collections import defaultdict
from glob import glob

# Step 1: Update CSV header if needed
with open("final_55_apk_results.csv") as file:
    all_lines = file.readlines()

new_header = (
    "APK Name,Decompilation Time (s),Feature Extraction Time (s),Feature Saving time (s),"
    "Decompilation Memory (MB),Feature Extraction Memory (MB),Feature Saving Memory (MB),"
    "Decompilation Temperature (c),Feature Extraction Temperature (c),Feature Saving Temperature (c),"
    "Decompilation energy (j),Feature Extraction energy (j),Feature Saving energy (j),"
    "Decompilation disk usage (MB),Feature Extraction disk usage (MB),Feature Saving disk usage (MB)"
).split(",")


with open("final_55_apk_results.csv", "w") as file:
    file.write(",".join(new_header) + "\n")
    for line in all_lines[1:]:
        file.write(line)

# Step 2: Load CSVs
cg_df = pd.read_csv("final_55_apk_results.csv")
test_df = pd.read_csv("final_image_test_results.csv").iloc[:, 1:]  # Drop APK Name column

df = pd.concat([cg_df, test_df], axis=1)

# Step 3: Define log parsers
def get_max_usage(file_name):
    max_usage = 0
    with open(file_name) as file:
        next(file)
        for line in file:
            if "[PHASE]" in line:
                continue
            try:
                cpu_usage = float(line.split(" ")[2].split(",")[0])
                max_usage = max(max_usage, cpu_usage)
            except Exception as e:
                print(f"Error parsing line: {line}. Error: {e}")
    return max_usage

def get_three_phase_max_usage(file_name):
    max_phases = [0, 0, 0]  # decompilation, image generation, image saving
    cur_phase_flag = 0
    with open(file_name) as file:
        next(file)
        for line in file:
            if "[PHASE]" in line:
                if "Decompilation started" in line:
                    cur_phase_flag = 0
                elif "Image generation started" in line:
                    cur_phase_flag = 1
                elif "Image saving started" in line:
                    cur_phase_flag = 2
                continue
            try:
                cpu_usage = float(line.split(" ")[2].split(",")[0])
                if 0 <= cur_phase_flag <= 2:
                    max_phases[cur_phase_flag] = max(max_phases[cur_phase_flag], cpu_usage)
            except Exception as e:
                print(f"Error parsing line: {line}. Error: {e}")
    return max_phases

# Step 4: Process each APK log
counts = defaultdict(int)

for idx, row in df.iterrows():
    apk_name = row["APK Name"]
    counts[apk_name] += 1
    apk_name = str(apk_name)
    apk_base = apk_name.replace(".apk", "")

    # Parse 3-phase CPU usage log
    print(apk_name)
    file_name = glob(f"apk_logs/final55/{apk_base}_run{counts[apk_name]}*.log")[0]
    max_decomp, max_gen, max_save = get_three_phase_max_usage(file_name)
    
    df.at[idx, "Decompilation Max CPU Usage (%)"] = max_decomp
    df.at[idx, "Image Generation Max CPU Usage (%)"] = max_gen
    df.at[idx, "Image Saving Max CPU Usage (%)"] = max_save

    # Parse test phase
    file_name = glob(f"apk_logs/imgtestfinal/{apk_base}_run{counts[apk_name]}*.log")[0]
    max_test_usage = get_max_usage(file_name)
    df.at[idx, "Testing Max CPU Usage (%)"] = max_test_usage

    # Calculate total max
    max_cpu_usage = max(max_decomp, max_gen, max_save, max_test_usage)
    df.at[idx, "Max CPU Usage"] = max_cpu_usage

# Step 5: Total time calculation
if "Total Time" in df.columns:
    df = df.drop(columns=["Total Time"])

df["Total Time"] = (
    df["Decompilation Time (s)"] +
    df["Feature Extraction Time (s)"] +
    df["Feature Saving time (s)"] +
    df["Testing Time (s)"]
)

df.to_csv("all_metrics_all_runs.csv", index=False)

# Step 6: Aggregate per APK
df = pd.read_csv("all_metrics_all_runs.csv")
df = df.groupby("APK Name").agg(lambda x: x.mean() if isinstance(x.iloc[0], (int, float)) else x.iloc[0]).reset_index()

# Step 7: Merge APK stats (classes, methods, size)
apk_stats_df = pd.read_csv("class_based_sorted.csv")
class_counts = []
method_counts = []
sizes = []

for idx, row in df.iterrows():
    apk_row = apk_stats_df[apk_stats_df["md5_hash"] == row["APK Name"]]
    if apk_row.empty:
        class_counts.append(None)
        method_counts.append(None)
        sizes.append(None)
    else:
        class_counts.append(apk_row["dex_class_count"].values[0])
        method_counts.append(apk_row["dex_method_count"].values[0])
        sizes.append(apk_row["size_kb"].values[0])

df["dex_class_count"] = class_counts
df["dex_method_count"] = method_counts
df["size_kb"] = sizes

# Final output
df.to_csv("output.csv", index=False)