import os
import shutil
import csv
import time
import subprocess
import apktool_script
import indi_feat_extr
import psutil
import threading
import pickle as pkl
from datetime import datetime
import sys
import json
import pandas as pd
import pybamm  # ADDED: server energy estimation library
#======================================================================
output_csv_file = "apk_results.csv"
apk_folder = "../../dexray/final_55"
DECOMPILED_FOLDER = "decompiled_apks"
FEATURE_FOLDER = "feature_folder/"
LOG_DIR = "apk_logs"
ARCHIVE_DIR = LOG_DIR
SOURCE_FOLDER = "../../dexray/final_55"
WORKING_FOLDER = "./"
DESTINATION_FOLDER = "decompiled_apks"

monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature = 0
sampling_interval = 0.1
measure_duration = 10   # ADJUSTED to server default (was 2 on mobile)
baseline_time, baseline_energy_avg, baseline_energy_trap = 0, 0, 0
peak_memory_usage = 0

timmings = {}
memory_usages = {}
temperatures = {}
battery_drain = {}
cpu_changes = {}
disk_usages = {}
energy_usages = {}
processes = {}
ram_usages = {}

# --- TRACK RUN COUNTS FOR EACH APK ---
run_counts = {}

import os
import re
from collections import defaultdict

LOG_DIR = "apk_logs"
apk_log_paths = {}
run_counts = defaultdict(int)

def get_apk_name(pid):
    cmdline = psutil.Process(pid).cmdline()

    apk_path = cmdline[3]
    return os.path.basename(apk_path).replace(".apk", "")

def log_top_data(child_pid, monitor_pid):
    apk_name = get_apk_name(child_pid)
    log_file_path = get_log_filename(apk_name)
    marker_path = os.path.join(LOG_DIR, f".pid_{child_pid}")

    if os.path.exists(marker_path):
        return

    with open(marker_path, 'w') as f:
        f.write("logging")

    # Prime the CPU counter
    try:
        p = psutil.Process(child_pid)
        p.cpu_percent(interval=None)
    except Exception:
        return

    with open(log_file_path, 'a') as f:
        f.write("Timestamp    CPU  MEM\n")

    def monitor():
        try:
            p = psutil.Process(child_pid)
            p.cpu_percent(interval=None)  # Initial call to set up measurement
        except Exception:
            return

        while psutil.pid_exists(child_pid):
            try:
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
                cpu = p.cpu_percent(interval=0.1)
                mem = p.memory_percent()

                with open(log_file_path, 'a') as f:
                    f.write(f"{timestamp} {cpu:.2f} {mem:.2f}\n")

            except Exception:
                break
            time.sleep(0.5)


        try:
            os.remove(marker_path)
        except:
            pass

    threading.Thread(target=monitor, daemon=True).start()

def monitor_children(parent_pid):
    monitor_pid = os.getpid()
    monitored = set()
    while psutil.pid_exists(parent_pid):
        parent = psutil.Process(parent_pid)
        for child in parent.children(recursive=False):
            if child.pid != monitor_pid and child.pid not in monitored:
                log_top_data(child.pid, monitor_pid)
                monitored.add(child.pid)
        time.sleep(0.1)

def launch_monitor():
    while True:
        parent_pid = os.getppid()
        if parent_pid:
            monitor_children(parent_pid)
            break
        time.sleep(0.1)

def initialize_run_counts():
    """Initialize run_counts by scanning existing logs."""
    pattern = re.compile(r"(.+)_run(\d+)\.log")
    for fname in os.listdir(LOG_DIR):
        if fname.endswith(".log"):
            match = pattern.match(fname)
            if match:
                base, run_number = match.groups()
                run_counts[base] = max(run_counts[base], int(run_number))

def get_log_filename(apk_name):
    """Get persistent log file path for the current APK run."""
    if apk_name in apk_log_paths:
        return apk_log_paths[apk_name]  # Reuse same log path if already set
    if not run_counts:
        initialize_run_counts()

    base = apk_name.split('.')[0]
    # run_counts[base] += 1
    if(run_counts[base] == 0):
        run_counts[base] = 1
    else:
        pass
    run_number = run_counts[base]
    log_path = os.path.join(LOG_DIR, f"{base}_run{run_number}.log")
    apk_log_paths[apk_name] = log_path
    return log_path

def log_phase(apk_name: str, message: str):
    """Log phase markers to the APK log file."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    logfile = get_log_filename(apk_name)
    with open(logfile, "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")

#========================================================================================================================================

def write_csv_row(apk_name):
    row = [
        apk_name,
        timmings.get("decompilation", 0),
        timmings.get("fe", 0),
        timmings.get("data_gen", 0),
        timmings.get("prepare_test", 0),
        timmings.get("testing", 0),
        timmings.get("Total", 0),

        memory_usages.get("decompilation", 0),
        memory_usages.get("fe", 0),
        memory_usages.get("data_gen", 0),
        memory_usages.get("prepare_test", 0),
        memory_usages.get("testing", 0),

        temperatures.get("decompilation", 0),
        temperatures.get("fe", 0),
        temperatures.get("data_gen", 0),
        temperatures.get("prepare_test", 0),
        temperatures.get("testing", 0),

        energy_usages.get("decompilation", 0),
        energy_usages.get("fe", 0),
        energy_usages.get("data_gen", 0),
        energy_usages.get("prepare_test", 0),
        energy_usages.get("testing", 0),

        disk_usages.get("decompilation", 0),
        disk_usages.get("fe", 0),
        disk_usages.get("data_gen", 0),
        disk_usages.get("prepare_test", 0),
        disk_usages.get("testing", 0),

    ]
    with open(output_csv_file, "a", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(row)

def reset_metrics():
    timmings.clear()
    memory_usages.clear()
    temperatures.clear()
    battery_drain.clear()
    cpu_changes.clear()
    disk_usages.clear()
    energy_usages.clear()
    processes.clear()
    ram_usages.clear()

# ========================================================= #
# ========== SERVER METRICS (REPLACED MOBILE) ============== #
# ========================================================= #

# Server energy model & config (copied from server file)
capacity_mAh = 5.0
TDP = 290  # Thermal Design Power of CPU (Watts)
base_idle_power = 87  # Idle wattage baseline
voltage = 0.9  # average operating voltage
feature_path = FEATURE_FOLDER  # use existing FEATURE_FOLDER for disk checks

def get_cpu_temperature():
    """Returns CPU temperature on server (if available)."""
    try:
        temps = psutil.sensors_temperatures()
        # try common keys
        for key in ("coretemp", "cpu_thermal", "cpu-thermal", "k10temp"):
            if key in temps and len(temps[key]) > 0:
                return temps[key][0].current
        # fallback to first available sensor reading
        for sensors in temps.values():
            if len(sensors) > 0:
                return sensors[0].current
        return 0.0
    except Exception:
        return 0.0

def get_energy_consumption_mAh(time_elapsed_sec, power_watts):
    """Estimates energy usage (in mAh)."""
    try:
        # attempt a lightweight PyBaMM solve for realism (non-fatal if fails)
        model = pybamm.lithium_ion.DFN()
        sim = pybamm.Simulation(model)
        # run a short solve - we don't use sim output directly, this is just to keep behavior similar to server file
        sim.solve([0, max(1, time_elapsed_sec)])
    except Exception:
        pass
    energy_consumed_mAh = (power_watts * time_elapsed_sec * 1000) / (voltage * 3600)
    return round(energy_consumed_mAh, 6)

def get_battery_drain_percentage(time_elapsed_sec, power_watts):
    """Estimates battery drain % equivalent (for comparison)."""
    energy_mAh = get_energy_consumption_mAh(time_elapsed_sec, power_watts)
    battery_drain_percent = (energy_mAh / capacity_mAh) * 100
    return round(battery_drain_percent, 6)

def measure_memory():
    """Return total memory usage of this process and children in MiB (server-style)."""
    me = psutil.Process(os.getpid())
    total_rss = me.memory_info().rss
    for child in me.children(recursive=True):
        try:
            total_rss += child.memory_info().rss
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return total_rss / (1024 * 1024)

def memory_monitor(interval=0.1):
    """Continuously monitor memory usage and track peak_memory_usage (server-style)."""
    global peak_memory_usage
    while not stop_monitoring.is_set():
        try:
            current_mem = measure_memory()
            if current_mem > peak_memory_usage:
                peak_memory_usage = current_mem
        except Exception:
            pass
        time.sleep(interval)

def get_disk_space():
    """Return used disk space in bytes (server-style)."""
    try:
        total, used, free = shutil.disk_usage(feature_path)
        return used
    except Exception:
        # fallback to 0 if feature_path doesn't exist
        return 0

def start_metric(apk_name, step):
    """
    Compatibility wrapper for start_metric() used in mobile script.
    Starts the memory monitor and a lightweight power sampler thread
    that samples estimated power (based on CPU%) into `samples`.
    Returns the same tuple the mobile script expects.
    """
    global monitor_thread, stop_monitoring, peak_memory_usage
    log_phase(apk_name, f"{step} started")
    peak_memory_usage = 0
    stop_monitoring.clear()
    monitor_thread = threading.Thread(target=memory_monitor, daemon=True)
    monitor_thread.start()

    # initial readings
    initial_cpu = psutil.cpu_percent(interval=1)
    initial_temp = get_cpu_temperature()
    disk_initial = get_disk_space()

    # create sampling constructs compatible with mobile `stop_metric`
    samples = []
    stop_event = threading.Event()

    def sampler():
        # append estimated power samples (Watts) periodically
        while not stop_event.is_set():
            try:
                cpu_pct = psutil.cpu_percent(interval=None)
                # approximate power: (cpu_pct/100) * TDP + base idle
                power = ((cpu_pct / 100.0) * TDP) + base_idle_power
                samples.append(power)
            except Exception:
                # in case psutil errors, append base idle
                samples.append(base_idle_power)
            time.sleep(sampling_interval)

    sampler_thread = threading.Thread(target=sampler, daemon=True)
    sampler_thread.start()

    # Keep compatibility: mobile expects (temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples)
    memory_initial = measure_memory()
    temp_initial = initial_temp
    return temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples

def stop_metric(cnt, apk_name, step, temp_initial, memory_initial, disk_initial, time_elapsed, stop_event, sampler_thread, samples, baseline_time, baseline_energy_trap):
    """
    Compatibility wrapper for stop_metric(...) used in mobile script.
    Uses server-style calculations to populate global metric dicts.
    """
    # small wait to allow last samples to be collected (mirrors mobile behavior)
    time.sleep(2)
    log_phase(apk_name, f"{step} ended")

    global monitor_thread, peak_memory_usage, stop_monitoring

    # stop memory monitor
    stop_monitoring.set()
    if monitor_thread is not None:
        monitor_thread.join()

    # stop sampler thread and wait
    stop_event.set()
    if sampler_thread is not None:
        sampler_thread.join(timeout=5)

    # Compute average_power from collected samples (Watts)
    average_power = 0.0
    if len(samples) > 0:
        average_power = sum(samples) / len(samples)
    else:
        # fallback: estimate from current CPU usage
        try:
            cpu_now = psutil.cpu_percent(interval=1)
            average_power = ((cpu_now / 100.0) * TDP) + base_idle_power
        except Exception:
            average_power = base_idle_power

    # energy estimation (mAh) using server model
    energy_mAh = get_energy_consumption_mAh(time_elapsed, average_power)

    # battery drain percentage equivalent (server model)
    battery_drain_percent = get_battery_drain_percentage(time_elapsed, average_power)

    # temperature difference (server-style)
    final_temp = get_cpu_temperature()
    temp_delta = max(final_temp - temp_initial, 0)

    # memory usage: peak minus initial
    # peak_memory_usage is in MiB already
    mem_delta = max(peak_memory_usage - memory_initial, 0)

    memory_usages[step] = mem_delta
    temperatures[step] = temp_delta
    battery_drain[step] = max(battery_drain_percent, 0)
    energy_usages[step] = max(energy_mAh, 0)
    disk_usages[step] = max(get_disk_space() - disk_initial, 0)

    timmings[step] = time_elapsed
    if timmings.get("Total") is None:
        timmings["Total"] = 0
    timmings["Total"] += time_elapsed

# ========================================================= #

# Paths

def initialize_csv():
    header = [
        "APK Name", "Decompilation Time (s)", "Feature Extraction Time (s)", "Data gen time (s)", "Test Preparation Time (s)", "Testing Time (s)", "Total Time (s)",
        "Decompilation Memory (MB)", "Feature Extraction Memory (MB)", "Data gen Memory (MB)", "Test Preparation Memory (MB)", "Testing Memory (MB)",
        "Decompilation Temperature (°C)", "Feature Extraction Temperature (°C)", "Data gen Temperature (°C)", "Test Preparation Temperature (°C)", "Testing Temperature (°C)",
        "Decompilation Energy (J)", "Feature Extraction Energy (J)", "Data gen Energy (J)", "Test Preparation Energy (J)", "Testing Energy (J)",
        "Decompilation Disk Usage (MB)", "Feature Extraction Disk Usage (MB)", "Data gen Disk Usage (MB)", "Test Preparation Disk Usage (MB)", "Testing Disk Usage (MB)"
    ]
    with open(output_csv_file, "w", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(header)

def prepare_environment():
    os.makedirs(SOURCE_FOLDER, exist_ok=True)
    os.makedirs(FEATURE_FOLDER, exist_ok=True)
    os.makedirs(DESTINATION_FOLDER, exist_ok=True)
    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)

def archive_log(apk_name: str):
    """Move the log file to an archive location after the process ends."""
    logfile = os.path.join(LOG_DIR, f"d.log")

    if os.path.exists(logfile):  # Ensure log file exists before moving
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        archive_file = os.path.join(ARCHIVE_DIR, f"run_{apk_name}_{timestamp}.log")
        shutil.move(logfile, archive_file)
        print(f"Log file archived: {archive_file}")

def main():

    pid = os.fork()
    if pid == 0:
        print(f"Child pid is {os.getpid()}")
        launch_monitor()
        os._exit(0)
    else:
        # initialize_csv()
        if os.path.exists(output_csv_file):
            print("CSV file already exists. Appending data.")
        else:
            print("CSV file does not exist. Creating a new one.")
            initialize_csv()
        prepare_environment()
        start = datetime.now()
        start_idx = 1

    #initialize_csv()

        df = pd.read_csv(output_csv_file)


        # Get the list of APK files
        apk_files = [f for f in os.listdir(SOURCE_FOLDER) if f.endswith(".apk")]

        apk_files_to_process = [
            apk for apk in apk_files if df[df["APK Name"] == apk].shape[0] < 5
        ]

        print(f"Total APKs to process: {len(apk_files_to_process)}")

        for apk in apk_files_to_process:
            for i in range(5):
                reset_metrics()
                apk_name = apk.rsplit(".apk", 1)[0]
                if(os.path.exists(os.path.join(FEATURE_FOLDER,apk_name+'.feature'))):
                    print("feature file exists",apk_name)
                    #continue
                temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples = start_metric(apk_name, "decompilation")
                start_time = time.time()


                cmd = ["python3", "apktool_script.py", apk_folder, apk, DECOMPILED_FOLDER]
                subprocess.run(cmd, check=True)

                time_elapsed = time.time() - start_time
                stop_metric(1, apk_name, "decompilation", temp_initial, memory_initial, disk_initial, time_elapsed, stop_event, sampler_thread, samples, baseline_time, baseline_energy_trap)


                temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples = start_metric(apk_name, "fe")
                start_time = time.time()

                cmd = ["python3", "indi_feat_extr.py", os.path.join(DECOMPILED_FOLDER, apk_name),apk_name]



                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    check=True
                )


                features = json.loads(result.stdout)
                print("Feature extraction complete.")
                print("=================================================================================")

                time_elapsed = time.time() - start_time
                stop_metric(1, apk_name, "fe", temp_initial, memory_initial, disk_initial, time_elapsed, stop_event, sampler_thread, samples, baseline_time, baseline_energy_trap)

                # Data generation step
                temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples = start_metric(apk_name, "data_gen")
                start_time = time.time()


                cmd = ["python3", "save_features.py", FEATURE_FOLDER, apk_name, os.path.join(FEATURE_FOLDER, apk_name + '.feature')]
                subprocess.run(cmd, input=json.dumps(features), text=True, check=True)


                time_elapsed = time.time() - start_time
                stop_metric(1, apk_name, "data_gen", temp_initial, memory_initial, disk_initial, time_elapsed, stop_event, sampler_thread, samples, baseline_time, baseline_energy_trap)

                temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples = start_metric(apk_name, "prepare_test")
                start_time = time.time()


                cmd = ["python3", "make_libsvm.py", FEATURE_FOLDER, apk_name]
                subprocess.run(cmd, check=True)


                time_elapsed = time.time() - start_time
                stop_metric(1, apk_name, "prepare_test", temp_initial, memory_initial, disk_initial, time_elapsed, stop_event, sampler_thread, samples, baseline_time, baseline_energy_trap)


                temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples = start_metric(apk_name, "testing")
                start_time = time.time()


                cmd = ["python3", "testing.py", FEATURE_FOLDER, apk_name, "./checkpoints/PassiveAggressive_15k_latest.libsvm.pkl", "./checkpoints/RandomForest_15k_latest.libsvm.pkl", "./checkpoints/SGD_15k_latest.libsvm.pkl", "./checkpoints/SVM_15k_latest.libsvm.pkl"]
                subprocess.run(cmd, check=True)


                time_elapsed = time.time() - start_time
                stop_metric(1, apk_name, "testing", temp_initial, memory_initial, disk_initial, time_elapsed, stop_event, sampler_thread, samples, baseline_time, baseline_energy_trap)

                write_csv_row(os.path.basename(apk))
            # print("apk processed")

if __name__ == "__main__":
    main()
