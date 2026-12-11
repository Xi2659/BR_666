#!/usr/bin/env python3
import csv
import logging
import os
import shutil
import subprocess
import sys
import threading
import time

import psutil

# ====================== BASIC SETUP ====================== #

APK_DIR = "../final_55"
SOOT_JAR = "./soot-infoflow-cmd/target/soot-infoflow-cmd-jar-with-dependencies.jar"
PLATFORM_PATH = "./android-platform/platforms"
SOURCES_SINKS = "./SourcesAndSinks.txt"
OUTPUT_DIR = "./output"
feature_path = "./results"

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs("apk_logs", exist_ok=True)

output_csv_file = "master_runner.csv"

# ====================== PHONE METRIC GLOBALS ====================== #

monitor_thread = None
stop_monitoring = threading.Event()
peak_memory_usage = 0
peak_temperature = 0
sampling_interval = 0.1
measure_duration = 10
baseline_time, baseline_energy_avg, baseline_energy_trap = 0, 0, 0

timmings = {}
memory_usages = {}
temperatures = {}
battery_drain = {}
disk_usages = {}
energy_usages = {}

run_number = int(sys.argv[1])

# ====================== LOGGING HELPERS ====================== #

def log_apk(apk_name: str):
    apk_name = apk_name.removesuffix('.apk')
    logfile = f"apk_logs/{apk_name}.log"
    with open(logfile, "a") as f:
        f.write(f"{apk_name} [START]\n")

def log_phase(apk_name: str, message: str):
    apk_name = apk_name.removesuffix('.apk')
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    logfile = f"apk_logs/{apk_name}.log"
    with open(logfile, "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")

# ====================== PHONE METRIC FUNCTIONS ====================== #

voltage_path = "/sys/class/power_supply/battery/voltage_now"
current_path = "/sys/class/power_supply/battery/current_now"
temperature_path = "/sys/class/power_supply/battery/temp"

def read_value(path):
    with open(path, "r") as f:
        return int(f.read().strip())

def get_disk_space():
    total, used, free = shutil.disk_usage(feature_path)
    return used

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
    """Thread function that continuously monitors and records peak memory usage."""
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
    with open("/sys/class/power_supply/battery/charge_full", "r") as f:
        charge_full_uAh = int(f.read().strip())
    charge_full_Ah = abs(charge_full_uAh / 1e6)
    nominal_voltage = get_nominal_voltage()
    full_energy_Wh = charge_full_Ah * nominal_voltage
    full_energy_J = full_energy_Wh * 3600
    return (energy_consumed_joules / full_energy_J) * 100

def sample_power(samples, interval, stop_event, start_signal):
    """Wait for start signal then continuously sample power until stop_event is set."""
    start_signal.wait()
    while not stop_event.is_set():
        samples.append(get_power())
        time.sleep(interval)

def measure_energy(sampling_interval, measure_duration):
    """Measure idle baseline energy."""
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
    """Begin monitoring temperature, memory, power."""
    global monitor_thread, stop_monitoring, peak_memory_usage, peak_temperature
    peak_memory_usage = 0
    peak_temperature = 0
    stop_monitoring.clear()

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

def stop_metric(step, temp_initial, memory_initial, disk_initial, time_elapsed, stop_event, sampler_thread, samples):
    """Stop metric monitoring and record stats."""
    global monitor_thread, stop_monitoring, peak_memory_usage, peak_temperature

    stop_monitoring.set()
    if monitor_thread is not None:
        monitor_thread.join()

    stop_event.set()
    sampler_thread.join()

    average_power = sum(samples) / len(samples)
    energy_consumed = average_power * time_elapsed
    disk_usages[step] = get_disk_space() - disk_initial
    temperatures[step] = max(peak_temperature - temp_initial, 0)
    memory_usages[step] = max(peak_memory_usage - memory_initial, 0)
    battery_drain[step] = battery_drain_percentage(energy_consumed)
    energy_usages[step] = max(energy_consumed, 0)

# ====================== CSV WRITE ====================== #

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
        disk_usages.get("fe", 0)
    ]
    with open(output_csv_file, "a", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(row)

# ====================== APK PROCESS ====================== #

def process_apk(apk_name, run_number):
    csv_written = False
    apk_path = os.path.join(APK_DIR, apk_name)
    apk_basename = os.path.splitext(apk_name)[0]
    print(f"[INFO] Starting Run {run_number} for APK: {apk_name}", flush=True)

    log_file = os.path.join(OUTPUT_DIR, f"{apk_basename}_logs.txt")
    results_xml = os.path.join(OUTPUT_DIR, f"{apk_basename}_results.xml")

    try:
        # ================== DECOMPILATION ================== #
        temp_i, mem_i, disk_i, stop_ev, samp_thr, samples = start_metric()
        log_apk(apk_name)
        log_phase(apk_name, "Decompilation started")

        start_time = time.perf_counter()

        command = [
            "java", "-Xmx4g", "-jar", SOOT_JAR,
            "-a", apk_path,
            "-p", PLATFORM_PATH,
            "-s", SOURCES_SINKS,
            "-o", results_xml
        ]

        from subprocess import TimeoutExpired
        try:
            with open(log_file, "w") as log:
                subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, text=True, timeout=3600)
        except TimeoutExpired:
            log_phase(apk_name, "Decompilation timed out")

        end_time = time.perf_counter()
        log_phase(apk_name, "Decompilation ended")
        stop_metric("decompilation", temp_i, mem_i, disk_i, end_time - start_time, stop_ev, samp_thr, samples)
        timmings["decompilation"] = end_time - start_time
        print(f"Peak memory: {peak_memory_usage:.2f} MB")

        # ================== FEATURE EXTRACTION ================== #
        temp_i, mem_i, disk_i, stop_ev, samp_thr, samples = start_metric()
        log_phase(apk_name, "Feature Extraction started")

        start_time = time.perf_counter()
        subprocess.run(["python", "taker_2.py", str(run_number), log_file], check=True)
        end_time = time.perf_counter()

        log_phase(apk_name, "Feature Extraction ended")
        stop_metric("fe", temp_i, mem_i, disk_i, end_time - start_time, stop_ev, samp_thr, samples)
        timmings["fe"] = end_time - start_time
        write_csv_row(apk_basename)
        csv_written = True
        time.sleep(1)

    except Exception as e:
        print(f"❌ Failed to process {apk_name}: {str(e)}", flush=True)
        if not csv_written:
            write_csv_row(apk_basename)

# ====================== MAIN ====================== #

def main():
    if len(sys.argv) < 3:
        print("[ERROR] Usage: python3 runner.py <run_number> <apk_name>", flush=True)
        sys.exit(1)
    run_number = int(sys.argv[1])
    apk_name = sys.argv[2]

    print(f"[INFO] runner.py started with args: run_number={run_number}, apk_name={apk_name}", flush=True)
    print("Measuring baseline energy (idle)...")
    global baseline_time, baseline_energy_avg, baseline_energy_trap
    baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
    print(f"Baseline Energy (J): {round(baseline_energy_trap, 2)}\n")

    process_apk(apk_name, run_number)

if __name__ == "__main__":
    main()
