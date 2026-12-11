# # import pandas as pd
# # from collections import defaultdict
# # from glob import glob
# # import os
# # # Constants for all file/directory paths
# # CONSTANTS = {
# #     'BASE_DIR': 'benchmarking',
# #     'RESULTS_CSV': 'benchmarking/graph4apk_results.csv',
# #     'OUTPUT_ALL_RUNS_CSV': 'benchmarking/all_metrics_all_runs.csv',
# #     'OUTPUT_AGGREGATED_CSV': 'benchmarking/output.csv',
# #     'CLASS_BASED_CSV': 'benchmarking/class_based_sorted.csv',
# #     'ARCHIVE_DIR': 'benchmarking/apk_logs/markov'
# # }

# # # Original CSV header to preserve column order
# # ORIGINAL_HEADER = [
# #     "APK Name",
# #     "Call Graph Generation Time (s)",
# #     "Call Graph Generation Memory (MB)",
# #     "Call Graph Generation CPU (%)",
# #     "Call Graph Generation Temperature (c)",
# #     "Call Graph Generation Battery (%)",
# #     "Call Graph Generation Energy (j)",
# #     "Call Graph Generation Disk Usage (Bytes)"
# # ]


# # # Step 1: Load the main CSV
# # df = pd.read_csv(CONSTANTS['RESULTS_CSV'])

# # # Ensure the CPU column exists
# # if "Call Graph Generation CPU (%)" not in df.columns:
# #     df["Call Graph Generation CPU (%)"] = None

# # # Step 2: Define log parser for single phase (Call Graph Generation)
# # def get_cg_max_cpu(file_name):
# #     max_cpu = 0
# #     in_phase = True
# #     with open(file_name) as file:
# #         for line in file:
# #             line = line.strip()
# #             # Skip irrelevant lines (header, start, or non-phase)
# #             if line.startswith("Timestamp    PID") or "[START]" in line or "[PHASE]" not in line and not in_phase:
# #                 continue
# #             if "[PHASE]" in line:
# #                 if "Call graph generation started" in line:
# #                     in_phase = True
# #                 elif "Call graph generation ended" in line:
# #                     in_phase = False
# #                 continue
# #             # Parse CPU from lines like "timestamp cpu,mem"
# #             if in_phase:
# #                 try:
# #                     parts = line.split()
# #                     if len(parts) >= 2:
# #                         cpu_str = parts[2].split(',')[0]
# #                         cpu = float(cpu_str)
# #                         max_cpu = max(max_cpu, cpu)
# #                 except (ValueError, IndexError) as e:
# #                     print(f"Error parsing line in {file_name}: {line}. Error: {e}")
# #     return max_cpu if max_cpu > 0 else None

# # # Step 3: Process each APK log to fill CPU
# # counts = defaultdict(int)
# # for idx, row in df.iterrows():
# #     apk_name = row["APK Name"]
# #     counts[apk_name] += 1
# #     try:
# #         file_name = glob(os.path.join(CONSTANTS['ARCHIVE_DIR'], f"{apk_name}_run{counts[apk_name]}_*.log"))[0]
# #         print(f"Processing log for {apk_name} (run {counts[apk_name]}): {file_name}")
# #         max_cpu = get_cg_max_cpu(file_name)
# #         df.at[idx, "Call Graph Generation CPU (%)"] = max_cpu
# #     except IndexError:
# #         print(f"No log file found for {apk_name} run {counts[apk_name]}. Skipping CPU fill.")
# #     except Exception as e:
# #         print(f"Error processing {apk_name} run {counts[apk_name]}: {e}. Skipping.")

# # # Step 4: Calculate overall max (trivial for single phase)
# # # df["Total Max CPU Usage (%)"] = df["Call Graph Generation CPU (%)"]

# # # Save the updated per-run CSV
# # df.to_csv(CONSTANTS['OUTPUT_ALL_RUNS_CSV'],columns=ORIGINAL_HEADER , index=False)

# # # Step 5: Aggregate per APK
# # aggregated_df = df.groupby("APK Name").agg({
# #     "Call Graph Generation Time (s)": "mean",
# #     "Call Graph Generation Memory (MB)": "mean",
# #     "Call Graph Generation CPU (%)": "mean",
# #     "Call Graph Generation Temperature (c)": "mean",
# #     "Call Graph Generation Battery (%)": "mean",
# #     "Call Graph Generation Energy (j)": "mean",
# #     "Call Graph Generation Disk Usage (Bytes)": "mean"
# #    # "Total Max CPU Usage (%)": "max"
# # }).reset_index()

# # # Step 6: Merge APK stats
# # try:
# #     apk_stats_df = pd.read_csv(CONSTANTS['CLASS_BASED_CSV'])
# #     class_counts = []
# #     method_counts = []
# #     sizes = []
# #     for apk_name in aggregated_df["APK Name"]:
# #         apk_row = apk_stats_df[apk_stats_df["md5_hash"] == apk_name]
# #         if apk_row.empty:
# #             class_counts.append(None)
# #             method_counts.append(None)
# #             sizes.append(None)
# #         else:
# #             class_counts.append(apk_row["dex_class_count"].values[0])
# #             method_counts.append(apk_row["dex_method_count"].values[0])
# #             sizes.append(apk_row["size_kb"].values[0])
# #     aggregated_df["dex_class_count"] = class_counts
# #     aggregated_df["dex_method_count"] = method_counts
# #     aggregated_df["size_kb"] = sizes
# # except FileNotFoundError:
# #     print(f"{CONSTANTS['CLASS_BASED_CSV']} not found. Skipping APK stats merge.")

# # # Final output
# # aggregated_df.to_csv(CONSTANTS['OUTPUT_AGGREGATED_CSV'], index=False)
# # print(f"Processing complete. Outputs saved to '{CONSTANTS['OUTPUT_ALL_RUNS_CSV']}' and '{CONSTANTS['OUTPUT_AGGREGATED_CSV']}'.")

# import pandas as pd
# from collections import defaultdict
# from glob import glob
# import os

# # =========================
# # Constants
# # =========================
# BASE_DIR = '/root/robust/robustpaper/codes/test/benchmarking'
# CONSTANTS = {
#     'RESULTS_CSV': BASE_DIR+'/robust_results.csv',
#     'ARCHIVE_DIR': BASE_DIR+'/apk_logs/markov',
# }

# # Define phases
# PHASES = [
#    # "Decompilation"
#    "Feature Extraction",
#    "Classification"
# ]

# # =========================
# # Step 1: Load main CSV
# # =========================
# df = pd.read_csv(CONSTANTS['RESULTS_CSV'])

# # =========================
# # Step 2: Add CPU columns dynamically
# # =========================
# for phase in PHASES:
#     cpu_col = f"{phase} CPU (%)"
#     if cpu_col not in df.columns:
#         df[cpu_col] = None

# # =========================
# # Step 3: Log parser for any phase
# # =========================
# def get_phase_max_cpu(file_name, phase_name):
#     """
#     Parses the log file and returns the maximum CPU % used during a given phase.
#     Ignores repeated headers (like 'Timestamp PID USER ...') appearing mid-phase.
#     """
#     max_cpu = 0.0
#     in_phase = False
#     start_marker = f"{phase_name} started"
#     end_marker = f"{phase_name} ended"

#     with open(file_name, 'r') as file:
#         for line in file:
#             line = line.strip()

#             # --- Ignore any repeated header lines anywhere in file ---
#             if line.startswith("Timestamp") or "PID   USER" in line:
#                 continue

#             # --- Phase start/end markers ---
#             if "[PHASE]" in line:
#                 if start_marker in line:
#                     in_phase = True
#                     continue
#                 elif end_marker in line:
#                     in_phase = False
#                     continue

#             # --- While inside phase, extract CPU numbers ---
#             if in_phase:
#                 try:
#                     # Example: "2025-11-11 07:39:40 24.0,0.2121"
#                     parts = line.split()
#                     if len(parts) < 2:
#                         continue
#                     # CPU is the first numeric before comma
#                     cpu_str = parts[-1].split(',')[0]
#                     cpu = float(cpu_str)
#                     max_cpu = max(max_cpu, cpu)
#                 except (ValueError, IndexError):
#                     # Just skip malformed lines
#                     continue

#     return max_cpu if max_cpu > 0 else None

# def get_phase_max_cpu_11(file_name, phase_name):
#     max_cpu = 0
#     in_phase = False
#     start_marker = f"{phase_name} started"
#     end_marker = f"{phase_name} ended"

#     with open(file_name) as file:
#         for line in file:
#             line = line.strip()
#             if line.startswith("Timestamp    PID") or "[START]" in line:
#                 continue
#             if "[PHASE]" in line:
#                 if start_marker in line:
#                     in_phase = True
#                 elif end_marker in line:
#                     in_phase = False
#                 continue
#             if in_phase:
#                 try:
#                     parts = line.split()
#                     if len(parts) >= 3:
#                         cpu_str = parts[2].split(',')[0]
#                         cpu = float(cpu_str)
#                         max_cpu = max(max_cpu, cpu)
#                 except (ValueError, IndexError) as e:
#                     print(f"Error parsing line in {file_name}: {line}. Error: {e}")

#     return max_cpu if max_cpu > 0 else None

# # =========================
# # Step 4: Fill CPU columns
# # =========================
# counts = defaultdict(int)
# for idx, row in df.iterrows():
#     apk_name = row["APK Name"]
#     counts[apk_name] += 1
#     try:
#         file_name = glob(os.path.join(CONSTANTS['ARCHIVE_DIR'], f"{apk_name}_run{counts[apk_name]}_*.log"))[0]
#         print(f"Processing log for {apk_name} (run {counts[apk_name]}): {file_name}")

#         for phase in PHASES:
#             max_cpu = get_phase_max_cpu(file_name, phase)
#             df.at[idx, f"{phase} CPU (%)"] = max_cpu

#     except IndexError:
#         print(f"No log file found for {apk_name} run {counts[apk_name]}. Skipping CPU fill.")
#     except Exception as e:
#         print(f"Error processing {apk_name} run {counts[apk_name]}: {e}. Skipping.")

# # =========================
# # Step 5: Overwrite original CSV
# # =========================
# df.to_csv(CONSTANTS['RESULTS_CSV'], index=False)
# print(f"Original results CSV updated with CPU usage for each phase: {CONSTANTS['RESULTS_CSV']}")




import pandas as pd
from collections import defaultdict
from glob import glob
import os
from paths import *
# =========================
# Constants
# =========================
BASE_DIR = BENCHMARKING_RESULTS_ROOT
RESULTS_CSV= POST_MASTER_CSV_BENCH_RESULTS
ARCHIVE_DIR = ARCHIVE_DIR_CPU_LOG_BENCH_RESULT
# CONSTANTS = {
#     'RESULTS_CSV': os.path.join(BASE_DIR, 'robust_results.csv'),
#     'ARCHIVE_DIR': os.path.join(BASE_DIR, 'apk_logs/markov'),
# }

# Define the pipeline phases you want to parse
PHASES = [
    "Decompilation",
    "Feature Extraction 1",
    "Feature Saving",
    "Testing"
    # Add "Decompilation" here if you enable it later
]
PHASE_NAME_MAP = {
    "Feature Extraction 1": "Feature Extraction 1",
    "Decompilation": "Decompilation",
    "Feature Saving": "Feature Saving",
    "Testing": "Testing"
}

# =========================
# Step 1: Load main results CSV
# =========================
if not os.path.exists(RESULTS_CSV):
    raise FileNotFoundError("Results CSV not found: {RESULTS_CSV}")
df = pd.read_csv(RESULTS_CSV)
print("Loaded results CSV: {RESULTS_CSV}  rows)")

# =========================
# Step 2: Ensure CPU columns exist
# =========================
for phase in PHASES:
    max_col = f"{phase} CPU (max %)"
    avg_col = f"{phase} CPU (avg %)"
    if max_col not in df.columns:
        df[max_col] = None
    if avg_col not in df.columns:
        df[avg_col] = None

# =========================
# Step 3: Parse log for CPU usage of a specific phase
# =========================
def get_phase_cpu_stats(file_name, phase_name):
    """
    Parses a log file and returns (max_cpu, avg_cpu) for a specific phase.
    Handles repeated headers and ignores other phase sections.
    """
    cpu_values = []
    in_phase = False
    start_marker = f"{phase_name} started"
    end_marker = f"{phase_name} ended"

    try:
        with open(file_name) as file:
            for line in file:
                line = line.strip()

                # Ignore header lines or phase markers
                if not line or line.startswith("Timestamp    PID") or "[START]" in line:
                    continue

                if "[PHASE]" in line:
                    # Detect start/end of the phase
                    if start_marker in line:
                        in_phase = True
                    elif end_marker in line:
                        in_phase = False
                    continue

                # Parse only lines within the current phase
                if in_phase:
                    try:
                        # Example line: 2025-11-11 07:39:40 24.0,0.21218
                        parts = line.split()
                        if len(parts) >= 2:
                            cpu_mem = parts[2]  # "24.0,0.21218"
                            # print("cpu     mememe ----" ,cpu_mem)
                            cpu_str = cpu_mem.split(',')[0]
                            cpu = float(cpu_str)
                            # print("cpuu val" ,cpu)
                            cpu_values.append(cpu)
                    except (ValueError, IndexError):
                        # Skip malformed entries gracefully
                        continue

        if cpu_values:
            max_cpu = max(cpu_values)
            avg_cpu = sum(cpu_values) / len(cpu_values)
            return round(max_cpu, 2), round(avg_cpu, 2)
        else:
            return None, None
    except FileNotFoundError:
        print(f"⚠️ Log file not found: {file_name}")
        return None, None
    except Exception as e:
        print(f"⚠️ Error parsing {file_name}: {e}")
        return None, None

# =========================
# Step 4: Process each row of the CSV (Multi-run aware)
# =========================
for idx, row in df.iterrows():
    apk_name = row["APK Name"]
    run_number = int(row.get("run_number", 1))  # Default to run 1 if not present

    # Match correct log file for this APK + run
    file_pattern = os.path.join(ARCHIVE_DIR, f"{apk_name}_run{run_number}_*.log")
    matches = glob(file_pattern)

    if not matches:
        print(f"⚠️ No log file found for {apk_name} run {run_number}. Skipping CPU fill.")
        continue

    file_name = matches[0]
    print(f"Processing log for {apk_name} (Run {run_number}): {file_name}")

    # Compute CPU usage for each phase
    for phase in PHASES:
        log_phase_name = PHASE_NAME_MAP.get(phase, phase)
        max_cpu, avg_cpu = get_phase_cpu_stats(file_name, log_phase_name)

        df.at[idx, f"{phase} CPU (max %)"] = max_cpu
        df.at[idx, f"{phase} CPU (avg %)"] = avg_cpu

# =========================
# Step 5: Save the updated CSV
# =========================
df.to_csv(CPU_POST_MASTER_CSV_BENCH_RESULTS, index=False)
print(f"\n✅ Updated results CSV with CPU stats: {RESULTS_CSV}")
