import sys
import math
from androguard.core.apk import APK
from PIL import Image
import psutil
import os
import time
import csv
import shutil
import threading
import logging 

#================================================

import threading
output_csv_file = "final_55_apk_results.csv"

monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature=0
sampling_interval = 0.1
measure_duration = 10  
baseline_time, baseline_energy_avg, baseline_energy_trap=0,0,0
feature_path="./results/final_55/"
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
        timmings.get("decompilation", 0),
        timmings.get("fe", 0),
        timmings.get("data_gen", 0),
        memory_usages.get("decompilation", 0),
        memory_usages.get("fe", 0),
        memory_usages.get("data_gen", 0),
        temperatures.get("decompilation", 0),
        temperatures.get("fe", 0),
        temperatures.get("data_gen", 0),
        battery_drain.get("decompilation", 0),
        battery_drain.get("fe", 0),
        battery_drain.get("data_gen", 0),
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

    # net_energy_avg = energy_consumed_avg - (time_elapsed * baseline_energy_avg / baseline_time)
    net_energy_trap = energy_consumed_trap - (time_elapsed * baseline_energy_trap / baseline_time)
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
    
    


#================================================================================================================================================



def get_dex_bytes(apk: APK) -> bytes:
    
    for f in apk.get_files():
        if f.endswith(".dex"):
            yield apk.get_file(f)
     

def generate_png(apk: APK, filename: str, folder: str, baseline_time, baseline_energy_avg, baseline_energy_trap):
    temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()
    apk_name = filename.split("/")[-1].replace(".apk", "")
    log_phase(apk_name, "Image generation started")
    time.sleep(2)
    start_time = time.perf_counter()
    #------------------------------------------------------------------------------------------#
    stream = bytes()
    for s in get_dex_bytes(apk):
        stream += s
    current_len = len(stream)
    image = Image.frombytes(mode='L', size=(1, current_len), data=stream)
    #-------------------------------------------------------------------------------------------#
    end_time = time.perf_counter()
    log_phase(apk_name, "Image generation ended")
    stop_metric("fe",temp_initial,memory_initial,disk_initial,end_time-start_time,stop_event,sampler_thread,samples)
    # temperatures["fe"]=temp_change
    timmings["fe"]=end_time-start_time
    # battery_drain["fe"]=round(battery_drain_percentage(net_energy_trap), 2)
    # energy_usages["fe"]=round(energy_consumed_avg, 2)
    # memory_usages["fe"]=memory_change
    #------------------------------------------------------------------------------------#    
    temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()
    log_phase(apk_name, "Image saving started")
    time.sleep(2)
    start_time = time.perf_counter()
    #---------------------------------------------------------------------------------------#
    image.save(f"{folder}/{filename}.png")
    #-----------------------------------------------------------------------------------------#
    end_time = time.perf_counter()
    log_phase(apk_name, "Image saved")
    stop_metric("data_gen",temp_initial,memory_initial,disk_initial,end_time-start_time,stop_event,sampler_thread,samples)
    # temperatures["data_gen"]=temp_change
    timmings["data_gen"]=end_time-start_time
    # battery_drain["data_gen"]=round(battery_drain_percentage(net_energy_trap), 2)
    # energy_usages["data_gen"]=round(energy_consumed_avg, 2)
    # memory_usages["data_gen"]=memory_change
    
    
    
    


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise Exception("[!] Usage: python3 apktoimage.py APK DESTINATION")
    else:
        filename = sys.argv[1]
        destination_folder = sys.argv[2]
    
    print("Measuring baseline consumption (no extra workload)...")
    baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
    print("Baseline Energy (Average method, J):", round(baseline_energy_avg, 2))
    print("Baseline Energy (Trapezoidal method, J):", round(baseline_energy_trap, 2))
    print("Battery drain based on Average method (%):", round(battery_drain_percentage(baseline_energy_avg), 2))
    print("Battery drain based on Trapezoidal integration (%):", round(battery_drain_percentage(baseline_energy_trap), 2))
    print("Baseline Time Elapse (s):", baseline_time)
    print()
    try:
        #------------------------------------------------------------------------------#
        temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()
        #-------------------------------------------------------------------------------#
        apk_name = filename.split("/")[-1].replace(".apk", "")
        log_phase(apk_name, "Decompilation started")
        time.sleep(2)
        start_time = time.perf_counter()
        #---------------------------------------------------------------------------------#
        apk = APK(filename)
        end_time = time.perf_counter()
        log_phase(apk_name, "Decompilation ended")
        stop_metric("decompilation",temp_initial,memory_initial,disk_initial,end_time-start_time,stop_event,sampler_thread,samples)
        # temperatures["decompilation"]=temp_change
        timmings["decompilation"]=end_time-start_time
        # battery_drain["decompilation"]=round(battery_drain_percentage(net_energy_trap), 2)
        # energy_usages["decompilation"]=round(energy_consumed_avg, 2)
        # memory_usages["decompilation"]=memory_change
        
        #--------------------------------------------------------------------------------------------------#

        generate_png(apk, filename, destination_folder,  baseline_time, baseline_energy_avg, baseline_energy_trap )
        write_csv_row(os.path.basename(apk_name))
        print(f"Image successfully generated from {filename}")
    except Exception as e:    
        print("[!] An exception occured with: {}".format(filename))
        print("Exception: {}".format(e))
