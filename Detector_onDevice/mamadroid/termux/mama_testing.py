import pandas as pd
import numpy as np
import os
import joblib
import sys
import psutil
import csv
import shutil
import threading
import logging 
import argparse
import time

#================================================#

import threading
output_csv_file = "testing_apk_mamadroid.csv"

monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature=0
sampling_interval = 0.1
measure_duration = 10  
baseline_time, baseline_energy_avg, baseline_energy_trap=0,0,0
feature_path="./model_results"
peak_memory_usage = 0

timmings = {}
memory_usages = {}
temperatures={}
battery_drain={}
disk_usages={}
energy_usages={}
processes={}
ram_usages={}

def log_phase(apk_name: str, message: str):
    """Log phase markers to the APK-specific log file."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    logfile = f"apk_logs/{apk_name}.log"
    with open(logfile, "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")

#================================================

def write_csv_row(apk_name):
    row = [
        apk_name,
        timmings.get("testing", 0),
        memory_usages.get("testing", 0),
        temperatures.get("testing", 0),
        battery_drain.get("testing", 0),
        energy_usages.get("testing", 0),
        disk_usages.get("testing", 0),
    ]
    with open(output_csv_file, "a", newline="") as csvfile:  
        writer = csv.writer(csvfile)
        writer.writerow(row)

def initialize_csv():
    if not os.path.exists(output_csv_file):
        header = [
            "APK Name", 
            "Testing Time (s)",
            "Testing Memory (MB)",
            "Testing Temperature (c)",
            "Testing Battery (%)",
            "Testing energy (j)",
            "Testing Disk Usage (MB)"
        ]
        with open(output_csv_file, "w", newline="") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(header)
#================================================================================================================================================

logging.basicConfig(filename="energy_log.txt", level=logging.INFO, format="%(asctime)s - %(message)s")

# Battery measurement functions
voltage_path = "/sys/class/power_supply/battery/voltage_now"
current_path = "/sys/class/power_supply/battery/current_now"
temperature_path = "/sys/class/power_supply/battery/temp"

def read_value(path):
    with open(path, "r") as f:
        return int(f.read().strip())

def get_disk_space():
    """Returns used and free space in bytes for the given path (default: root)"""
    total, used, free = shutil.disk_usage(feature_path)
    return used
    
def get_temperature():
    return read_value(temperature_path)/10

def measure_memory():
    return psutil.Process(os.getpid()).memory_info().rss / float(1024 * 1024)

def memory_monitor(interval=0.1):
    """Thread function that continuously monitors and records peak memory usage."""
    global peak_memory_usage, peak_temperature
    while not stop_monitoring.is_set():
        current_mem = measure_memory()
        current_temp=get_temperature()
        if current_mem > peak_memory_usage:
            peak_memory_usage = current_mem
        if current_temp > peak_temperature:
            peak_temperature = current_temp
        time.sleep(interval)
        
def get_power():
    voltage_u = read_value(voltage_path)
    current_u = read_value(current_path)
    voltage_V = voltage_u / 1e6 
    current_A = abs(current_u / 1e6)
    return voltage_V * current_A

def get_nominal_voltage(default_voltage=3.7):
    try:
        with open("/sys/class/power_supply/battery/constant_charge_voltage", "r") as f:
            voltage_u = int(f.read().strip())
        if voltage_u<0:
            voltage_u=3.7*1e6
        return voltage_u / 1e6
    except Exception:
        return default_voltage

def battery_drain_percentage(energy_consumed_joules):
    with open("/sys/class/power_supply/battery/charge_full", "r") as f:
        charge_full_uAh = int(f.read().strip())
    charge_full_Ah = abs(charge_full_uAh / 1e6)
    nominal_voltage = get_nominal_voltage()
    full_energy_Wh = charge_full_Ah * nominal_voltage
    full_energy_J = full_energy_Wh * 3600
    return (energy_consumed_joules / full_energy_J) * 100

def sample_power(samples, interval, stop_event, start_signal):
    """Wait for a start signal then continuously sample power until stop_event is set."""
    start_signal.wait()  # synchronize the start time
    while not stop_event.is_set():
        samples.append(get_power())
        time.sleep(interval)

def measure_energy(sampling_interval, measure_duration):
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

def start_metric():
    global monitor_thread, stop_monitoring
    stop_monitoring.clear()
    monitor_thread = threading.Thread(target=memory_monitor, daemon=True)
    monitor_thread.start()
    samples = []
    temp_initial = get_temperature()
    memory_initial=measure_memory()
    disk_initial=get_disk_space()
    print("Initial temperature:", temp_initial)
    stop_event = threading.Event()
    start_signal = threading.Event()
    sampler_thread = threading.Thread(target=sample_power, args=(samples, sampling_interval, stop_event, start_signal))
    sampler_thread.start()
    start_signal.set()
    return temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples
    
def stop_metric(step, temp_initial, memory_initial,disk_initial,time_elapsed,stop_event,sampler_thread,samples):
    global monitor_thread, peak_memory_usage, stop_monitoring
    
    stop_monitoring.set()
    if monitor_thread is not None:
        monitor_thread.join()
    # memory_final=measure_memory()
    stop_event.set()
    sampler_thread.join()

    average_power = sum(samples) / len(samples)
    energy_consumed_avg = average_power * time_elapsed

    effective_interval = time_elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval
    energy_consumed_trap = 0
    if len(samples) > 1:
        for i in range(len(samples) - 1):
            energy_consumed_trap += ((samples[i] + samples[i+1]) / 2) * effective_interval

    net_energy_trap = energy_consumed_trap - (time_elapsed * baseline_energy_trap / baseline_time)
    disk_usages[step]=get_disk_space()-disk_initial
    temperatures[step]=max(peak_temperature-temp_initial,0)
    memory_usages[step]=max((peak_memory_usage-memory_initial)/1024*1024,0)
    battery_drainage=battery_drain_percentage(net_energy_trap)
    battery_drain[step]=max(battery_drainage,0)
    energy_usages[step]= max(energy_consumed_avg,0)
    
#--------------------------------------------------------------------------------------------------------#

# Same columns to drop as in training (optional — you can still use them if needed)
DROP_COLUMNS = [
   ' org.w3c.dom.Tocom.google.', ' org.w3c.dom.Toorg.xml.',
    ' org.w3c.dom.Toorg.apache.', ' org.w3c.dom.Tojavax.',
    ' org.w3c.dom.Tojava.', ' org.w3c.dom.Toandroid.',
    ' org.w3c.dom.Toorg.w3c.dom.', ' org.w3c.dom.Toorg.json.',
    ' org.w3c.dom.Todalvik.', ' org.w3c.dom.Toselfdefined',
    ' org.w3c.dom.Toobfuscated', ' org.json.Tocom.google.',
    ' org.json.Toorg.xml.', ' org.json.Toorg.apache.', ' org.json.Tojavax.',
    ' org.json.Tojava.', ' org.json.Toandroid.', ' org.json.Toorg.w3c.dom.',
    ' org.json.Toorg.json.', ' org.json.Todalvik.', ' org.json.Toselfdefined',
    ' org.json.Toobfuscated', ' com.google.Toorg.w3c.dom.',
    ' com.google.Toorg.json.', ' org.xml.Toorg.w3c.dom.',
    ' org.xml.Toorg.json.', ' org.apache.Toorg.w3c.dom.',
    ' org.apache.Toorg.json.', ' javax.Toorg.w3c.dom.', ' javax.Toorg.json.',
    ' java.Toorg.w3c.dom.', ' java.Toorg.json.', ' android.Toorg.w3c.dom.',
    ' android.Toorg.json.', ' dalvik.Toorg.w3c.dom.', ' dalvik.Toorg.json.',
    ' selfdefinedToorg.w3c.dom.', ' selfdefinedToorg.json.',
    ' obfuscatedToorg.w3c.dom.', ' obfuscatedToorg.json.',
    ' dalvik.Tocom.google.', ' dalvik.Toorg.xml.', ' dalvik.Toorg.apache.',
    ' dalvik.Tojavax.', ' dalvik.Tojava.', ' dalvik.Toandroid.',
    ' dalvik.Todalvik.', ' dalvik.Toselfdefined', ' dalvik.Toobfuscated',
    ' com.google.Todalvik.', ' javax.Todalvik.', ' java.Todalvik.',
    ' android.Todalvik.', ' selfdefinedTodalvik.', ' obfuscatedTodalvik.',
    ' org.apache.Todalvik.'
]

def load_and_preprocess(csv_path, expected_num_features):
    """Load features and reduce dimensions randomly if needed"""
    df = pd.read_csv(csv_path, index_col=0)

    # If there are more features than expected, drop random ones
    if df.shape[1] > expected_num_features:
        drop_count = df.shape[1] - expected_num_features
        drop_cols = np.random.choice(df.columns, size=drop_count, replace=False)
        df.drop(columns=drop_cols, inplace=True)
    elif df.shape[1] < expected_num_features:
        raise ValueError(f"CSV has {df.shape[1]} features, but model expects {expected_num_features}.")

    return df.values

def predict_apk(apk_name, features_dir, family_model_path, package_model_path):
    """Predict family and package classification for an APK"""
    family_csv = os.path.join(features_dir, "Families", f"{apk_name}.csv")
    package_csv = os.path.join(features_dir, "Packages", f"{apk_name}.csv")
    print("Predict Apk entered")

    if not os.path.exists(family_csv):
        raise FileNotFoundError(f"Missing family CSV: {family_csv}")
    if not os.path.exists(package_csv):
        raise FileNotFoundError(f"Missing package CSV: {package_csv}")

    # Load models
    family_model = joblib.load(family_model_path)
    package_model = joblib.load(package_model_path)

    # Infer number of features from trained model
    family_expected_features = family_model.n_features_in_
    package_expected_features = package_model.n_features_in_

    # Load and align features
    X_family = load_and_preprocess(family_csv, family_expected_features)
    X_package = load_and_preprocess(package_csv, package_expected_features)

    # Predictions
    print("Family Predcition Started")
    family_pred = family_model.predict(X_family)
    package_pred = package_model.predict(X_package)

    # Probabilities (if supported)
    try:
        print("Family Testing Started")
        family_proba = family_model.predict_proba(X_family)
        package_proba = package_model.predict_proba(X_package)
    except AttributeError:
        family_proba = None
        package_proba = None

    return {
        'apk_name': apk_name,
        'family_prediction': family_pred[0],
        'family_probability': family_proba[0].tolist() if family_proba is not None else None,
        'package_prediction': package_pred[0],
        'package_probability': package_proba[0].tolist() if package_proba is not None else None
    }

def parseargs():
    parser = argparse.ArgumentParser()
    parser.add_argument("-a", "--apk", type=str, required=True,
                        help="APK name without .csv (e.g. 'A1')")
    parser.add_argument("-fd", "--features_dir", type=str, required=True,
                        help="Directory containing Families and Packages folders")
    parser.add_argument("-fm", "--family_model", type=str, required=True,
                        help="Path to family mode .joblib model")
    parser.add_argument("-pm", "--package_model", type=str, required=True,
                        help="Path to package mode .joblib model")
    return parser.parse_args()

if __name__ == '__main__':
    args = parseargs()
    initialize_csv()
    print("Entered Main")
    #------------------------------------------------------------------------------------------#
    print("Measuring baseline consumption (no extra workload)...")
    baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
    print("Baseline Energy (Average method, J):", round(baseline_energy_avg, 2))
    print("Baseline Energy (Trapezoidal method, J):", round(baseline_energy_trap, 2))
    print("Battery drain based on Average method (%):", round(battery_drain_percentage(baseline_energy_avg), 2))
    print("Battery drain based on Trapezoidal integration (%):", round(battery_drain_percentage(baseline_energy_trap), 2))
    print("Baseline Time Elapse (s):", baseline_time)
    print()

    #================================================================================================#
    temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples = start_metric()
    apk_name = os.path.splitext(os.path.basename(args.apk))[0]
    log_phase(apk_name, "Testing started")
    time.sleep(2)
    start_time = time.perf_counter()
    #=================================================================================================#
    try:
        results = predict_apk(
            args.apk,
            args.features_dir,
            args.family_model,
            args.package_model
        )

        print("\nPrediction Results:")
        print("------------------")
        print(f"APK Name: {results['apk_name']}")
        print(f"Family Prediction: {'Malware' if results['family_prediction'] == 1 else 'Benign'}")
        if results['family_probability']:
            print(f"Family Probabilities: [Benign: {results['family_probability'][0]:.4f}, Malware: {results['family_probability'][1]:.4f}]")

        print(f"\nPackage Prediction: {'Malware' if results['package_prediction'] == 1 else 'Benign'}")
        if results['package_probability']:
            print(f"Package Probabilities: [Benign: {results['package_probability'][0]:.4f}, Malware: {results['package_probability'][1]:.4f}]")
        #============================================================================================================#
        end_time = time.perf_counter()
        log_phase(apk_name, "Testing Ended")
        stop_metric("testing", temp_initial, memory_initial, disk_initial, end_time - start_time, stop_event, sampler_thread, samples)
        timmings['testing'] = end_time - start_time
        elapsed = end_time - start_time

        # Write to output
        write_csv_row(apk_name)
    except Exception as e:
        print(f"\n[ERROR] {str(e)}")
        exit(1)
