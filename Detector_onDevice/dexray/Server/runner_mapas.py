import subprocess
import os
import sys
import math
import psutil
import os
import time
import csv
import shutil
import threading
import logging 


APK_DIR = "../final_55"
SOOT_JAR = "./soot-infoflow-cmd/target/soot-infoflow-cmd-jar-with-dependencies.jar"
PLATFORM_PATH = "./android-platform/platforms"
SOURCES_SINKS = "./SourcesAndSinks.txt"
OUTPUT_DIR = "./output"

# Ensure directories exist
os.makedirs(OUTPUT_DIR, exist_ok=True)

output_csv_file = "master_runner.csv"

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

run_number = int(sys.argv[1])

def is_obfuscated(log_file_path):
    try:
        with open(log_file_path, "r") as f:
            content = f.read()
        return "java.lang.RuntimeException" in content
    except FileNotFoundError:
        return False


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

def write_csv_row(apk_name,obf):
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
        obf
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

def start_metric():
    global monitor_thread, stop_monitoring,peak_memory_usage
    peak_memory_usage=0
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

    average_power = sum(samples) / len(samples) if len(samples) > 0 else 0
    energy_consumed_avg = average_power * time_elapsed

    effective_interval = time_elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval
    energy_consumed_trap = 0
    if len(samples) > 1:
        for i in range(len(samples) - 1):
            energy_consumed_trap += ((samples[i] + samples[i+1]) / 2) * effective_interval

    # net_energy_avg = energy_consumed_avg - (time_elapsed * baseline_energy_avg / baseline_time)
    net_energy_trap = net_energy_trap = energy_consumed_trap - (time_elapsed * baseline_energy_trap / baseline_time if baseline_time != 0 else 0)
    # temp_final = get_temperature()
    # temp_change=temp_final-temp_initial
    # memory_change=memory_final-memory_initial
    disk_usages[step]=get_disk_space()-disk_initial
    temperatures[step]=max(peak_temperature-temp_initial,0)
    memory_usages[step]=peak_memory_usage
    battery_drainage=battery_drain_percentage(net_energy_trap)
    battery_drain[step]=max(battery_drainage,0)
    timmings[step]=time_elapsed
    # cpu_changes[step]=max(round(final_cpu , 5)-initial_cpu,0)
    energy_usages[step]= max(energy_consumed_avg,0)
#====================================================================================================#

def process_apk(apk_name, run_number):
    csv_written=False
    apk_path = os.path.join(APK_DIR, apk_name)
    apk_basename = os.path.splitext(apk_name)[0]
    print(f"[INFO] Starting Run {run_number} for APK: {apk_name}", flush=True)

    # Baseline Energy Measurement
    print("Measuring baseline consumption (no extra workload)...")
    baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
    print("Baseline Energy (Average method, J):", round(baseline_energy_avg, 2))
    print("Baseline Energy (Trapezoidal method, J):", round(baseline_energy_trap, 2))
    print("Battery drain (Avg method %):", round(battery_drain_percentage(baseline_energy_avg), 2))
    print("Battery drain (Trap method %):", round(battery_drain_percentage(baseline_energy_trap), 2))
    print("Baseline Time Elapsed (s):", baseline_time)

    # File Paths
    log_file = os.path.join(OUTPUT_DIR, f"{apk_basename}_logs.txt")
    results_xml = os.path.join(OUTPUT_DIR, f"{apk_basename}_results.xml")

    # ================== Decompilation Phase ==================
    try:
        temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples = start_metric()
        log_apk(apk_name)
        log_phase(apk_name, "Decompilation started")
        time.sleep(2)

        start_time = time.perf_counter()
        # command = [
        #     "java", "-Xmx4g", "-jar", SOOT_JAR,
        #     "-a", apk_path,
        #     "-p", PLATFORM_PATH,
        #     "-s", SOURCES_SINKS,
        #     "-o", results_xml,
        #     "-im",                      # Enable implicit flows
        #     "--mergeDexFiles",         # Merge multi-dex
        #     "--noStaticFlows",         # Avoid static field-related crashes
        #     "--pathAgnostic",          # Faster, more conservative
        #     "--alias-flow-ins"         # Optional: more precise
        # ]

        FLOWDROID_JAR = (
            "soot-infoflow-cmd/target/"
            "soot-infoflow-cmd-jar-with-dependencies.jar"
        )

        command = [
            "java", "-Xmx4g",
            "-jar", FLOWDROID_JAR,

            # --- mandatory inputs ---
            "-a", apk_path,           # full path to your .apk
            "-p", PLATFORM_PATH,      # e.g. ${HOME}/Android/Sdk/platforms
            "-s", SOURCES_SINKS,      # e.g. SourcesAndSinks.txt
            "-o", results_xml,        # e.g. flows.xml

            # --- analysis options ---
            "-d",                     # --mergedexfiles
            "-ns",                    # --nostatic (no static‐field flows)
            "-i", "ALL",              # --implicit ALL
            "-pr", "NONE",            # --pathreconstructionmode NONE
            "-af",                    # --aliasflowins (flow‐insensitive aliasing)

            # --- tolerate malformed manifest ---
            "-lp"                     # --lenientparsing
        ]




        from subprocess import TimeoutExpired  # Add at top if not already

        try:
            with open(log_file, "w") as log:
                subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, text=True, timeout=900)
        except TimeoutExpired:
            log_phase(apk_name, "Decompilation timed out")

            end_time = time.perf_counter()
            stop_metric("decompilation", temp_initial, memory_initial, disk_initial, end_time - start_time, stop_event, sampler_thread, samples)

            timmings["fe"] = 0  # mark feature extraction skipped
            memory_usages["fe"] = 0
            temperatures["fe"] = 0
            battery_drain["fe"] = 0
            energy_usages["fe"] = 0
            disk_usages["fe"] = 0

            # Check if APK is obfuscated
            obf = True

            # Write to CSV with obf marked
            if not csv_written:
                write_csv_row(apk_basename, obf)
                csv_written=True
           


        end_time = time.perf_counter()
        log_phase(apk_name, "Decompilation ended")
        stop_metric("decompilation", temp_initial, memory_initial, disk_initial, end_time - start_time, stop_event, sampler_thread, samples)
        timmings["decompilation"] = end_time - start_time
        global peak_memory_usage
        print(peak_memory_usage)

        # ================ Feature Extraction Phase =================
        temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples = start_metric()
        log_phase(apk_name, "Feature-Saving started")
        time.sleep(2)
        start_time = time.perf_counter()
        
        try:
            subprocess.run(["python", "taker_2.py",str(run_number), log_file], check=True)
        except subprocess.CalledProcessError as taker_err:
            print(f"[!] taker_2.py failed for {apk_name}: {str(taker_err)}")
        
        end_time = time.perf_counter()
        log_phase(apk_name, "Feature-Saving ended")
        stop_metric("fe", temp_initial, memory_initial, disk_initial, end_time - start_time, stop_event, sampler_thread, samples)
        timmings["fe"] = end_time - start_time
        obf = is_obfuscated(log_file)
        if not csv_written:
            write_csv_row(apk_basename,obf)
            csv_written=True
        time.sleep(1)

    except Exception as e:
        timmings["fe"] = 0  # mark feature extraction skipped
        memory_usages["fe"] = 0
        temperatures["fe"] = 0
        battery_drain["fe"] = 0
        energy_usages["fe"] = 0
        disk_usages["fe"] = 0

        # Check if APK is obfuscated
        obf = True

        # Write to CSV with obf marked
        if not csv_written:
            write_csv_row(apk_basename, obf)
            csv_written=True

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
