import networkx as nx
from collections import defaultdict
import time
import os
from androguard.misc import AnalyzeAPK
import argparse
import glob
from multiprocessing import Pool, cpu_count
from functools import partial
import zipfile
import sys
import math
import psutil
import csv
import shutil
import threading
import logging

# --------------------------------------- # 

cur_type = "class"

output_csv_file = f"{cur_type}_apk_results.csv"

monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature=0
sampling_interval = 0.1
measure_duration = 10
baseline_time, baseline_energy_avg, baseline_energy_trap=0,0,0
feature_path=f"./cg{cur_type}/benign"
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

# --------------------------------------- # 
# to change
def log_phase(apk_name: str, message: str):
    """Log phase markers to the APK-specific log file."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    logfile = f"apk_logs/{apk_name}.log"
    with open(logfile, "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")
        
        
def write_csv_row(apk_name):
    row = [
        apk_name,
        timmings.get("decompilation", 0),
        timmings.get("cg", 0),
        timmings.get("save", 0),
        timmings.get("total", 0),
        memory_usages.get("decompilation", 0),
        memory_usages.get("cg", 0),
        memory_usages.get("save", 0),
        temperatures.get("decompilation", 0),
        temperatures.get("cg", 0),
        temperatures.get("save", 0),
        battery_drain.get("decompilation", 0),
        battery_drain.get("cg", 0),
        battery_drain.get("save", 0),
        energy_usages.get("decompilation", 0),
        energy_usages.get("cg", 0),
        energy_usages.get("save", 0),
        disk_usages.get("decompilation", 0),
        disk_usages.get("cg", 0),
        disk_usages.get("save", 0)
    ]
    with open(output_csv_file, "a", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(row)
        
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
    
# --------------------------------------- # 

def parse_args():
    parser = argparse.ArgumentParser(description='To obtain the call graphs.')
    parser.add_argument('-f', '--file', help='The path of an APK file or a dir contains some APK files', required=True, type=str)
    parser.add_argument('-o', '--output', help='The path of output.', required=True, type=str)
    args = parser.parse_args()
    return args

def get_call_graph(dx):
    CG = nx.DiGraph()
    nodes = dx.find_methods('.*', '.*', '.*', '.*')
    for m in nodes:
        API = m.get_method()
        class_name = API.get_class_name()
        method_name = API.get_name()
        descriptor = API.get_descriptor()
        api_call = class_name + '->' + method_name + descriptor

        if len(m.get_xref_to()) == 0:
            continue
        CG.add_node(api_call)

        for other_class, callee, offset in m.get_xref_to():
            callee_method = callee.get_method()
            _callee = callee_method.get_class_name() + '->' + callee_method.get_name() + callee_method.get_descriptor()
            CG.add_node(_callee)
            if not CG.has_edge(api_call, _callee):
                CG.add_edge(api_call, _callee)

    return CG

def apk_to_callgraph(app_path, exist_files, out_path):
    # --------------- #
    
    # --------------- #
    with open("current_processing.txt", "w") as f:
        f.write(os.path.basename(app_path))
    apk_name = app_path.split('/')[-1].split('.apk')[0]

    print(f"Processing APK: {app_path}")

    if apk_name in exist_files:
        print(f"Skipping {apk_name}: already processed.")
        return None
    # elif not zipfile.is_zipfile(app_path):
    #     print(f"Skipping {apk_name}: not a valid APK file.")
    #     return None
    else:
        try:
            
            
            temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()
            apk_name = app_path.split("/")[-1].replace(".apk", "")
            log_phase(apk_name, "decomp started")
            time.sleep(2)
            start_time = time.perf_counter()
            a, d, dx = AnalyzeAPK(app_path)
            end_time = time.perf_counter()
            log_phase(apk_name, "decomp ended")
            stop_metric("decompilation",temp_initial,memory_initial,disk_initial,end_time-start_time,stop_event,sampler_thread,samples)
            timmings["decompilation"]=end_time-start_time
            
            
            
            temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()
            log_phase(apk_name, "cg saving started")
            time.sleep(2)
            start_time = time.perf_counter()
            call_graph = get_call_graph(dx=dx)
            print(f"Generated call graph for: {apk_name}")
            end_time = time.perf_counter()
            log_phase(apk_name, "cg saved")
            stop_metric("cg",temp_initial,memory_initial,disk_initial,end_time-start_time,stop_event,sampler_thread,samples)
            timmings["cg"]=end_time-start_time
            


            file_cg = out_path + '/' + apk_name + '.gexf'
            print(f"Saving to: {file_cg}")
            temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()
            log_phase(apk_name, "Image saving started")
            time.sleep(2)
            start_time = time.perf_counter()
            nx.write_gexf(call_graph, file_cg)
            end_time = time.perf_counter()
            log_phase(apk_name, "Image saved")
            stop_metric("save",temp_initial,memory_initial,disk_initial,end_time-start_time,stop_event,sampler_thread,samples)
            timmings["save"]=end_time-start_time
            print(f"Successfully saved: {file_cg}")
            
            timmings["total"] = timmings.get("decompilation", 0) + timmings.get("cg", 0) + timmings.get("save", 0)
            write_csv_row(apk_name)     


        except Exception as e:
            print(f"Error processing {apk_name}: {e}")
            return None

    os.remove("current_processing.txt")

import pandas as pd

def main():
    tic = time.time()
    args = parse_args()
    print("Measuring baseline consumption (no extra workload)...")
    baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
    print("Baseline Energy (Average method, J):", round(baseline_energy_avg, 2))
    print("Baseline Energy (Trapezoidal method, J):", round(baseline_energy_trap, 2))
    print("Battery drain based on Average method (%):", round(battery_drain_percentage(baseline_energy_avg), 2))
    print("Battery drain based on Trapezoidal integration (%):", round(battery_drain_percentage(baseline_energy_trap), 2))
    print("Baseline Time Elapse (s):", baseline_time)
    print()

    exist_files = os.listdir(args.output)
    exist_files = [f.split('.gexf')[0] for f in exist_files]

    out_path = args.output.rstrip('/')

    if os.path.isdir(args.file):
        path = args.file.rstrip('/')
        apks_in_dir = {os.path.basename(apk): apk for apk in glob.glob(f"{path}/*.apk")}

        # Read the CSV and extract APK filenames in order
        csv_apk_order = pd.read_csv(f'../final_150/{cur_type}_based_sorted.csv')
        ordered_apk_names = csv_apk_order.iloc[:, 0].tolist()

        # Append .apk to names and match with actual file paths
        ordered_apk_filenames = [f"{name}.apk" for name in ordered_apk_names]
        apks = [apks_in_dir[apk_name] for apk_name in ordered_apk_filenames if apk_name in apks_in_dir]

        print(f"Found {len(apks)} APK files to process in CSV-specified order.")

        num_cores = 1
        print(f"Using {num_cores} cores for processing.")

        with Pool(num_cores) as pool:
            pool.map(partial(apk_to_callgraph, exist_files=exist_files, out_path=out_path), apks)

    else:
        apk_to_callgraph(args.file, exist_files, out_path)

    print(f"Total processing time: {time.time() - tic} seconds")

if __name__ == '__main__':
    main()
