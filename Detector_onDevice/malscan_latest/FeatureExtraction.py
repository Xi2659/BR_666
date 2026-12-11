import networkx as nx
import time
import argparse
import csv
from collections import defaultdict
import glob
import psutil
import os
import zipfile
from multiprocessing import Pool, cpu_count
from functools import partial
import sys
import math
import shutil
import threading
import logging

cur_type = "class"

output_csv_file = f"apk_{cur_type.upper()}_FEATURE_metrics.csv"

monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature=0
sampling_interval = 0.1
measure_duration = 10
baseline_time, baseline_energy_avg, baseline_energy_trap=0,0,0
feature_path=f"feat{cur_type}"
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

def initialize_csv():
    if not os.path.exists(output_csv_file):
        header = [
            "APK Name", "CG Extraction Time", "Total Time",
            "Feature Extraction Memory",
            "Feature Extraction Memory %",
            "Feature Extraction RAM %",
            "Feature Extraction Temperature",
            "Feature Extraction Battery",
            "Feature Extraction CPU",
            "Feature Extraction Energy",
            "Feature Extraction Total Energy",
            "Feature Extraction Net Energy"
        ]
        with open(output_csv_file, "w", newline="") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(header)

# --------------------------------------- # 
# to change
def log_phase(apk_name: str, message: str):
    """Log phase markers to the APK-specific log file."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    logfile = f"apk_logs/{apk_name}.log"
    with open(logfile, "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")
        
    
        
# --------------------------------------- # 
logging.basicConfig(filename="energy_log.txt", level=logging.INFO, format="%(asctime)s - %(message)s")

# Battery measurement functions
voltage_path = "/sys/class/power_supply/battery/voltage_now"
current_path = "/sys/class/power_supply/battery/current_now"
temperature_path = "/sys/class/power_supply/battery/temp"

# --------------------------------------- # 

def read_value(path):
    with open(path, "r") as f:
        return int(f.read().strip())

def get_disk_space():
    """Returns used and free space in bytes for the given path (default: root)"""
    total, used, free = shutil.disk_usage(feature_path)
    return used/1000000
    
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

    # net_energy_avg = energy_consumed_avg - (time_elapsed * baseline_energy_avg / baseline_time)
    net_energy_trap = energy_consumed_trap - (time_elapsed * baseline_energy_trap / max(baseline_time, 1e-6))
    # temp_final = get_temperature()
    # temp_change=temp_final-temp_initial
    # memory_change=memory_final-memory_initial
    disk_usages[step]=get_disk_space()-disk_initial
    temperatures[step]=max(peak_temperature-temp_initial,0)
    memory_usages[step]=max((peak_memory_usage-memory_initial)/1024*1024,0)
    battery_drainage=battery_drain_percentage(net_energy_trap)
    battery_drain[step]=max(battery_drainage,0)
    # cpu_changes[step]=max(round(final_cpu , 5)-initial_cpu,0)
    energy_usages[step]= max(energy_consumed_avg,0)


def write_csv_row(apk_name):
    row = [
        apk_name,
        timmings.get("feature_extraction", 0),
        timmings.get("total", 0),
        memory_usages.get("feature_extraction", 0),
        temperatures.get("feature_extraction", 0),
        battery_drain.get("feature_extraction", 0),
        energy_usages.get("feature_extraction", 0),
        disk_usages.get("feature_extraction", 0)
    ]
    with open(output_csv_file, "a", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(row)


def callgraph_extraction(file):
    CG = nx.read_gexf(file)
    return CG

def extract_features(file, sensitive_apis, centrality_func):
    sha256 = os.path.basename(file).split('.')[0]

    CG = callgraph_extraction(file)

    temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()
    # apk_name = app_path.split("/")[-1].replace(".apk", "")
    log_phase(sha256, "feature_extraction")
    time.sleep(2)
    start_time = time.perf_counter()

    node_centrality = centrality_func(CG)
    
    end_time = time.perf_counter()
    log_phase(sha256, "feature_extraction ended")
    stop_metric("feature_extraction",temp_initial,memory_initial,disk_initial,end_time-start_time,stop_event,sampler_thread,samples)
    timmings["feature_extraction"]=end_time-start_time

    timmings["total"] = timmings["feature_extraction"]

    vector = [node_centrality.get(api, 0) for api in sensitive_apis]

    write_csv_row(sha256)  # Log metrics

    return (sha256, vector)

def obtain_sensitive_apis(file):
    with open(file, 'r') as f:
        return [line.strip() for line in f if line.strip()]

def obtain_dataset(dataset_path, centrality_type, sensitive_apis):
    Vectors, Labels = [], []

    apps_b = glob.glob(os.path.join(dataset_path, 'benign', '*.gexf'))
    apps_m = glob.glob(os.path.join(dataset_path, 'malware', '*.gexf'))

    centrality_map = {
        'degree': nx.degree_centrality,
        'katz': nx.katz_centrality,
        'closeness': nx.closeness_centrality,
        'harmonic': nx.harmonic_centrality
    }

    if centrality_type not in centrality_map:
        raise ValueError('Invalid centrality type')

    centrality_func = centrality_map[centrality_type]

    for f in apps_b:
        Vectors.append(extract_features(f, sensitive_apis, centrality_func))
        Labels.append(0)
    for f in apps_m:
        Vectors.append(extract_features(f, sensitive_apis, centrality_func))
        Labels.append(1)

    return Vectors, Labels

def obtain_dataset_single(apk_path, dataset_path, centrality_type, sensitive_apis):
    Vectors, Labels = [], []

    apps_b = glob.glob(os.path.join(dataset_path, 'benign', '*.gexf'))
    apps_m = glob.glob(os.path.join(dataset_path, 'malware', '*.gexf'))
    
    centrality_map = {
        'degree': nx.degree_centrality,
        'katz': nx.katz_centrality,
        'closeness': nx.closeness_centrality,
        'harmonic': nx.harmonic_centrality
    }

    if centrality_type not in centrality_map:
        raise ValueError('Invalid centrality type')

    centrality_func = centrality_map[centrality_type]

    print(f"apk_path: {apk_path}")
    
    for f in apps_b:
        print(os.path.basename(f).split(".")[0])
        if os.path.basename(f).split(".")[0] != apk_path:
            continue
        Vectors.append(extract_features(f, sensitive_apis, centrality_func))
        Labels.append(0)
        
    for f in apps_m:
        if os.path.basename(f).split(".")[0] != apk_path:
            continue
        Vectors.append(extract_features(f, sensitive_apis, centrality_func))
        Labels.append(1)

    return Vectors, Labels

def parseargs():
    parser = argparse.ArgumentParser(description='Malware Detection with metrics and centrality.')
    parser.add_argument('-a', '--apk', required=False, help='APK file to analyze.')
    parser.add_argument('-d', '--dir', required=True, help='Dataset directory with benign and malware subdirs.')
    parser.add_argument('-o', '--output', required=True, help='Output directory for feature CSV.')
    parser.add_argument('-c', '--centrality', required=True, help='Centrality type: degree, katz, closeness, harmonic.')
    return parser.parse_args()

def main():
    initialize_csv()

    args = parseargs()
    sensitive_apis = obtain_sensitive_apis('sensitive_apis.txt')

    if not args.apk:
        Vectors, Labels = obtain_dataset(args.dir, args.centrality, sensitive_apis)
    else:
        Vectors, Labels = obtain_dataset_single(args.apk, args.dir, args.centrality, sensitive_apis)

    output_csv = os.path.join(args.output, f"{args.centrality}_{args.dir}_features.csv")
    if not os.path.exists(output_csv):
        with open(output_csv, 'w') as f:
            csv.writer(f).writerow(['SHA256'] + sensitive_apis + ['Label'])
    
    feature_csv = []
    for i, (sha256, vector) in enumerate(Vectors):
        feature_csv.append([sha256] + vector + [Labels[i]])

    with open(output_csv, 'a', newline='') as f:
        csv.writer(f).writerows(feature_csv)

if __name__ == '__main__':
    main()

