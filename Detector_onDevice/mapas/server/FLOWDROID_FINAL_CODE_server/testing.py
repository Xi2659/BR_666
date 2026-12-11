#!/usr/bin/env python3
import os
import sys
import pickle
import gzip
import numpy as np
import psutil
import threading
import time
import csv
from datetime import datetime

# ========================
# METRIC MONITORING SYSTEM
# ========================

output_csv_file = "./pickle_results_metrics.csv"
LOG_DIR = "./apk_logs/"

monitor_thread = None
stop_monitoring = threading.Event()
peak_memory_usage = 0

timmings = {}
memory_usages = {}
temperatures = {}
battery_drain = {}
disk_usages = {}
energy_usages = {}

capacity_mAh = 5.0
TDP = 290
base_idle_power = 87
voltage = 0.9

# ------------------------
# Metric Helper Functions
# ------------------------

def log_phase(test_name: str, message: str):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    logfile = f"{LOG_DIR}{os.path.basename(test_name)}.log"
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(logfile, "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")

def get_cpu_temperature():
    try:
        temps = psutil.sensors_temperatures()
        if "coretemp" in temps:
            return temps["coretemp"][0].current
        elif "cpu-thermal" in temps:
            return temps["cpu-thermal"][0].current
        else:
            return 0
    except Exception:
        return 0

def get_energy_consumption_mAh(time_elapsed_sec, power_watts):
    return (power_watts * time_elapsed_sec * 1000) / (voltage * 3600)

def get_battery_drain_percentage(time_elapsed_sec, power_watts):
    energy_mAh = get_energy_consumption_mAh(time_elapsed_sec, power_watts)
    return (energy_mAh / capacity_mAh) * 100

def measure_memory():
    me = psutil.Process(os.getpid())
    total_rss = me.memory_info().rss
    for child in me.children(recursive=True):
        try:
            total_rss += child.memory_info().rss
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return total_rss / (1024 * 1024)

def memory_monitor(interval=0.1):
    global peak_memory_usage
    while not stop_monitoring.is_set():
        current_mem = measure_memory()
        if current_mem > peak_memory_usage:
            peak_memory_usage = current_mem
        time.sleep(interval)

def get_disk_space():
    try:
        st = os.statvfs("./")
        used = (st.f_blocks - st.f_bfree) * st.f_frsize
        return used / (1024 * 1024)
    except Exception:
        return 0

def start_metric(test_name, step):
    global monitor_thread, stop_monitoring
    stop_monitoring.clear()
    monitor_thread = threading.Thread(target=memory_monitor, daemon=True)
    monitor_thread.start()
    initial_cpu = psutil.cpu_percent(interval=0.5)
    initial_temp = get_cpu_temperature()
    disk_initial = get_disk_space()
    return initial_cpu, initial_temp, disk_initial

def stop_metric(cnt, test_name, step, initial_cpu, initial_temp, time_elapsed, disk_initial):
    global monitor_thread, peak_memory_usage, stop_monitoring
    stop_monitoring.set()
    if monitor_thread is not None:
        monitor_thread.join()

    final_cpu = psutil.cpu_percent(interval=0.5)
    final_temp = get_cpu_temperature()
    cpu_usage = final_cpu  # avoid redundant calls
    power_watts = ((cpu_usage / 100) * TDP) + base_idle_power
    battery_drainage = get_battery_drain_percentage(time_elapsed, power_watts)

    timmings[step] = time_elapsed
    memory_usages[step] = peak_memory_usage
    temperatures[step] = max(final_temp - initial_temp, 0)
    disk_usages[step] = max(get_disk_space() - disk_initial, 0)
    energy_usages[step] = get_energy_consumption_mAh(time_elapsed, power_watts)
    battery_drain[step] = battery_drainage

def write_csv_row(apk_name):
    row = [
        apk_name,
        timmings.get("testing", 0),
        memory_usages.get("testing", 0),
        temperatures.get("testing", 0),
        energy_usages.get("testing", 0),
        disk_usages.get("testing", 0)
    ]
    with open(output_csv_file, "a", newline="") as csvfile:
        csv.writer(csvfile).writerow(row)

def reset_metrics():
    timmings.clear()
    memory_usages.clear()
    temperatures.clear()
    battery_drain.clear()
    disk_usages.clear()
    energy_usages.clear()

# ========================
# PICKLE TESTING SECTION
# ========================

def load_pickle(path, compressed=False):
    if not os.path.exists(path):
        print(f"[WARN] Missing pickle file: {path}")
        return None
    try:
        if compressed:
            with gzip.open(path, "rb") as f:
                return pickle.load(f)
        else:
            with open(path, "rb") as f:
                return pickle.load(f)
    except Exception as e:
        print(f"[ERROR] Failed to load pickle {path}: {e}")
        return None

def run_inference(pickle_path):
    """Runs similarity-based inference using provided pickle data."""
    import pandas as pd

    print(f"[INFO] Running inference for: {pickle_path}")
    be_data = load_pickle('./MAPAS/output/be_jacaard_score.pickle')
    data = load_pickle('./MAPAS/output/jacaard_score.pickle')
    be_feature_acg = load_pickle('./MAPAS/output_data/be_feature_acg.pickle', compressed=True)
    mal_feature_acg = load_pickle('./MAPAS/output_data/mal_feature_acg.pickle', compressed=True)

    if any(x is None for x in (be_data, data, be_feature_acg, mal_feature_acg)):
        print("[WARN] One or more reference files missing or failed to load. Skipping inference.")
        return 0, 0, 0, 0

    be_folder = './MAPAS/data/be/'
    mal_folder = './MAPAS/data/mal/'
    test_data = load_pickle(pickle_path, compressed=True)
    if test_data is None or test_data.empty:
        print(f"[WARN] Empty or invalid pickle: {pickle_path}")
        return 0, 0, 0, 0

    # Guard against missing columns
    if not {0, 'class'}.issubset(test_data.columns):
        print(f"[WARN] Pickle {pickle_path} missing expected columns.")
        return 0, 0, 0, 0

    X = test_data.drop(columns=[0, 'class'])
    X = X.map(lambda v: v if v not in [0, '0'] else np.nan).dropna(axis=1, how='all').values.tolist()
    if len(X) == 0:
        print(f"[WARN] No usable data in pickle: {pickle_path}")
        return 0, 0, 0, 0

    be_score_be = be_data['be_score_be'].values
    mal_score_be = be_data['mal_score_be'].values
    be_score = data['be_score'].values
    mal_score = data['mal_score'].values

    be_aver = np.mean(be_score)
    mal_aver = np.mean(mal_score)
    aver = (mal_aver + be_aver) / 2
    be_aver_be = np.mean(be_score_be)
    mal_aver_be = np.mean(mal_score_be)
    aver_be = (mal_aver_be + be_aver_be) / 2

    tokenized_doc1 = be_feature_acg
    tokenized_doc3 = mal_feature_acg
    be_target = os.listdir(be_folder)
    mal_target = os.listdir(mal_folder)

    be_cnt = 0
    mal_cnt = 0

    # Prevent IndexError when X is shorter than targets
    be_limit = min(len(be_target), len(X))
    mal_limit = min(len(mal_target), max(0, len(X) - len(be_target)))

    for i in range(be_limit):
        intersection_be = set(tokenized_doc1).intersection(set(X[i]))
        intersection = set(tokenized_doc3).intersection(set(X[i]))
        be_score_be_val = len(intersection_be) / len(tokenized_doc1)
        be_score_val = len(intersection) / len(tokenized_doc3)
        if float(be_score_be_val) < float(aver_be) and float(be_score_val) >= float(aver):
            be_cnt += 1

    for i in range(len(be_target), len(be_target) + mal_limit):
        intersection_be = set(tokenized_doc1).intersection(set(X[i]))
        intersection = set(tokenized_doc3).intersection(set(X[i]))
        mal_score_be_val = len(intersection_be) / len(tokenized_doc1)
        mal_score_val = len(intersection) / len(tokenized_doc3)
        if float(mal_score_be_val) >= float(aver_be) and float(mal_score_val) < float(aver):
            mal_cnt += 1

    if any(x is None for x in (be_data, data, be_feature_acg, mal_feature_acg)):
        print("[WARN] One or more reference files missing or failed to load. Skipping inference.")
        return 0, 0, 0, 0

    be_accuracy = be_cnt / len(be_target)
    mal_accuracy = mal_cnt / len(mal_target)
    TP = mal_accuracy
    FP = 1 - be_accuracy
    TN = be_accuracy
    FN = 1 - TP

    precision = TP / (TP + FP + 1e-9)
    recall = TP / (TP + FN + 1e-9)
    accuracy = (TP + TN) / (TP + FN + FP + TN + 1e-9)
    f1 = 2 * ((precision * recall) / (precision + recall + 1e-9))

    print(f"Precision : {precision:.4f}")
    print(f"Recall : {recall:.4f}")
    print(f"Accuracy : {accuracy:.4f}")
    print(f"F1 : {f1:.4f}")

    return precision, recall, accuracy, f1

# ========================
# MAIN ENTRY POINT
# ========================

def main():
    if len(sys.argv) < 2:
        print("Usage: python testing_pickle.py <path_to_pickle>")
        sys.exit(1)

    pickle_path = sys.argv[1]
    apk_name = os.path.basename(os.path.dirname(pickle_path))
    reset_metrics()

    initial_cpu, initial_temp, disk_initial = start_metric(apk_name, "testing")
    start_time = time.time()
    log_phase(apk_name, "Testing started")

    precision, recall, accuracy, f1 = run_inference(pickle_path)

    time_elapsed = time.time() - start_time
    log_phase(apk_name, "Testing stopped")
    stop_metric(1, apk_name, "testing", initial_cpu, initial_temp, time_elapsed, disk_initial)
    write_csv_row(apk_name)

    print(f"\n[METRICS SUMMARY]")
    print(f"Time(s): {time_elapsed:.2f}")
    print(f"Memory(MB): {memory_usages.get('testing', 0):.2f}")
    print(f"Temp(°C): {temperatures.get('testing', 0):.2f}")
    print(f"Battery Drain(%): {battery_drain.get('testing', 0):.2f}")
    print(f"Energy(mAh): {energy_usages.get('testing', 0):.4f}")
    print(f"Disk Usage(MB): {disk_usages.get('testing', 0):.2f}")

    print("\n--- PRINTING FOR RUNNER ---")
    print(f"Precision : {precision}")
    print(f"Recall : {recall}")
    print(f"Accuracy : {accuracy}")
    print(f"F1 : {f1}")

if __name__ == "__main__":
    main()
