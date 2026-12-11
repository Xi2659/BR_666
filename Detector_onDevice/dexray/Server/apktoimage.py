import sys
import math
import time 
from androguard.core.apk import APK
from PIL import Image


import pybamm       
import csv
import threading
import psutil
import os
import shutil
peak_memory_usage = 0


monitor_thread = None
stop_monitoring = threading.Event()

output_csv_file = "final_55_apk_results.csv"
capacity_mAh =5.0
TDP = 290
base_idle_power = 87
voltage=0.9

timmings = {}
memory_usages = {}
temperatures={}
battery_drain={}
disk_usages={}
disk_usages={}
energy_usages={}
processes={}

ram_usages={}



def get_cpu_temperature():
    """Returns CPU temperature, including macOS alternative using iStats."""
    
    """Returns CPU temperature, including macOS alternative using iStats."""
    try:
        temps = psutil.sensors_temperatures()
        return temps["coretemp"][0].current if "coretemp" in temps else "N/A"
    except AttributeError:
        return "N/A"



def get_energy_consumption_mAh(time_elapsed_sec, power_watts):
    """Estimates energy consumption in mAh using PyBaMM."""
    model = pybamm.lithium_ion.DFN()
    sim = pybamm.Simulation(model)
    sim.solve([0, time_elapsed_sec])
    energy_consumed_mAh = (power_watts * time_elapsed_sec * 1000) / (voltage * 3600)
    return round(energy_consumed_mAh, 8)  

def get_battery_drain_percentage(time_elapsed_sec, power_watts):
    """Estimates battery drain percentage using PyBaMM."""
    energy_mAh = get_energy_consumption_mAh(time_elapsed_sec, power_watts)
    battery_drain = (energy_mAh / capacity_mAh) * 100
    return round(battery_drain, 8)

def measure_memory():
    return psutil.Process(os.getpid()).memory_info().rss / float(1024 * 1024) 

def memory_monitor(interval=0.1):
    """Thread function that continuously monitors and records peak memory usage."""
    global peak_memory_usage
    while not stop_monitoring.is_set():
        current_mem = measure_memory()
        if current_mem > peak_memory_usage:
            peak_memory_usage = current_mem
        time.sleep(interval)
        
def get_disk_space():
    """Returns used and free space in bytes for the given path (default: root)"""
    total, used, free = shutil.disk_usage("./results")
    ans=(used/1024*1024)
    return ans

def start_calculating_metrics():
    global monitor_thread, stop_monitoring
    stop_monitoring.clear()
    disk_initial=get_disk_space()
    monitor_thread = threading.Thread(target=memory_monitor, daemon=True)
    monitor_thread.start()
    
    initial_cpu = psutil.cpu_percent(interval=1)
    initial_temp = get_cpu_temperature()  
    return initial_cpu, initial_temp, disk_initial

def stop_calculating_metrics(count, step, initial_cpu, initial_temp, time_elapsed,disk_initial):
    global monitor_thread, peak_memory_usage, stop_monitoring
    
    stop_monitoring.set()
    if monitor_thread is not None:
        monitor_thread.join()
    
    final_cpu = psutil.cpu_percent(interval=1)
    final_temp = get_cpu_temperature()  

    cpu_usage = psutil.cpu_percent(interval=1)
    power_watts = ((cpu_usage / 100) * TDP) + base_idle_power  
    battery_drainage = get_battery_drain_percentage(time_elapsed, power_watts)  
    
    # step_peak_memory = peak_memory_usage

    # peak_memory_usage = 0

    if count == 1:
        memory_usages[step] = peak_memory_usage
        temperatures[step] = max(final_temp - initial_temp, 0)
        # battery_drain[step] = max(battery_drainage, 0)
        disk_usages[step]=get_disk_space()-disk_initial
        energy_usages[step] = max(get_energy_consumption_mAh(time_elapsed, power_watts), 0)
    else:
        memory_usages[step] = max(peak_memory_usage, measure_memory[step])
        temperatures[step] = max(final_temp - initial_temp, 0)
        # battery_drain[step] = max(battery_drainage, 0)
        disk_usages[step]=max(get_disk_space()-disk_initial,0)
        energy_usages[step] = max(max(get_energy_consumption_mAh(time_elapsed, power_watts), energy_usages[step]), 0)


#================================================================================================================================================



def write_csv_row(apk_name):
    row = [
        apk_name,
        timmings.get("decompilation", 0),
        timmings.get("fe", 0),
        timmings.get("data_gen", 0),
        memory_usages.get("decompilation", 0),
        memory_usages.get("fe", 0),
        memory_usages.get("data_gen", 0),
        temperatures.get("decompilation", 0),
        temperatures.get("fe", 0),
        temperatures.get("data_gen", 0),
        energy_usages.get("decompilation", 0),
        energy_usages.get("fe", 0),
        energy_usages.get("data_gen", 0),
        disk_usages.get("decompilation", 0),
        disk_usages.get("fe", 0),
        disk_usages.get("data_gen", 0),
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
    disk_usages.clear()
    disk_usages.clear()
    energy_usages.clear()
    processes.clear()
    ram_usages.clear()


#================================================================================================================================================




def get_dex_bytes(apk: APK) -> bytes:
    for f in apk.get_files():
        if f.endswith(".dex"):
            yield apk.get_file(f)

def log_phase(apk_name: str, message: str):
    """Log phase markers to the APK-specific log file."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    logfile = f"apk_logs/{apk_name}.log"
    with open(logfile, "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")

def generate_png(apk: APK, filename: str, folder: str):
    apk_name = filename.split("/")[-1].replace(".apk", "")
    initial_cpu,initial_temp,disk_initial=start_calculating_metrics()
    time.sleep(2)
    start_time = time.time()# Extract APK name
    
    # Phase 1: Decompilation
    log_phase(apk_name, "Image generation started")
    stream = bytes()
    for s in get_dex_bytes(apk):
        stream += s
    
    # Phase 2: Image generation
    current_len = len(stream)
    image = Image.frombytes(mode='L', size=(1, current_len), data=stream)
    time_elapsed=time.time() - start_time
    timmings["fe"] = time_elapsed
    log_phase(apk_name, "Image generation ended")
    stop_calculating_metrics(1,"fe",initial_cpu,initial_temp,time_elapsed,disk_initial)
    
    # Phase 3: Saving image
    initial_cpu,initial_temp, disk_initial=start_calculating_metrics()
    time.sleep(2)
    start_time = time.time()
    log_phase(apk_name, "Image saving started")
    image.save(f"{folder}/{filename}.png")
    time_elapsed=time.time() - start_time
    timmings["data_gen"] = time_elapsed
    log_phase(apk_name, "Image saved")
    stop_calculating_metrics(1,"data_gen",initial_cpu,initial_temp,time_elapsed,disk_initial)

if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise Exception("[!] Usage: python3 apktoimage.py APK DESTINATION")
    else:
        filename = sys.argv[1]
        destination_folder = sys.argv[2]
    try:
        apk_name = filename.split("/")[-1].replace(".apk", "")
        initial_cpu,initial_temp,disk_initial=start_calculating_metrics()
        
        log_phase(apk_name, "Decompilation started")
        time.sleep(2)
        start_time = time.time()
        apk = APK(filename)
        time_elapsed=time.time() - start_time
        timmings["decompilation"] = time_elapsed
        time.sleep(2)
        log_phase(apk_name, "Decompilation ended")
        stop_calculating_metrics(1,"decompilation",initial_cpu,initial_temp,time_elapsed,disk_initial)
        generate_png(apk, filename, destination_folder)
        print(f"Image successfully generated from {filename}")
        write_csv_row(os.path.basename(filename))
    except Exception as e:
        print("[!] An exception occurred with: {}".format(filename))
        print("Exception: {}".format(e))
