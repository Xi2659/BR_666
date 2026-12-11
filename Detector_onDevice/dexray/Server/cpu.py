import pandas as pd
from glob import glob
from collections import defaultdict

# ============================================================
# Helper functions
# ============================================================

def get_three_phase_max_usage(file_name):
    """Return [max_decomp, max_gen, max_save] CPU usages from phase logs."""
    max_phases = [0.0, 0.0, 0.0]
    cur_phase_flag = -1

    with open(file_name) as file:
        next(file, None)
        for line in file:
            if "[PHASE]" in line:
                # handle phase start and end flags
                if "Decompilation started" in line:
                    cur_phase_flag = 0
                elif "Image generation started" in line:
                    cur_phase_flag = 1
                elif "Image saving started" in line:
                    cur_phase_flag = 2
                elif "ended" in line:
                    cur_phase_flag = -1
                continue

            # process CPU lines only within a phase
            if 0 <= cur_phase_flag <= 2:
                try:
                    cpu_usage = float(line.split()[2].split(",")[0])
                    max_phases[cur_phase_flag] = max(max_phases[cur_phase_flag], cpu_usage)
                except Exception:
                    continue

    return max_phases


def get_testing_phase_max_usage(file_name):
    """Return max CPU usage only between [PHASE] Testing started and [PHASE] Testing ended."""
    max_usage = 0.0
    inside_phase = False

    with open(file_name) as file:
        next(file, None)
        for line in file:
            if "[PHASE]" in line:
                if "Testing started" in line:
                    inside_phase = True
                elif "Testing ended" in line:
                    inside_phase = False
                continue

            if inside_phase:
                try:
                    cpu_usage = float(line.split()[2].split(",")[0])
                    max_usage = max(max_usage, cpu_usage)
                except Exception:
                    continue

    return max_usage


# ============================================================
# Main Processing
# ============================================================

apk_names = []
decomp_averages = []
gen_averages = []
save_averages = []
test_averages = []
overall_averages = []

df = pd.read_csv("final_55_apk_results.csv")

for _, row in df.iterrows():
    apk_name = str(row["APK Name"])
    apk_base = apk_name.replace(".apk", "")

    # Lists to store 5 run values for this APK
    decomp_list, gen_list, save_list, test_list = [], [], [], []

    for run in range(1, 6):  # runs 1–5
        try:
            # --- Main log ---
            main_log = glob(f"apk_logs/final55/{apk_base}_run{run}*.log")[0]
            max_decomp, max_gen, max_save = get_three_phase_max_usage(main_log)
            decomp_list.append(max_decomp)
            gen_list.append(max_gen)
            save_list.append(max_save)

            # --- Test log ---
            test_log = glob(f"apk_logs/imgtestfinal/{apk_base}_run{run}*.log")[0]
            max_test = get_testing_phase_max_usage(test_log)
            test_list.append(max_test)

        except IndexError:
            # Missing log file — skip this run
            continue

    # Average over available runs (avoid division by zero)
    if len(decomp_list) == 0:
        continue

    avg_decomp = sum(decomp_list) / len(decomp_list)
    avg_gen = sum(gen_list) / len(gen_list)
    avg_save = sum(save_list) / len(save_list)
    avg_test = sum(test_list) / len(test_list)
    avg_overall = max(avg_decomp, avg_gen, avg_save, avg_test)

    # Append results
    apk_names.append(apk_name)
    decomp_averages.append(avg_decomp)
    gen_averages.append(avg_gen)
    save_averages.append(avg_save)
    test_averages.append(avg_test)
    overall_averages.append(avg_overall)

    print(f"✅ {apk_name}: Avg Max CPU = {avg_overall:.2f}% (based on {len(decomp_list)} runs)")

# ============================================================
# Save Results
# ============================================================

output_df = pd.DataFrame({
    "APK Name": apk_names,
    "Avg Decompilation Max CPU (%)": decomp_averages,
    "Avg Image Generation Max CPU (%)": gen_averages,
    "Avg Image Saving Max CPU (%)": save_averages,
    "Avg Testing Max CPU (%)": test_averages,
    "Avg Overall Max CPU (%)": overall_averages
})

output_df.to_csv("average_cpu_summary.csv", index=False)
print("\n🎯 Saved averages to average_cpu_summary.csv")
