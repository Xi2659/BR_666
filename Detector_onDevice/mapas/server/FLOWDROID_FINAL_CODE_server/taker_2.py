import re
import os
import sys
import subprocess
import math
import psutil
import time
import csv
import shutil
import threading
import logging 
import pybamm

APK_DIR = "../test_2"
SOOT_JAR = "./soot-infoflow-cmd/target/soot-infoflow-cmd-jar-with-dependencies.jar"
PLATFORM_PATH = "./android-platform/platforms"
SOURCES_SINKS = "./SourcesAndSinks.txt"
OUTPUT_DIR = "./output"

# Ensure directories exist
os.makedirs(OUTPUT_DIR, exist_ok=True)

output_csv_file = "size_apk_FE_results.csv"

monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature=0
peak_memory_usage=0
sampling_interval = 0.1
measure_duration = 10  
baseline_time, baseline_energy_avg, baseline_energy_trap=0,0,0
feature_path="./"


timmings = {}
memory_usages = {}
temperatures={}
battery_drain={}
cpu_changes={}
disk_usages={}
energy_usages={}
processes={}
ram_usages={}

def log_apk(apk_name: str):
    logfile=f"apk_logs/{run_number}.log"
    with open(logfile,"a") as f:
        f.write(f"{apk_name} [START]")
    
def log_phase(apk_name: str, message: str):
    """Log phase markers to the APK-specific log file."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    logfile = f"apk_logs/{run_number}.log"
    with open(logfile, "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")

#================================================

def write_csv_row(apk_name):
    row = [
        apk_name,
        timmings.get("decompilation", 0),
        timmings.get("fe", 0),
        memory_usages.get("decompilation", 0),
        memory_usages.get("fe", 0),
        temperatures.get("decompilation", 0),
        temperatures.get("fe", 0),
        battery_drain.get("decompilation", 0),
        battery_drain.get("fe", 0),
        energy_usages.get("decompilation", 0),
        energy_usages.get("fe", 0),
        disk_usages.get("decompilation", 0),
        disk_usages.get("fe", 0),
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
    """Returns CPU temperature, including macOS alternative using iStats."""
    
    """Returns CPU temperature, including macOS alternative using iStats."""
    try:
        temps = psutil.sensors_temperatures()
        return temps["coretemp"][0].current if "coretemp" in temps else "N/A"
    except AttributeError:
        return "N/A"

def measure_memory():
    """Return total RSS (in MiB) of this process plus all its children."""
    me = psutil.Process(os.getpid())
    total_rss = me.memory_info().rss
    for child in me.children(recursive=True):
        try:
            total_rss += child.memory_info().rss
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return total_rss / (1024 * 1024)



def memory_monitor(interval=0.1):
    global peak_memory_usage, peak_temperature
    while not stop_monitoring.is_set():
        current_mem = measure_memory()
        current_temp = get_temperature()
        peak_memory_usage = max(peak_memory_usage, current_mem)
        peak_temperature = max(peak_temperature, current_temp)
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

def start_metric(step):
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
    memory_usages[step]=max(peak_memory_usage-memory_initial,0)
    battery_drainage=battery_drain_percentage(net_energy_trap)
    battery_drain[step]=max(battery_drainage,0)
    timmings[step]=time_elapsed
    # cpu_changes[step]=max(round(final_cpu , 5)-initial_cpu,0)
    energy_usages[step]= max(energy_consumed_avg,0)
#====================================================================================================#

def extract_apis(log_file, output_dir):
    sinks = set()
    sources = set()
    source_to_sink = set()
    current_sink = None

    # Extract apk name from log file name
    apk_name = os.path.basename(log_file).replace("_logs.txt", "")

    # Regex patterns
    sink_pattern = r"The sink \w+ .*?<([^>]+)>"
    source_pattern = r"-\s*.*?<([^>]+)>"

    if not os.path.isfile(log_file):
        print(f"[!] Log file not found: {log_file}")
        return

    try:
        with open(log_file, 'r') as f:
            for line in f:
                # Extract sinks
                sink_match = re.search(sink_pattern, line)
                if sink_match:
                    full_sig = sink_match.group(1)
                    if ":" in full_sig:
                        class_part, method_part = full_sig.split(":", 1)
                        class_name = class_part.strip()
                        method_name = method_part.split()[-1].split("(")[0].strip()
                        current_sink = f"{class_name}.{method_name}"
                        sinks.add(current_sink)

                # Extract sources
                source_match = re.search(source_pattern, line)
                if source_match:
                    full_sig = source_match.group(1)
                    if ":" in full_sig:
                        class_part, method_part = full_sig.split(":", 1)
                        class_name = class_part.strip()
                        method_name = method_part.split()[-1].split("(")[0].strip()
                        source = f"{class_name}.{method_name}"
                        sources.add(source)
                        if current_sink:
                            source_to_sink.add(f"{source} -> {current_sink}")
    except Exception as e:
        print(f"[!] Failed to parse log file {log_file}: {e}")
        return

    # Create output directory for results
    apk_result_dir = os.path.join(output_dir, apk_name)
    os.makedirs(apk_result_dir, exist_ok=True)

    # Write results
    try:
        with open(os.path.join(apk_result_dir, 'sinks.txt'), 'w') as f:
            f.write("\n".join(sorted(sinks)))

        with open(os.path.join(apk_result_dir, 'sources.txt'), 'w') as f:
            f.write("\n".join(sorted(sources)))

        with open(os.path.join(apk_result_dir, 'source_to_sink.txt'), 'w') as f:
            f.write("\n".join(sorted(source_to_sink)))

        print(f"[✓] {apk_name}: Extracted {len(sinks)} sinks, {len(sources)} sources.")
    except Exception as e:
        print(f"[!] Failed to write result files: {e}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python taker_2.py <run_number> <log_file> [output_dir]")
        sys.exit(1)

    run_number = int(sys.argv[1])
    log_file = sys.argv[2]
    output_dir = sys.argv[3] if len(sys.argv) > 3 else "./results"
    extract_apis(log_file, output_dir)
