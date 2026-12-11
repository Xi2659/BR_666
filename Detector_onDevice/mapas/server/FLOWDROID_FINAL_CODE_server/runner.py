import subprocess
import os
import sys
import math
import psutil
import time
import csv
import shutil
import threading
import logging
import pybamm  # for energy estimation on server

# ====================== BASIC SETUP ====================== #

APK_DIR = "../final_150/final_55"
SOOT_JAR = "./soot-infoflow-cmd/target/soot-infoflow-cmd-jar-with-dependencies.jar"
PLATFORM_PATH = "./android-platform/platforms"
SOURCES_SINKS = "./SourcesAndSinks.txt"
OUTPUT_DIR = "./output"

os.makedirs(OUTPUT_DIR, exist_ok=True)
output_csv_file = "master_runner.csv"

monitor_thread = None
stop_monitoring = threading.Event()
peak_memory_usage = 0
sampling_interval = 0.1
measure_duration = 10
baseline_time, baseline_energy_avg, baseline_energy_trap = 0, 0, 0
feature_path = "./results"

timmings = {}
memory_usages = {}
temperatures = {}
battery_drain = {}
cpu_changes = {}
disk_usages = {}
energy_usages = {}
processes = {}
ram_usages = {}

run_number = int(sys.argv[1])

# ====================== SERVER ENERGY MODEL CONFIG ====================== #

capacity_mAh = 5.0
TDP = 290  # Thermal Design Power of CPU (Watts)
base_idle_power = 87  # Idle wattage baseline
voltage = 0.9  # average operating voltage

# ========================================================= #

def is_obfuscated(log_file_path):
    try:
        with open(log_file_path, "r") as f:
            content = f.read()
        return "java.lang.RuntimeException" in content
    except FileNotFoundError:
        return False

def log_apk(apk_name: str):
    apk_name = apk_name.removesuffix('.apk')
    logfile = f"apk_logs/{apk_name}.log"
    with open(logfile, "a") as f:
        f.write(f"{apk_name} [START]")

def log_phase(apk_name: str, message: str):
    apk_name = apk_name.removesuffix('.apk')
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    logfile = f"apk_logs/{apk_name}.log"
    with open(logfile, "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")

# ========================================================= #

def write_csv_row(apk_name, obf):
    row = [
        apk_name,
        timmings.get("decompilation", 0),
        timmings.get("fe", 0),
        memory_usages.get("decompilation", 0),
        memory_usages.get("fe", 0),
        temperatures.get("decompilation", 0),
        temperatures.get("fe", 0),
        energy_usages.get("decompilation", 0),
        energy_usages.get("fe", 0),
        disk_usages.get("decompilation", 0),
        disk_usages.get("fe", 0),
        obf
    ]
    with open(output_csv_file, "a", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(row)

# ========================================================= #
# ========== SERVER-BASED METRIC CALCULATION ============== #
# ========================================================= #

def get_cpu_temperature():
    """Returns CPU temperature on server (if available)."""
    try:
        temps = psutil.sensors_temperatures()
        if "coretemp" in temps:
            return temps["coretemp"][0].current
        elif "cpu-thermal" in temps:
            return temps["cpu-thermal"][0].current
        else:
            return 0.0
    except Exception:
        return 0.0


def get_energy_consumption_mAh(time_elapsed_sec, power_watts):
    """Estimates energy usage (in mAh)."""
    try:
        model = pybamm.lithium_ion.DFN()
        sim = pybamm.Simulation(model)
        sim.solve([0, time_elapsed_sec])
    except Exception:
        pass
    energy_consumed_mAh = (power_watts * time_elapsed_sec * 1000) / (voltage * 3600)
    return round(energy_consumed_mAh, 6)


def get_battery_drain_percentage(time_elapsed_sec, power_watts):
    """Estimates battery drain % equivalent (for comparison)."""
    energy_mAh = get_energy_consumption_mAh(time_elapsed_sec, power_watts)
    battery_drain = (energy_mAh / capacity_mAh) * 100
    return round(battery_drain, 6)


def measure_memory():
    """Return total memory usage of this process and children in MiB."""
    me = psutil.Process(os.getpid())
    total_rss = me.memory_info().rss
    for child in me.children(recursive=True):
        try:
            total_rss += child.memory_info().rss
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return total_rss / (1024 * 1024)


def memory_monitor(interval=0.1):
    """Continuously monitor memory usage and temperature."""
    global peak_memory_usage
    while not stop_monitoring.is_set():
        current_mem = measure_memory()
        if current_mem > peak_memory_usage:
            peak_memory_usage = current_mem
        time.sleep(interval)


def get_disk_space():
    """Return used disk space in bytes."""
    total, used, free = shutil.disk_usage(feature_path)
    return used


def start_metric():
    """Start metric monitoring for a given step."""
    global monitor_thread, stop_monitoring, peak_memory_usage
    peak_memory_usage = 0
    stop_monitoring.clear()
    monitor_thread = threading.Thread(target=memory_monitor, daemon=True)
    monitor_thread.start()

    initial_cpu = psutil.cpu_percent(interval=1)
    initial_temp = get_cpu_temperature()
    disk_initial = get_disk_space()
    return initial_cpu, initial_temp, disk_initial


def stop_metric(step, initial_cpu, initial_temp, disk_initial, time_elapsed):
    """Stop metric monitoring and calculate energy/CPU/disk usage."""
    global monitor_thread, stop_monitoring, peak_memory_usage

    stop_monitoring.set()
    if monitor_thread is not None:
        monitor_thread.join()

    final_cpu = psutil.cpu_percent(interval=1)
    final_temp = get_cpu_temperature()
    cpu_usage = psutil.cpu_percent(interval=1)
    power_watts = ((cpu_usage / 100) * TDP) + base_idle_power

    energy_mAh = get_energy_consumption_mAh(time_elapsed, power_watts)
    battery_drainage = get_battery_drain_percentage(time_elapsed, power_watts)

    memory_usages[step] = peak_memory_usage
    temperatures[step] = max(final_temp - initial_temp, 0)
    battery_drain[step] = max(battery_drainage, 0)
    energy_usages[step] = max(energy_mAh, 0)
    disk_usages[step] = get_disk_space() - disk_initial

# ========================================================= #

def process_apk(apk_name, run_number):
    csv_written = False
    apk_path = os.path.join(APK_DIR, apk_name)
    apk_basename = os.path.splitext(apk_name)[0]
    print(f"[INFO] Starting Run {run_number} for APK: {apk_name}", flush=True)

    log_file = os.path.join(OUTPUT_DIR, f"{apk_basename}_logs.txt")
    results_xml = os.path.join(OUTPUT_DIR, f"{apk_basename}_results.xml")

    # ================== Decompilation Phase ================== #
    try:
        initial_cpu, initial_temp, disk_initial = start_metric()
        log_apk(apk_name)
        time.sleep(1)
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
                subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, text=True,timeout=3600)
        except TimeoutExpired:
            log_phase(apk_name, "Decompilation timed out")

            end_time = time.perf_counter()
            stop_metric("decompilation", initial_cpu, initial_temp, disk_initial, end_time - start_time)

            # timmings["fe"] = 0
            # memory_usages["fe"] = 0
            # temperatures["fe"] = 0
            # battery_drain["fe"] = 0
            # energy_usages["fe"] = 0
            # disk_usages["fe"] = 0

            obf = True
            if not csv_written:
                write_csv_row(apk_basename, obf)
                csv_written = True

        end_time = time.perf_counter()
        log_phase(apk_name, "Decompilation ended")
        stop_metric("decompilation", initial_cpu, initial_temp, disk_initial, end_time - start_time)
        timmings["decompilation"] = end_time - start_time
        print(f"Peak memory: {peak_memory_usage:.2f} MB")

        # ================ Feature Extraction Phase ================= #
        initial_cpu, initial_temp, disk_initial = start_metric()
        log_phase(apk_name, "Feature-Saving started")

        start_time = time.perf_counter()
        subprocess.run(["python", "taker_2.py", str(run_number), log_file], check=True)
        end_time = time.perf_counter()

        log_phase(apk_name, "Feature-Saving ended")
        stop_metric("fe", initial_cpu, initial_temp, disk_initial, end_time - start_time)
        timmings["fe"] = end_time - start_time
        obf = is_obfuscated(log_file)
        if not csv_written:
            write_csv_row(apk_basename, obf)
            csv_written = True
        time.sleep(1)

    except Exception as e:
        timmings["fe"] = 0
        memory_usages["fe"] = 0
        temperatures["fe"] = 0
        battery_drain["fe"] = 0
        energy_usages["fe"] = 0
        disk_usages["fe"] = 0
        obf = True
        if not csv_written:
            write_csv_row(apk_basename, obf)
            csv_written = True
        print(f"❌ Failed to process {apk_name}: {str(e)}", flush=True)


def main():
    if len(sys.argv) < 3:
        print("[ERROR] Usage: python3 runner.py <run_number> <apk_name>", flush=True)
        sys.exit(1)
    run_number = int(sys.argv[1])
    apk_name = sys.argv[2]
    print(f"[INFO] runner.py started with args: run_number={run_number}, apk_name={apk_name}", flush=True)
    process_apk(apk_name, run_number)


if __name__ == "__main__":
    main()
