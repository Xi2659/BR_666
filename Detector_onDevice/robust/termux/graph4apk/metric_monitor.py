import sys
import math
import psutil
import os
import time
import csv
import shutil
import threading
import logging

# ================================================

output_csv_file = "apk_results.csv"
monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature = 0
sampling_interval = 0.1
measure_duration = 10
baseline_time, baseline_energy_avg, baseline_energy_trap = 0, 0, 0
feature_path = "./results/"
peak_memory_usage = 0

timings = {}
memory_usages = {}
temperatures = {}
battery_drain = {}
energy_usages = {}
disk_usages = {}

# ================================================

logging.basicConfig(filename="energy_log.txt", level=logging.INFO, format="%(asctime)s - %(message)s")

# Battery measurement functions (with try/except for non-Android systems)
voltage_path = "/sys/class/power_supply/battery/voltage_now"
current_path = "/sys/class/power_supply/battery/current_now"
temperature_path = "/sys/class/power_supply/battery/temp"

def read_value(path):
    try:
        with open(path, "r") as f:
            return int(f.read().strip())
    except Exception:
        return 0  # Default to 0 if path not found

def get_disk_space():
    total, used, free = shutil.disk_usage(feature_path)
    return used

def get_temperature():
    return read_value(temperature_path) / 10

def measure_memory(pid):
    return psutil.Process(pid).memory_info().rss / float(1024 * 1024)

def memory_monitor(pid, interval=0.1):
    global peak_memory_usage, peak_temperature
    while not stop_monitoring.is_set():
        try:
            current_mem = measure_memory(pid)
            current_temp = get_temperature()
            if current_mem > peak_memory_usage:
                peak_memory_usage = current_mem
            if current_temp > peak_temperature:
                peak_temperature = current_temp
        except psutil.NoSuchProcess:
            break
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
    try:
        with open("/sys/class/power_supply/battery/charge_full", "r") as f:
            charge_full_uAh = int(f.read().strip())
        charge_full_Ah = abs(charge_full_uAh / 1e6)
        nominal_voltage = get_nominal_voltage()
        full_energy_Wh = charge_full_Ah * nominal_voltage
        full_energy_J = full_energy_Wh * 3600
        return (energy_consumed_joules / full_energy_J) * 100
    except Exception:
        return 0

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

    average_power = sum(samples) / len(samples) if samples else 0
    energy_avg = average_power * time_elapsed

    effective_interval = time_elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval
    energy_trap = 0
    if len(samples) > 1:
        for i in range(len(samples) - 1):
            energy_trap += ((samples[i] + samples[i+1]) / 2) * effective_interval

    return time_elapsed, energy_avg, energy_trap

def start_metric(pid):
    global monitor_thread, stop_monitoring
    stop_monitoring.clear()
    monitor_thread = threading.Thread(target=memory_monitor, args=(pid,))
    monitor_thread.start()
    samples = []
    temp_initial = get_temperature()
    memory_initial = measure_memory(pid)
    disk_initial = get_disk_space()
    stop_event = threading.Event()
    start_signal = threading.Event()
    sampler_thread = threading.Thread(target=sample_power, args=(samples, sampling_interval, stop_event, start_signal))
    sampler_thread.start()
    start_signal.set()
    return temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples

def stop_metric(step, temp_initial, memory_initial, disk_initial, time_elapsed, stop_event, sampler_thread, samples, baseline_time, baseline_energy_avg, baseline_energy_trap):
    global monitor_thread, peak_memory_usage, stop_monitoring
    
    stop_monitoring.set()
    if monitor_thread is not None:
        monitor_thread.join()
    stop_event.set()
    sampler_thread.join()

    average_power = sum(samples) / len(samples) if samples else 0
    energy_consumed_avg = average_power * time_elapsed

    effective_interval = time_elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval
    energy_consumed_trap = 0
    if len(samples) > 1:
        for i in range(len(samples) - 1):
            energy_consumed_trap += ((samples[i] + samples[i+1]) / 2) * effective_interval

    net_energy_trap = energy_consumed_trap - (time_elapsed * baseline_energy_trap / baseline_time)
    disk_usages[step] = get_disk_space() - disk_initial
    temperatures[step] = max(peak_temperature - temp_initial, 0)
    memory_usages[step] = max(peak_memory_usage - memory_initial, 0)
    battery_drainage = battery_drain_percentage(net_energy_trap)
    battery_drain[step] = max(battery_drainage, 0)
    energy_usages[step] = max(energy_consumed_avg, 0)
    timings[step] = time_elapsed

def write_csv_row(apk_name):
    row = [
        apk_name,
        timings.get("analysis", 0),
        memory_usages.get("analysis", 0),
        temperatures.get("analysis", 0),
        battery_drain.get("analysis", 0),
        energy_usages.get("analysis", 0),
        disk_usages.get("analysis", 0),
    ]
    with open(output_csv_file, "a", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(row)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: metric_monitor.py [baseline | monitor pid filename step]")
        sys.exit(1)

    mode = sys.argv[1]

    if mode == "baseline":
        print("Measuring baseline consumption...")
        baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
        with open("baseline.txt", "w") as f:
            f.write(f"{baseline_time}\n{baseline_energy_avg}\n{baseline_energy_trap}\n")
        print("Baseline measured and saved to baseline.txt")
    elif mode == "monitor":
        if len(sys.argv) != 5:
            print("Usage: metric_monitor.py monitor pid filename step")
            sys.exit(1)
        pid = int(sys.argv[2])
        filename = sys.argv[3]
        step = sys.argv[4]

        # Load baseline
        try:
            with open("baseline.txt") as f:
                baseline_time = float(f.readline().strip())
                baseline_energy_avg = float(f.readline().strip())
                baseline_energy_trap = float(f.readline().strip())
        except FileNotFoundError:
            print("baseline.txt not found. Run baseline first.")
            sys.exit(1)

        # Start metrics
        temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples = start_metric(pid)
        start_time = time.perf_counter()

        # Wait until the process ends
        while True:
            try:
                if not psutil.Process(pid).is_running():
                    break
            except psutil.NoSuchProcess:
                break
            time.sleep(0.5)  # Check every 0.5s to avoid busy loop

        end_time = time.perf_counter()
        time_elapsed = end_time - start_time

        # Stop and calculate
        stop_metric(step, temp_initial, memory_initial, disk_initial, time_elapsed, stop_event, sampler_thread, samples, baseline_time, baseline_energy_avg, baseline_energy_trap)

        # Write to CSV
        write_csv_row(filename)
        print(f"Metrics for {filename} written to {output_csv_file}")
    else:
        print("Unknown mode")
