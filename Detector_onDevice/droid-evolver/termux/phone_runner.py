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
#======================================================================
output_csv_file = "apk_results.csv"
apk_folder = "../final_55"
DECOMPILED_FOLDER = "decompiled_apks"
FEATURE_FOLDER = "feature_folder/"
LOG_DIR = "apk_logs"
ARCHIVE_DIR = LOG_DIR
SOURCE_FOLDER = "../final_55"
WORKING_FOLDER = "./" 
DESTINATION_FOLDER = "decompiled_apks"  

monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature = 0
sampling_interval = 0.1
measure_duration = 2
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

# def get_log_filename2(apk_name):
#     """Get persistent log file path for the current APK run."""
#     if apk_name in apk_log_paths:
#         return apk_log_paths[apk_name]  # Reuse same log path if already set
#     if not run_counts:
#         initialize_run_counts()

#     base = apk_name.split('.')[0]
#     run_number = run_counts[base]
#     log_path = os.path.join(LOG_DIR, f"{base}_run{run_number}.log")
#     apk_log_paths[apk_name] = log_path
#     return log_path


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

        battery_drain.get("decompilation", 0),
        battery_drain.get("fe", 0),
        battery_drain.get("data_gen", 0),
        battery_drain.get("prepare_test", 0),
        battery_drain.get("testing", 0),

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

#========================================================================================================================================
voltage_path = "/sys/class/power_supply/battery/voltage_now"
current_path = "/sys/class/power_supply/battery/current_now"
temperature_path = "/sys/class/power_supply/battery/temp"
#========================================================================================================================================

def read_value(path):
    with open(path, "r") as f:
        return int(f.read().strip())

# def get_disk_space_decomp():
#     total, used, free = shutil.disk_usage(FEATURE_FOLDER)
#     return used


#===================================================================================
def get_decompiled_folder_size(apk_name):
    """
    Returns the total size in bytes of the decompiled folder for a specific APK.
    Assumes folder structure: DECOMPILED_FOLDER/apkhash/
    """
    apk_hash = apk_name.split('.')[0]
    folder_path = os.path.join(DECOMPILED_FOLDER, apk_hash)
    total_size = 0
    for dirpath, _, filenames in os.walk(folder_path):
        for f in filenames:
            fp = os.path.join(dirpath, f)
            if os.path.exists(fp):
                total_size += os.path.getsize(fp)
    return total_size/(1024*1024)  # Convert to MB


def get_feature_file_size(apk_name):
    """
    Returns the size in bytes of the feature file for a specific APK.
    Assumes file path: FEATURE_FOLDER/apkhash.feature
    """
    apk_hash = apk_name.split('.')[0]
    feature_file = os.path.join(FEATURE_FOLDER, f"{apk_hash}.feature")
    if os.path.isfile(feature_file):
        return os.path.getsize(feature_file)/(1024*1024)
    return 0

def get_libsvm_file_size(apk_name):
    """
    Returns the size in bytes of the feature file for a specific APK.
    Assumes file path: FEATURE_FOLDER/apkhash.feature
    """
    apk_hash = apk_name.split('.')[0]
    feature_file = os.path.join(FEATURE_FOLDER, f"{apk_hash}.libsvm")
    if os.path.isfile(feature_file):
        return os.path.getsize(feature_file)/(1024*1024)
    return 0

#===================================================================================

def get_temperature():
    return read_value(temperature_path) / 10

def measure_memory():
    return psutil.Process(os.getpid()).memory_info().rss / float(1024 * 1024)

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
        return max(voltage_u, 3.7 * 1e6) / 1e6
    except Exception:
        return default_voltage

def battery_drain_percentage(energy_consumed_joules):
    with open("/sys/class/power_supply/battery/charge_full", "r") as f:
        charge_full_uAh = int(f.read().strip())
    charge_full_Ah = abs(charge_full_uAh / 1e6)
    nominal_voltage = get_nominal_voltage()
    return (energy_consumed_joules / (charge_full_Ah * nominal_voltage * 3600)) * 100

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
    time.sleep(measure_duration)

    stop_event.set()
    sampler_thread.join()

    elapsed = measure_duration
    average_power = sum(samples) / len(samples)
    energy_avg = average_power * elapsed

    interval_eff = elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval
    energy_trap = sum(((samples[i] + samples[i+1]) / 2) * interval_eff for i in range(len(samples)-1)) if len(samples) > 1 else 0

    return elapsed, energy_avg, energy_trap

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

def start_metric(apk_name, step):
    global monitor_thread, stop_monitoring
    stop_monitoring.clear()
    monitor_thread = threading.Thread(target=memory_monitor, daemon=True)
    monitor_thread.start()

    samples = []
    temp_initial = get_temperature()
    memory_initial = measure_memory()
    disk_initial = 0

    stop_event = threading.Event()
    start_signal = threading.Event()
    sampler_thread = threading.Thread(target=sample_power, args=(samples, sampling_interval, stop_event, start_signal))
    sampler_thread.start()
    start_signal.set()
    

    log_phase(apk_name, f"{step} started")
    return temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples

    
def stop_metric(cnt, apk_name, step, temp_initial, memory_initial,disk_initial,time_elapsed,stop_event,sampler_thread,samples,baseline_time, baseline_energy_trap):
    time.sleep(2)
    log_phase(apk_name, f"{step} ended")

    #=============================================

    global monitor_thread, peak_memory_usage, stop_monitoring
    stop_monitoring.set()
    if monitor_thread is not None:
        monitor_thread.join()
    stop_event.set()
    sampler_thread.join()

    average_power = sum(samples) / len(samples)
    energy_consumed_avg = average_power * time_elapsed

    effective_interval = time_elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval
    energy_consumed_trap = 0
    if len(samples) > 1:
        for i in range(len(samples) - 1):
            energy_consumed_trap += ((samples[i] + samples[i+1]) / 2) * effective_interval

    net_energy_trap = energy_consumed_trap - (time_elapsed * baseline_energy_trap / baseline_time)

    #=============================================

    timmings[step]=time_elapsed
    # disk_usages[step]=get_disk_space()-disk_initial
    if(step == "decompilation"):
        disk_usages[step]=get_decompiled_folder_size(apk_name)
    elif(step == "data_gen"):
        disk_usages[step]=get_feature_file_size(apk_name)
    elif(step == "prepare_test"):
        disk_usages[step]=get_libsvm_file_size(apk_name)
    temperatures[step]=max(peak_temperature-temp_initial,0)
    memory_usages[step]=max((peak_memory_usage-memory_initial)/1024*1024,0)
    battery_drainage=battery_drain_percentage(net_energy_trap)
    battery_drain[step]=max(battery_drainage,0)
    energy_usages[step]= max(energy_consumed_avg,0)
    if(timmings.get('Total') == None):
        timmings["Total"]=0
    timmings["Total"]+=time_elapsed



#======================================================================

# Paths

def initialize_csv():
    header = [
        "APK Name", "Decompilation Time (s)", "Feature Extraction Time (s)", "Data gen time (s)", "Test Preparation Time (s)", "Testing Time (s)", "Total Time (s)",
        "Decompilation Memory (MB)", "Feature Extraction Memory (MB)", "Data gen Memory (MB)", "Test Preparation Memory (MB)", "Testing Memory (MB)",
        "Decompilation Temperature (°C)", "Feature Extraction Temperature (°C)", "Data gen Temperature (°C)", "Test Preparation Temperature (°C)", "Testing Temperature (°C)",
        "Decompilation Battery Drain (%)", "Feature Extraction Battery Drain (%)", "Data gen Battery Drain (%)", "Test Preparation Battery Drain (%)", "Testing Battery Drain (%)",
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
            print("Measuring baseline consumption (no extra workload)...")
            baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
            print("Baseline Energy (Trapezoidal method, J):", round(baseline_energy_trap, 2))
            print("Battery drain based on Trapezoidal integration (%):", round(battery_drain_percentage(baseline_energy_trap), 2))
            print("Baseline Time Elapse (s):", baseline_time)
            print()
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
