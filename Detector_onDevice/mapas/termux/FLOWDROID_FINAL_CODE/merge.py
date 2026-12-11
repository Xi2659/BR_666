from collections import defaultdict
from glob import glob

import pandas as pd

cg_df = pd.read_csv("master_runner.csv")


df = pd.concat([cg_df], axis=1)
def get_phase_max_usage_decomp(file_name):
    phase_max = {
        "decomp": 0.0,
        "cg_saving": 0.0
    }

    current_phase = None

    with open(file_name) as file:
        next(file)  # skip header line

        for line in file:
            line = line.strip()
            if not line:
                continue

            # Handle PHASE markers
            if "[PHASE]" in line:
                if "Decompilation started" in line:
                    current_phase = "decomp"
                elif "Decompilation ended" in line:
                    current_phase = None
                elif "Feature-Saving started" in line:
                    current_phase = "cg_saving"
                elif "Feature-Saving ended" in line:
                    current_phase = None
                continue

            # Parse CPU usage only if inside a phase
            if current_phase:
                try:
                    cpu_usage = float(line.split()[2].split(",")[0])  # second column
                    phase_max[current_phase] = max(phase_max[current_phase], cpu_usage)
                except Exception as e:
                    print(f"Error parsing line: {line}. Error: {e}")

    return phase_max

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

counts = defaultdict(int)

for idx, row in df.iterrows():
    apk_name = row["APK Name"]
    counts[apk_name] += 1
    
    print(f"{apk_name} {counts[apk_name]}\n")
    import os
    apk_base = os.path.splitext(apk_name)[0]
    file_name = glob(f"apk_logs/archive/{apk_base}*.log")[0]
    max_cg_usage = get_phase_max_usage_decomp(file_name)
    df.at[idx, "Decompilation Max CPU Usage (%)"] = max_cg_usage["decomp"]
    df.at[idx, "Feature Extraction 1 Max CPU Usage (%)"] =max_cg_usage["cg_saving"]
        
df["Total Time"] = df["Decompilation Time (s)"] + df["Feature Extraction Time (s)"]
df.to_csv("all_metrics_all_runs.csv", index=False)

# for each unique apk name, average out all the columns

df = pd.read_csv("all_metrics_all_runs.csv")
df = df.groupby("APK Name").agg(lambda x: x.mean() if isinstance(x.iloc[0], (int, float)) else x.iloc[0]).reset_index()

apk_stats_df = pd.read_csv("class_based_sorted.csv")
class_counts = []
method_counts = []
sizes = []

for idx, row in df.iterrows():
    apk_name_match = row["APK Name"].replace(".apk", "")

    class_counts.append(
        apk_stats_df[apk_stats_df["md5_hash"] == apk_name_match]["dex_class_count"].values[0]
    )
    method_counts.append(
        apk_stats_df[apk_stats_df["md5_hash"] == apk_name_match]["dex_method_count"].values[0]
    )
    sizes.append(
        apk_stats_df[apk_stats_df["md5_hash"] == apk_name_match]["size_kb"].values[0]
    )
    
df["dex_class_count"] = class_counts
df["dex_method_count"] = method_counts
df["size_kb"] = sizes

df.to_csv("output.csv", index=False)
