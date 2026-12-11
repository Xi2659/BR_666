import networkx as nx
import os
import time
import zipfile
import psutil
import csv
from androguard.misc import AnalyzeAPK
from multiprocessing import Pool, cpu_count
from functools import partial
import argparse

timmings = {}
memory_usages = {}
memory_percentages = {}
ram_usages = {}
temperatures = {}
battery_drain = {}
cpu_changes = {}
energy_usages = {}
total_energy_usages = {}
net_energy_usages = {}

output_csv_file = "apk_metrics_class.csv"
capacity_mAh = 5.0
TDP = 145
base_idle_power = 38
voltage = 0.975
import zipfile

def is_valid_apk(apk_path):
    try:
        with zipfile.ZipFile(apk_path, 'r') as z:
            return any("classes.dex" in f for f in z.namelist())
    except zipfile.BadZipFile:
        return False

def measure_memory():
    process = psutil.Process(os.getpid())
    mem_info = process.memory_info()
    mem_percent = process.memory_percent()
    ram_percent = psutil.virtual_memory().percent
    return mem_info.rss / float(1024 * 1024), mem_percent, ram_percent

def get_cpu_temperature():
    try:
        temps = psutil.sensors_temperatures()
        return temps["coretemp"][0].current if "coretemp" in temps else "N/A"
    except AttributeError:
        return "N/A"

def get_energy_consumption_mAh(time_elapsed_sec, power_watts):
    return round((power_watts * time_elapsed_sec * 1000) / (voltage * 3600), 8)

def get_battery_drain_percentage(time_elapsed_sec, power_watts):
    energy_mAh = get_energy_consumption_mAh(time_elapsed_sec, power_watts)
    return round((energy_mAh / capacity_mAh) * 100, 8)

def start_metrics():
    initial_cpu = psutil.cpu_percent(interval=1)
    initial_temp = get_cpu_temperature()
    return initial_cpu, initial_temp

def stop_metrics(step, initial_cpu, initial_temp, time_elapsed):
    final_cpu = psutil.cpu_percent(interval=1)
    final_temp = get_cpu_temperature()
    cpu_usage = psutil.cpu_percent(interval=1)
    power_watts = ((cpu_usage / 100) * TDP) + base_idle_power
    battery = get_battery_drain_percentage(time_elapsed, power_watts)
    energy = get_energy_consumption_mAh(time_elapsed, power_watts)
    
    temperatures[step] = max(final_temp - initial_temp, 0)
    battery_drain[step] = battery
    cpu_changes[step] = max(final_cpu - initial_cpu, 0)
    energy_usages[step] = energy

    total_energy = energy + base_idle_power * time_elapsed
    net_energy = energy

    total_energy_usages[step] = total_energy
    net_energy_usages[step] = net_energy

def initialize_csv():
    header = [
        "APK Name", "Decompilation Time", "CG Extraction Time", "Total Time",
        "Decompilation Memory", "CG Extraction Memory",
        "Decompilation Memory %", "CG Extraction Memory %",
        "Decompilation RAM %", "CG Extraction RAM %",
        "Decompilation Temperature", "CG Extraction Temperature",
        "Decompilation Battery", "CG Extraction Battery",
        "Decompilation CPU", "CG Extraction CPU",
        "Decompilation Energy", "CG Extraction Energy",
        "Decompilation Total Energy", "CG Extraction Total Energy",
        "Decompilation Net Energy", "CG Extraction Net Energy"
    ]
    with open(output_csv_file, "w", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(header)

def write_csv_row(apk_name):
    row = [
        apk_name,
        timmings.get("decompilation", 0),
        timmings.get("feature_extraction", 0),
        timmings.get("total", 0),
        memory_usages.get("decompilation", 0),
        memory_usages.get("feature_extraction", 0),
        memory_percentages.get("decompilation", 0),
        memory_percentages.get("feature_extraction", 0),
        ram_usages.get("decompilation", 0),
        ram_usages.get("feature_extraction", 0),
        temperatures.get("decompilation", 0),
        temperatures.get("feature_extraction", 0),
        battery_drain.get("decompilation", 0),
        battery_drain.get("feature_extraction", 0),
        cpu_changes.get("decompilation", 0),
        cpu_changes.get("feature_extraction", 0),
        energy_usages.get("decompilation", 0),
        energy_usages.get("feature_extraction", 0),
        total_energy_usages.get("decompilation", 0),
        total_energy_usages.get("feature_extraction", 0),
        net_energy_usages.get("decompilation", 0),
        net_energy_usages.get("feature_extraction", 0)
    ]
    with open(output_csv_file, "a", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(row)

def get_call_graph(dx):
    CG = nx.DiGraph()
    for m in dx.find_methods('.*', '.*', '.*', '.*'):
        API = m.get_method()
        api_call = f"{API.get_class_name()}->{API.get_name()}{API.get_descriptor()}"
        if len(m.get_xref_to()) == 0:
            continue
        CG.add_node(api_call)
        for _, callee, _ in m.get_xref_to():
            callee_method = callee.get_method()
            callee_api = f"{callee_method.get_class_name()}->{callee_method.get_name()}{callee_method.get_descriptor()}"
            CG.add_edge(api_call, callee_api)
    return CG

def apk_to_callgraph(apk_path, exist_files, out_path):
    apk_name = os.path.basename(apk_path)
    if apk_name in exist_files or not zipfile.is_zipfile(apk_path):
        return

    try:
        start_mem, start_mem_percent, start_ram_percent = measure_memory()
        start_time = time.time()
        initial_cpu, initial_temp = start_metrics()

        a, d, dx = AnalyzeAPK(apk_path)

        time_elapsed = time.time() - start_time
        mem_usage, mem_percent, ram_percent = measure_memory()
        timmings["decompilation"] = time_elapsed
        memory_usages["decompilation"] = (mem_usage - start_mem)
        memory_percentages["decompilation"] = mem_percent - start_mem_percent
        ram_usages["decompilation"] = ram_percent - start_ram_percent
        stop_metrics("decompilation", initial_cpu, initial_temp, time_elapsed)

        start_time = time.time()
        call_graph = get_call_graph(dx)
        time_elapsed = time.time() - start_time
        mem_usage, mem_percent, ram_percent = measure_memory()
        timmings["feature_extraction"] = time_elapsed
        memory_usages["feature_extraction"] = (mem_usage - start_mem)
        memory_percentages["feature_extraction"] = mem_percent - start_mem_percent
        ram_usages["feature_extraction"] = ram_percent - start_ram_percent
        stop_metrics("feature_extraction", initial_cpu, initial_temp, time_elapsed)

        timmings["total"] = timmings["decompilation"] + timmings["feature_extraction"]

        nx.write_gexf(call_graph, os.path.join(out_path, apk_name + ".gexf"))
        write_csv_row(apk_name)

    except Exception as e:
        print(f"Error processing {apk_name}: {e}")


def main():
    parser = argparse.ArgumentParser(description='Extract call graphs and metrics.')
    parser.add_argument('-f', '--file', required=True, type=str, help='Input APK file or directory containing APKs.')
    parser.add_argument('-o', '--output', required=True, type=str, help='Output directory for call graphs.')
    args = parser.parse_args()

    # Ensure output directory exists
    os.makedirs(args.output, exist_ok=True)

    initialize_csv()

    # Collect existing .gexf files to skip re-processing
    exist_files = {f.split('.gexf')[0] for f in os.listdir(args.output) if f.endswith('.gexf')}

    # Detect and validate APKs
    if os.path.isfile(args.file):
        apks = [args.file] if is_valid_apk(args.file) else []
    else:
        apks = [
            os.path.join(args.file, f)
            for f in os.listdir(args.file)
            if is_valid_apk(os.path.join(args.file, f))
        ]

    if not apks:
        print("No valid APKs found.")
        return

    print(f"Processing {len(apks)} APK(s)...")

    # Process APKs with a pool of workers
    with Pool(min(30, cpu_count())) as pool:
        pool.map(partial(apk_to_callgraph, exist_files=exist_files, out_path=args.output), apks)

    print("Processing complete.")

if __name__ == '__main__':
    main()