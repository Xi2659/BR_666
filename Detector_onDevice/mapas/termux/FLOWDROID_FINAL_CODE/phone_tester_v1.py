#!/usr/bin/env python3
import csv
import gzip
import os
import pickle
import shutil
import sys
import threading
import time
from datetime import datetime

import numpy as np
import psutil

# ========================
# PHONE METRIC MONITORING SYSTEM
# ========================

output_csv_file = "./pickle_results_metrics.csv"
LOG_DIR = "./apk_logs/"

monitor_thread = None
stop_monitoring = threading.Event()
peak_memory_usage = 0
peak_temperature = 0

timmings = {}
memory_usages = {}
temperatures = {}
battery_drain = {}
disk_usages = {}
energy_usages = {}

sampling_interval = 0.1
measure_duration = 10
baseline_time, baseline_energy_avg, baseline_energy_trap = 0, 0, 0

# ------------------------
# PHONE METRIC FUNCTIONS
# ------------------------

voltage_path = "/sys/class/power_supply/battery/voltage_now"
current_path = "/sys/class/power_supply/battery/current_now"
temperature_path = "/sys/class/power_supply/battery/temp"

def log_phase(test_name: str, message: str):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    logfile = f"{LOG_DIR}{os.path.basename(test_name)}.log"
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(logfile, "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")

def read_value(path):
    with open(path, "r") as f:
        return int(f.read().strip())

def get_disk_space():
    """Return used disk space (MB)."""
    total, used, free = shutil.disk_usage("./")
    return used / (1024 * 1024)

def get_temperature():
    return read_value(temperature_path) / 10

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
    """Continuously track peak memory and temperature."""
    global peak_memory_usage, peak_temperature
    while not stop_monitoring.is_set():
        current_mem = measure_memory()
        current_temp = get_temperature()
        if current_mem > peak_memory_usage:
            peak_memory_usage = current_mem
        if current_temp > peak_temperature:
            peak_temperature = current_temp
        time.sleep(interval)

def get_power():
    """Instantaneous power (Watts)."""
    voltage_u = read_value(voltage_path)
    current_u = read_value(current_path)
    voltage_V = voltage_u / 1e6
    current_A = abs(current_u / 1e6)
    return voltage_V * current_A

def get_nominal_voltage(default_voltage=3.7):
    try:
        with open("/sys/class/power_supply/battery/constant_charge_voltage", "r") as f:
            voltage_u = int(f.read().strip())
        if voltage_u < 0:
            voltage_u = 3.7 * 1e6
        return voltage_u / 1e6
    except Exception:
        return default_voltage
    
def battery_drain_percentage(energy_consumed_joules):
    """Convert energy consumption (J) to battery percentage drain."""
    with open("/sys/class/power_supply/battery/charge_full", "r") as f:
        charge_full_uAh = int(f.read().strip())
    charge_full_Ah = abs(charge_full_uAh / 1e6)
    nominal_voltage = get_nominal_voltage()
    full_energy_Wh = charge_full_Ah * nominal_voltage
    full_energy_J = full_energy_Wh * 3600
    return (energy_consumed_joules / full_energy_J) * 100

def sample_power(samples, interval, stop_event, start_signal):
    """Sample power values until stopped."""
    start_signal.wait()
    while not stop_event.is_set():
        samples.append(get_power())
        time.sleep(interval)

def measure_energy(sampling_interval, measure_duration):
    """Measure baseline energy usage."""
    samples = []
    stop_event = threading.Event()
    start_signal = threading.Event()
    sampler_thread = threading.Thread(target=sample_power, args=(samples, sampling_interval, stop_event, start_signal))
    sampler_thread.start()
    start_signal.set()
    start_time = time.perf_counter()
    time.sleep(measure_duration)
    end_time = time.perf_counter()
    stop_event.set()
    sampler_thread.join()

    time_elapsed = end_time - start_time
    average_power = sum(samples) / len(samples)
    energy_avg = average_power * time_elapsed
    effective_interval = time_elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval

    energy_trap = 0
    if len(samples) > 1:
        for i in range(len(samples) - 1):
            energy_trap += ((samples[i] + samples[i+1]) / 2) * effective_interval
    return time_elapsed, energy_avg, energy_trap

def start_metric(test_name, step):
    """Start metric monitoring (memory, temp, power)."""
    global monitor_thread, stop_monitoring, peak_memory_usage, peak_temperature
    stop_monitoring.clear()
    peak_memory_usage = 0
    peak_temperature = 0

    monitor_thread = threading.Thread(target=memory_monitor, daemon=True)
    monitor_thread.start()

    samples = []
    temp_initial = get_temperature()
    memory_initial = measure_memory()
    disk_initial = get_disk_space()

    stop_event = threading.Event()
    start_signal = threading.Event()
    sampler_thread = threading.Thread(target=sample_power, args=(samples, sampling_interval, stop_event, start_signal))
    sampler_thread.start()
    start_signal.set()
    return temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples

def stop_metric(cnt, test_name, step, temp_initial, memory_initial, time_elapsed, disk_initial, stop_event, sampler_thread, samples):
    """Stop metric monitoring and compute energy + memory stats."""
    global monitor_thread, stop_monitoring, peak_memory_usage, peak_temperature

    stop_monitoring.set()
    if monitor_thread is not None:
        monitor_thread.join()
    stop_event.set()
    sampler_thread.join()

    average_power = sum(samples) / len(samples)
    energy_consumed = average_power * time_elapsed

    timmings[step] = time_elapsed
    memory_usages[step] = peak_memory_usage
    temperatures[step] = max(peak_temperature - temp_initial, 0)
    disk_usages[step] = max(get_disk_space() - disk_initial, 0)
    energy_usages[step] = energy_consumed
    battery_drain[step] = battery_drain_percentage(energy_consumed)

def write_csv_row(apk_name):
    """Append collected metrics to CSV."""
    row = [
        apk_name,
        timmings.get("testing", 0),
        memory_usages.get("testing", 0),
        temperatures.get("testing", 0),
        battery_drain.get("testing", 0),
        energy_usages.get("testing", 0),
        disk_usages.get("testing", 0)
    ]
    with open(output_csv_file, "a", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(row)

def reset_metrics():
    """Clear all metric records."""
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

    print("Measuring baseline phone energy...")
    global baseline_time, baseline_energy_avg, baseline_energy_trap
    baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
    print(f"Baseline Energy (J): {round(baseline_energy_trap, 2)}")

    temp_i, mem_i, disk_i, stop_ev, samp_thr, samples = start_metric(apk_name, "testing")
    start_time = time.time()
    log_phase(apk_name, "Testing started")

    precision, recall, accuracy, f1 = run_inference(pickle_path)

    time_elapsed = time.time() - start_time
    log_phase(apk_name, "Testing stopped")
    stop_metric(1, apk_name, "testing", temp_i, mem_i, time_elapsed, disk_i, stop_ev, samp_thr, samples)
    write_csv_row(apk_name)

    print(f"\n[METRICS SUMMARY]")
    print(f"Time(s): {time_elapsed:.2f}")
    print(f"Memory(MB): {memory_usages.get('testing', 0):.2f}")
    print(f"Temp(°C): {temperatures.get('testing', 0):.2f}")
    print(f"Battery Drain(%): {battery_drain.get('testing', 0):.2f}")
    print(f"Energy(J): {energy_usages.get('testing', 0):.4f}")
    print(f"Disk Usage(MB): {disk_usages.get('testing', 0):.2f}")

    print("\n--- PRINTING FOR RUNNER ---")
    print(f"Precision : {precision}")
    print(f"Recall : {recall}")
    print(f"Accuracy : {accuracy}")
    print(f"F1 : {f1}")

if __name__ == "__main__":
    main()
