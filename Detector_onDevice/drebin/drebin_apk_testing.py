import time
import psutil
import joblib
import pandas as pd
import numpy as np
import os
# from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
import CommonModules as CM
import pickle
import dill
import sys
from datetime import datetime
import threading
import csv

from os.path import dirname, join, abspath
import csv
import subprocess
import shutil
import psutil, argparse, logging

output_csv_file = join(dirname(__file__),"apk_results_testing.csv")
sys.path.append(abspath(dirname(__file__)))

monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature=0
sampling_interval = 0.1
measure_duration = 2
baseline_time, baseline_energy_avg, baseline_energy_trap=0,0,0
peak_memory_usage = 0

timmings = {}
memory_usages = {}
temperatures={}
battery_drain={}
cpu_changes={}
disk_usages={}
energy_usages={}
processes={}
ram_usages={}
runNo=0

def log_phase(apk_name: str, message: str):
    """Log phase markers to the APK-specific log file with high-precision timestamp."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]  # Up to milliseconds
    print(apk_name)
    logfile = f"apk_logs/testing/{apk_name.split('.')[0]}_{runNo}.log"
    with open(join(dirname(__file__),logfile), "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")

#========================================================================================================================================

def write_csv_row(apk_name):
    row = [
        apk_name,
        timmings.get("testing", 0),
        memory_usages.get("testing", 0),
        temperatures.get("testing", 0),
        battery_drain.get("testing", 0),
        energy_usages.get("testing", 0),
    ]
    with open(output_csv_file, "a", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(row)

def reset_metrics():
    """Clears all global dictionaries to reset data for a new APK."""
    timmings.clear()
    memory_usages.clear()
    temperatures.clear()
    battery_drain.clear()
    cpu_changes.clear()
    energy_usages.clear()
    processes.clear()
    ram_usages.clear()

#========================================================================================================================================
voltage_path = "/sys/class/power_supply/battery/voltage_now"
current_path = "/sys/class/power_supply/battery/current_now"
temp_path ="/sys/class/power_supply/battery/temp"
const_charge_voltage="/sys/class/power_supply/battery/constant_charge_voltage"
charge_full_path="/sys/class/power_supply/battery/charge_full"


def run_su_command(command):
    try:
        result = subprocess.check_output(["su", "-c", command], stderr=subprocess.STDOUT)
        return result.decode("utf-8").strip()
    except subprocess.CalledProcessError as e:
        print(f"Error running command '{command}': {e.output.decode('utf-8')}")
        return None

def check_root_access():
    test_command = "ls /sys/class/power_supply/battery/"
    return run_su_command(test_command) is not None

def get_disk_space():
    """Returns used and free space in bytes for the given path (default: root)"""
    feature_path='/'
    total, used, free = shutil.disk_usage(feature_path)
    return used

def read_value(path):
    command = f"cat {path}"
    output = run_su_command(command)
    return int(output.strip()) if output is not None else None

def get_temperature():
    return read_value(temp_path)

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
    voltage_V = abs(voltage_u / 1e6)
    current_A = abs(current_u / 1e6)
    return voltage_V * current_A
def get_nominal_voltage(default_voltage=3.7):
    try:
        voltage_u = read_value("/sys/class/power_supply/battery/constant_charge_current")
        if voltage_u<=0:
            voltage_u=3.7*1e6
        return voltage_u / 1e6
    except Exception:
        return default_voltage

def battery_drain_percentage(energy_consumed_joules):
#     with open("/sys/class/power_supply/battery/charge_full", "r") as f:
#         charge_full_uAh = int(f.read().strip())
    charge_full_uAh = read_value("/sys/class/power_supply/battery/charge_full")
    charge_full_Ah = abs(charge_full_uAh / 1e6)
    nominal_voltage = get_nominal_voltage()
    full_energy_Wh = charge_full_Ah * nominal_voltage
    full_energy_J = full_energy_Wh * 3600
    return (energy_consumed_joules / full_energy_J) * 100



def sample_power(samples, interval, stop_event, start_signal):
    start_signal.wait()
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
    print(len(samples))
    print("Measure Energy")
    average_power = sum(samples) / len(samples)
    print("printing average power")
    print(average_power)
    energy_avg = average_power * time_elapsed

    effective_interval = time_elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval
    energy_trap = 0
    if len(samples) > 1:
        for i in range(len(samples) - 1):
            energy_trap += ((samples[i] + samples[i+1]) / 2) * effective_interval

    return time_elapsed, energy_avg, energy_trap


def measure_memory():
    return psutil.Process(os.getpid()).memory_info().rss / float(1024 * 1024)

# def get_cpu_usage():

#     return psutil.Process(os.getpid()).cpu_percent()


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

def stop_metric(cnt, step, temp_initial, memory_initial,disk_initial,time_elapsed,stop_event,sampler_thread,samples):
    global monitor_thread, peak_memory_usage, stop_monitoring,baseline_time

    stop_monitoring.set()
    if monitor_thread is not None:
        monitor_thread.join()
    # memory_final=measure_memory()
    stop_event.set()
    sampler_thread.join()
    print(len(samples))

    average_power = sum(samples) / len(samples)
    energy_consumed_avg = average_power * time_elapsed
    print("energy_consumed_average",energy_consumed_avg)
    effective_interval = time_elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval
    energy_consumed_trap = 0
    if len(samples) > 1:
        for i in range(len(samples) - 1):
            energy_consumed_trap += ((samples[i] + samples[i+1]) / 2) * effective_interval

    # net_energy_avg = energy_consumed_avg - (time_elapsed * baseline_energy_avg / baseline_time)
    print(baseline_time)
    if(baseline_time==0):
        baseline_time=1
    net_energy_trap = energy_consumed_trap - (time_elapsed * baseline_energy_trap / baseline_time)
    if cnt==1:
        disk_usages[step]=get_disk_space()-disk_initial
        temperatures[step]=max(peak_temperature-temp_initial,0)
        memory_usages[step]=max((peak_memory_usage-memory_initial)/1024*1024,0)
        battery_drainage=battery_drain_percentage(net_energy_trap)
        battery_drain[step]=max(battery_drainage,0)

        energy_usages[step]= max(energy_consumed_avg,0)
    else:
        disk_usages[step]=get_disk_space()-disk_initial
        temperatures[step]=max(peak_temperature-temp_initial,0)
        memory_usages[step]=max((peak_memory_usage-memory_initial)/1024*1024,0)
        battery_drainage=battery_drain_percentage(net_energy_trap)
        battery_drain[step]=max(battery_drainage,0)
        energy_usages[step]= max(energy_consumed_avg,0)



def load_samples_from_text_file(file_path):
    full_path=join(dirname(__file__), file_path)
    with open(full_path, 'r') as file:
        samples = [line.strip() for line in file.readlines()]
    return samples


# Load vectorizer and model

vectorizer_path=join(dirname(__file__), "drebin_vectorizer_new.pkl")
svm_path=join(dirname(__file__), "drebin_svm.pkl")

import testing_metric_helper as tmh

def infer_and_evaluate(apk_data_file_path):
    print(vectorizer_path)
    with open(vectorizer_path, "rb") as vec_file:
        FeatureVectorizer = dill.load(vec_file)
    print(type(FeatureVectorizer))
    print(sorted([m for m in dir(FeatureVectorizer) if callable(getattr(FeatureVectorizer, m, None)) and not m.startswith('_')]))
    FeatureVectorizer.input = 'content'

    with open(svm_path, 'rb') as model_file:
        clf = dill.load(model_file)
    print(apk_data_file_path)
    apk_data_lines = load_samples_from_text_file(apk_data_file_path)
    print(len(apk_data_lines))
    print(apk_data_lines)
    doc = "\n".join(apk_data_lines)
    full_path=join(dirname(__file__), apk_data_file_path)
    x_test = FeatureVectorizer.transform([doc])
    print(x_test)
    y_predict = clf.predict(x_test)
    print(y_predict)
    # Optional: print predictions
    val=0
    for i, pred in enumerate(y_predict):
        print(f"Sample {i + 1}: Prediction = {pred}")

        tmh.add_apk_output(apk_data_file_path,pred)

def main(apk_data_file,rNo):
    print("Measuring baseline consumption (no extra workload)...")
    baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
    print("Baseline Energy (Trapezoidal method, J):", round(baseline_energy_trap, 2))
    print("Battery drain based on Trapezoidal integration (%):", round(battery_drain_percentage(baseline_energy_trap), 2))
    print("Baseline Time Elapse (s):", baseline_time)
    global runNo
    runNo=rNo
    print(apk_data_file)
    print(runNo)

#     apk_data_file = sys.argv[1]
    temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()
    start_time = time.time()
    log_phase(apk_data_file,"Testing started")
    infer_and_evaluate(apk_data_file)
    log_phase(apk_data_file,"Testing Ended")
    time_elapsed=time.time() - start_time
    timmings["testing"]=time_elapsed
    stop_metric(1,"testing",temp_initial,memory_initial,disk_initial,time_elapsed,stop_event,sampler_thread,samples)

    write_csv_row(os.path.basename(apk_data_file).replace(".data", ""))
    # reset_metrics()
    print("APK testing completed.")
