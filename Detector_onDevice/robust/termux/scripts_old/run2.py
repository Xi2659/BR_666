import logging
from pathlib import Path
import os
import subprocess
import sys
import time
import shutil
import threading
import psutil
import csv
from datetime import datetime
from paths import *
import torch

# Constants for all file/directory paths
PHASE_TIMEOUT = 60 * 20   # 5 minutes per phase (change as needed)

CONSTANTS = {
    'BASE_DIR': '/root/robust/robustpaper/codes/test/benchmarking',

    'INPUT_CSV': INPUT_CSV,
    'RESULTS_CSV': MASTER_CSV_BENCH_RESULTS,
    'PROCESSED_CSV': CHECKPOINT_CSV_BENCH_RESULT,

    'LOG_DIR': CPU_LOG_DIR_BENCH_RESULT,
    'ARCHIVE_DIR': ARCHIVE_DIR_CPU_LOG_BENCH_RESULT,

    'ENERGY_LOG': LOG_FILE_BENCH_RESULT,


    # decompilation
    'DECOMPILATION_TOOL_PATH': DECOMP_TOOL_ROOT,
    'DECOMPILATION_DISK_PATH': GRAPH_ROOT,

    #feature extraction
    'FEATURE_EXTRACTION_SCRIPT': FEATURE_EXTRACTION_SCRIPT,
    'FEATURE_EXTRACTION_DISK_PATH': FEATURE_EXTRACTION_INTERMEDIATE_RESULTS,
    # 'FEATURE_EXTRACTION_DISK_PATH': FEATURE_SAVING_RESULT_EMBEDDINGS_ROOT,


    #feature saving
    'FEATURE_SAVING_SCRIPT': FEATURE_SAVING_SCRIPT,
    'FEATURE_SAVING_DISK_PATH': FEATURE_SAVING_RESULT_EMBEDDINGS_ROOT,


    #classification
    'TESTING_SCRIPT': TESTING_SCRIPT,
    'TESTING_DISK_PATH': TESTING_RESULTS
    }



# Constants and configurations
sampling_interval = 0.1
measure_duration = 10

# Global variables for monitoring
monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature = 0
peak_memory_usage = 0
baseline_time, baseline_energy_avg, baseline_energy_trap = 0, 0, 0

# Measurement dictionaries
timmings = {}
memory_usages = {}
temperatures = {}
battery_drain = {}
disk_usages = {}
energy_usages = {}
processes = {}
ram_usages = {}

# Configure logging
logging.basicConfig(filename=CONSTANTS['ENERGY_LOG'], level=logging.INFO,
                    format="%(asctime)s - %(levelname)s - %(message)s")

# Battery measurement paths (Android-specific)
voltage_path = "/sys/class/power_supply/battery/voltage_now"
current_path = "/sys/class/power_supply/battery/current_now"
temperature_path = "/sys/class/power_supply/battery/temp"
BYTES_TO_MB = 1024 * 1024 
def read_value(path):
    """Read a value from a sysfs file."""
    try:
        with open(path, "r") as f:
            return int(f.read().strip())
    except (FileNotFoundError, PermissionError, ValueError) as e:
        logging.error(f"Failed to read {path}: {str(e)}")
        return 0

def get_disk_space(disk_path):
    """Returns used disk space in bytes for the feature path."""
    try:
        #total, used, free = shutil.disk_usage(CONSTANTS['FEATURE_PATH'])
        #print(total, used, free)
        result = subprocess.run(['du', '-sb', disk_path], capture_output=True, text=True)
        print(result.stdout)
        res_mb=int(result.stdout.split()[0]) / BYTES_TO_MB
        return res_mb
       # return used
    except Exception as e:
        logging.error(f"Disk space measurement failed: {str(e)}")
        return 0

def get_temperature():
    """Returns battery temperature in Celsius."""
    try:
        return read_value(temperature_path) / 10
    except Exception as e:
        logging.error(f"Temperature measurement failed: {str(e)}")
        return 0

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
    """Calculates current power usage in Watts."""
    try:
        voltage_u = read_value(voltage_path)
        current_u = read_value(current_path)
        voltage_V = voltage_u / 1e6
        current_A = abs(current_u / 1e6)
        return voltage_V * current_A
    except Exception as e:
        logging.error(f"Power calculation failed: {str(e)}")
        return 0

def get_nominal_voltage(default_voltage=3.7):
    """Returns the battery's nominal voltage."""
    try:
        with open("/sys/class/power_supply/battery/constant_charge_voltage", "r") as f:
            voltage_u = int(f.read().strip())
        if voltage_u < 0:
            voltage_u = 3.7 * 1e6
        return voltage_u / 1e6
    except Exception:
        return default_voltage

def battery_drain_percentage(energy_consumed_joules):
    """Calculates battery drain percentage based on energy consumed."""
    try:
        with open("/sys/class/power_supply/battery/charge_full", "r") as f:
            charge_full_uAh = int(f.read().strip())
        charge_full_Ah = abs(charge_full_uAh / 1e6)
        nominal_voltage = get_nominal_voltage()
        full_energy_Wh = charge_full_Ah * nominal_voltage
        full_energy_J = full_energy_Wh * 3600
        print(f"Energy Consumed (J): {energy_consumed_joules}, Full Energy (J): {full_energy_J}")
        print(f"Battery Drain (%): {(energy_consumed_joules / full_energy_J) * 100}")
        return (energy_consumed_joules / full_energy_J) * 100
    except Exception as e:
        logging.error(f"Battery drain calculation failed: {str(e)}")
        return 0

def sample_power(samples, interval, stop_event, start_signal):
    """Wait for a start signal then continuously sample power until stop_event is set."""
    try:
        start_signal.wait()
        while not stop_event.is_set():
            samples.append(get_power())
            time.sleep(interval)
    except Exception as e:
        logging.error(f"Power sampling thread failed: {str(e)}")

def measure_energy(sampling_interval, measure_duration):
    """Measures energy consumption over a specified duration."""
    samples = []
    stop_event = threading.Event()
    start_signal = threading.Event()

    sampler_thread = threading.Thread(
        target=sample_power,
        args=(samples, sampling_interval, stop_event, start_signal)
    )
    sampler_thread.start()

    try:
        start_signal.set()
        start_time = time.perf_counter()
        time.sleep(measure_duration)
        end_time = time.perf_counter()

        stop_event.set()
        sampler_thread.join()

        time_elapsed = end_time - start_time

        if not samples:
            logging.warning("No power samples collected")
            return time_elapsed, 0, 0

        average_power = sum(samples) / len(samples)
        energy_avg = average_power * time_elapsed

        effective_interval = time_elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval
        energy_trap = 0
        if len(samples) > 1:
            for i in range(len(samples) - 1):
                energy_trap += ((samples[i] + samples[i+1]) / 2) * effective_interval

        return time_elapsed, energy_avg, energy_trap
    except Exception as e:
        logging.error(f"Energy measurement failed: {str(e)}")
        stop_event.set()
        if sampler_thread.is_alive():
            sampler_thread.join()
        return 0, 0, 0

def start_metric(apk_name,disk_path):
    """Starts all monitoring threads and returns initial metrics."""
    global monitor_thread, stop_monitoring, peak_memory_usage, peak_temperature

    peak_memory_usage = 0  # Reset peaks per phase
    peak_temperature = 0

    try:
        stop_monitoring.clear()
        monitor_thread = threading.Thread(target=memory_monitor, daemon=True)
        monitor_thread.start()

        temp_initial = get_temperature()
        memory_initial = measure_memory()
        disk_initial = get_disk_space(disk_path)

        logging.info(f"Initial temperature: {temp_initial}")

        samples = []
        stop_event = threading.Event()
        start_signal = threading.Event()

        sampler_thread = threading.Thread(
            target=sample_power,
            args=(samples, sampling_interval, stop_event, start_signal)
        )
        sampler_thread.start()

        start_signal.set()

        return temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples
    except Exception as e:
        logging.error(f"Failed to start metrics: {str(e)}")
        raise

def stop_metric(step, temp_initial, memory_initial, disk_initial, time_elapsed, stop_event, sampler_thread, samples, apk_name,disk_path):
    """Stops monitoring and calculates final metrics."""
    global monitor_thread, peak_memory_usage, stop_monitoring

    try:
        stop_monitoring.set()
        if monitor_thread is not None:
            monitor_thread.join(timeout=1.0)

        stop_event.set()
        sampler_thread.join(timeout=1.0)

        if not samples:
            logging.warning("No power samples collected during monitoring")
            average_power = 0
            energy_consumed_avg = 0
            energy_consumed_trap = 0
        else:
            average_power = sum(samples) / len(samples)
            energy_consumed_avg = average_power * time_elapsed

            effective_interval = time_elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval
            energy_consumed_trap = 0
            if len(samples) > 1:
                for i in range(len(samples) - 1):
                    energy_consumed_trap += ((samples[i] + samples[i+1]) / 2) * effective_interval

        if baseline_time != 0:
            net_energy_trap = energy_consumed_trap - (time_elapsed * baseline_energy_trap / baseline_time)
        else:
            net_energy_trap = energy_consumed_trap

        disk_usages[step] = max(get_disk_space(disk_path) - disk_initial, 0)
        temperatures[step] = max(peak_temperature - temp_initial, 0)
        memory_usages[step] = max(peak_memory_usage - memory_initial, 0)
        battery_drainage = battery_drain_percentage(net_energy_trap)
        battery_drain[step] = max(battery_drainage, 0)
        timmings[step] = time_elapsed
        energy_usages[step] = max(energy_consumed_avg, 0)

        return {
            "time": time_elapsed,
            "memory": memory_usages[step],
            "temp": temperatures[step],
            "battery": battery_drain[step],
            "energy": energy_usages[step],
            "disk": disk_usages[step]
        }
    except Exception as e:
        logging.error(f"Failed to stop metrics: {str(e)}")
        return {
            "time": 0,
            "memory": 0,
            "temp": 0,
            "battery": 0,
            "energy": 0,
            "disk": 0
        }

def log_apk(apk_name: str):
    """Initialize APK-specific log file."""
    try:
        os.makedirs(CONSTANTS['LOG_DIR'], exist_ok=True)
        logfile = os.path.join(CONSTANTS['LOG_DIR'], f"{apk_name}.log")
        with open(logfile, "a") as f:
            f.write(f"{apk_name} [START] {datetime.now()}\n")
    except Exception as e:
        logging.error(f"Failed to create APK log: {str(e)}")

def log_phase(apk_name: str, message: str):
    """Log phase markers to APK log."""
    try:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        logfile = os.path.join(CONSTANTS['LOG_DIR'], f"{apk_name}.log")
        with open(logfile, "a") as f:
            f.write(f"{timestamp} [PHASE] {message}\n")
    except Exception as e:
        logging.error(f"Failed to log phase: {str(e)}")
def write_results(apk_name: str, run_number: int, phase_metrics: dict):
    """Write or update results in CSV for a given APK and run number."""
    row = {
        "APK Name": apk_name,
        "run_number": run_number,
        "Decompilation Time (s)": phase_metrics.get("Decompilation", {}).get("time", 0),
        "Decompilation Memory (MB)": phase_metrics.get("Decompilation", {}).get("memory", 0),
        "Decompilation Temperature (c)": phase_metrics.get("Decompilation", {}).get("temp", 0),
        "Decompilation Battery (%)": phase_metrics.get("Decompilation", {}).get("battery", 0),
        "Decompilation Energy (j)": phase_metrics.get("Decompilation", {}).get("energy", 0),
        "Decompilation Disk Usage (MB)": phase_metrics.get("Decompilation", {}).get("disk", 0),
        "Feature Extraction 1 Time (s)": phase_metrics.get("Feature Extraction 1", {}).get("time", 0),
        "Feature Extraction 1 Memory (MB)": phase_metrics.get("Feature Extraction 1", {}).get("memory", 0),
        "Feature Extraction 1 Temperature (c)": phase_metrics.get("Feature Extraction 1", {}).get("temp", 0),
        "Feature Extraction 1 Battery (%)": phase_metrics.get("Feature Extraction 1", {}).get("battery", 0),
        "Feature Extraction 1 Energy (j)": phase_metrics.get("Feature Extraction 1", {}).get("energy", 0),
        "Feature Extraction 1 Disk Usage (MB)": phase_metrics.get("Feature Extraction 1", {}).get("disk", 0),
        "Feature Saving Time (s)": phase_metrics.get("Feature Saving", {}).get("time", 0),
        "Feature Saving Memory (MB)": phase_metrics.get("Feature Saving", {}).get("memory", 0),
        "Feature Saving Temperature (c)": phase_metrics.get("Feature Saving", {}).get("temp", 0),
        "Feature Saving Battery (%)": phase_metrics.get("Feature Saving", {}).get("battery", 0),
        "Feature Saving Energy (j)": phase_metrics.get("Feature Saving", {}).get("energy", 0),
        "Feature Saving Disk Usage (MB)": phase_metrics.get("Feature Saving", {}).get("disk", 0),
        "Testing Time (s)": phase_metrics.get("Testing", {}).get("time", 0),
        "Testing Memory (MB)": phase_metrics.get("Testing", {}).get("memory", 0),
        "Testing Temperature (c)": phase_metrics.get("Testing", {}).get("temp", 0),
        "Testing Battery (%)": phase_metrics.get("Testing", {}).get("battery", 0),
        "Testing Energy (j)": phase_metrics.get("Testing", {}).get("energy", 0),
        "Testing Disk Usage (MB)": phase_metrics.get("Testing", {}).get("disk", 0)
    }

    csv_path = CONSTANTS['RESULTS_CSV']
    file_exists = os.path.isfile(csv_path)

    try:
        rows = []
        updated = False

        # If file exists, load it and check for an existing entry
        if file_exists:
            with open(csv_path, "r", newline="") as csvfile:
                reader = csv.DictReader(csvfile)
                for existing_row in reader:
                    if (  existing_row["APK Name"] == apk_name  and int(existing_row["run_number"]) == int(run_number)):
                        # ✅ Update existing row
                        existing_row.update(row)
                        updated = True
                    rows.append(existing_row)

        # If no update happened, append new row
        if not updated:
            rows.append(row)

        # Write all rows back
        with open(csv_path, "w", newline="") as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=row.keys())
            writer.writeheader()
            writer.writerows(rows)

        print(f"[✓] Results updated for {apk_name} (Run {run_number})")

    except Exception as e:
        logging.error(f"Failed to write/update results: {str(e)}")


def run_phase(apk_name, disk_path, phase_name, command):
    """Run a single phase with monitoring (with timeout)."""
    log_phase(apk_name, f"{phase_name} started")
    temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples = start_metric(apk_name, disk_path)

    start_time = time.perf_counter()
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True
    )

    try:
        stdout, stderr = process.communicate(timeout=PHASE_TIMEOUT)

    except subprocess.TimeoutExpired:
        # TIMEOUT handling
        process.kill()
        process.communicate()  # flush buffers

        log_phase(apk_name, f"{phase_name} TIMEOUT after {PHASE_TIMEOUT} sec")

        metrics = stop_metric(
            phase_name.lower().replace(" ", "_"),
            temp_initial, memory_initial, disk_initial,
            PHASE_TIMEOUT, stop_event, sampler_thread, samples,
            apk_name, disk_path
        )

        return {"time": 0, "memory": 0, "temp": 0, "battery": 0, "energy": 0, "disk": 0}

    end_time = time.perf_counter()

    if stdout:
        logging.info(f"{phase_name} stdout: {stdout}")
    if stderr:
        logging.error(f"{phase_name} stderr: {stderr}")

    log_phase(apk_name, f"{phase_name} ended, duration: {end_time - start_time:.2f} seconds")

    metrics = stop_metric(
        phase_name.lower().replace(" ", "_"),
        temp_initial, memory_initial, disk_initial,
        end_time - start_time, stop_event, sampler_thread, samples,
        apk_name, disk_path
    )

    return metrics

import importlib.util
import os

# def custom_run_phase(apk_name, disk_path, phase_name, action, *args, **kwargs):
#     """
#     action can be:
#     1) A script path: "/path/to/feature_extraction.py"
#        → It will import the script and call a function with the same name.

#     2) A callable: torch.save, my_func, etc.
#        → It will execute the function using *args and **kwargs.
#     """

#     log_phase(apk_name, f"{phase_name} started")
#     temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples = start_metric(apk_name, disk_path)
#     start_time = time.perf_counter()

#     try:

#         # ===========================
#         # CASE 1 → Script path
#         # ===========================
#         if isinstance(action,( str,Path)) and str(action).endswith(".py"):

#             script_path = str(action)
#             script_name = os.path.splitext(os.path.basename(script_path))[0]

#             spec = importlib.util.spec_from_file_location(script_name, script_path)
#             module = importlib.util.module_from_spec(spec)
#             spec.loader.exec_module(module)

#             # Function inside script has SAME name as script
#             func = getattr(module, script_name)

#             # Call with args + kwargs
#             phase_result = func(*args, **kwargs)

#         # ===========================
#         # CASE 2 → Callable function
#         # ===========================
#         elif callable(action):
#             phase_result = action(*args, **kwargs)

#         else:
#             raise ValueError("Invalid action for run_phase()")

#     except Exception as e:
#         logging.error(f"{phase_name} failed: {str(e)}")
#         phase_result = None

#     end_time = time.perf_counter()
#     log_phase(apk_name, f"{phase_name} ended Duration={end_time - start_time:.3f}s")

#     # Compute metrics
#     metrics = stop_metric(
#         phase_name.lower().replace(" ", "_"),
#         temp_initial, memory_initial, disk_initial,
#         end_time - start_time, stop_event, sampler_thread, samples,
#         apk_name, disk_path
#     )

#     return metrics, phase_result
def custom_run_phase(apk_name, disk_path, phase_name, action, *args, **kwargs):
    """Run python-callable or script with timeout support."""

    log_phase(apk_name, f"{phase_name} started")
    temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples = start_metric(apk_name, disk_path)
    start_time = time.perf_counter()

    result_container = {"value": None}
    exception_holder = {"exc": None}

    def target_wrapper():
        try:
            if isinstance(action, (str, Path)) and str(action).endswith(".py"):
                # Load script as module
                script_path = str(action)
                module_name = os.path.splitext(os.path.basename(script_path))[0]
                spec = importlib.util.spec_from_file_location(module_name, script_path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)

                func = getattr(module, module_name)
                result_container["value"] = func(*args, **kwargs)

            elif callable(action):
                result_container["value"] = action(*args, **kwargs)

            else:
                raise ValueError("Invalid action type")

        except Exception as e:
            exception_holder["exc"] = e

    # Run python work inside a time-limited thread
    t = threading.Thread(target=target_wrapper)
    t.start()
    t.join(PHASE_TIMEOUT)

    if t.is_alive():
        # TIMEOUT handling
        log_phase(apk_name, f"{phase_name} TIMEOUT after {PHASE_TIMEOUT} sec")

        # Stop monitoring
        stop_event.set()
        t.join(0.5)

        metrics = stop_metric(
            phase_name.lower().replace(" ", "_"),
            temp_initial, memory_initial, disk_initial,
            PHASE_TIMEOUT, stop_event, sampler_thread, samples,
            apk_name, disk_path
        )

        return {"time": 0, "memory": 0, "temp": 0, "battery": 0, "energy": 0, "disk": 0}, None

    end_time = time.perf_counter()

    if exception_holder["exc"]:
        logging.error(f"{phase_name} failed: {exception_holder['exc']}")
        phase_result = None
    else:
        phase_result = result_container["value"]

    log_phase(apk_name, f"{phase_name} ended Duration={end_time - start_time:.3f}s")

    # Normal metric stop
    metrics = stop_metric(
        phase_name.lower().replace(" ", "_"),
        temp_initial, memory_initial, disk_initial,
        end_time - start_time, stop_event, sampler_thread, samples,
        apk_name, disk_path
    )

    return metrics, phase_result


def ensure_log_header(apk_name: str):
    """Ensure the log file for this APK exists and has the header line."""
    try:
        os.makedirs(CONSTANTS['LOG_DIR'], exist_ok=True)
        log_file = os.path.join(CONSTANTS['LOG_DIR'], f"{apk_name}.log")

        # If file doesn’t exist or empty, create header
        if not os.path.exists(log_file) or os.path.getsize(log_file) == 0:
            with open(log_file, 'w') as f:
                f.write("Timestamp    PID   USER      PR  NI    VIRT    RES    SHR S  %CPU %MEM     TIME+ COMMAND\n")
        return log_file
    except Exception as e:
        logging.error(f"Failed to ensure log header for {apk_name}: {str(e)}")
        return None

def process_single_apk(apk_name:str,apk_path: str, orig_class: str, run_number: int):
    try:
        # apk_name = os.path.splitext(os.path.basename(apk_path))[0]
       # log_apk(apk_name)
        ensure_log_header(apk_name)

        # log_phase(apk_name,"yyes")

        phase_metrics = {}

        # --- Phase 1: Decompilation ---
        print("==== Decompilation ====")
        command_graph = [
        "/usr/bin/java",
        "-Dfile.encoding=UTF-8",
        "-classpath",
        "/usr/lib/jvm/java-11-openjdk-arm64/jre/lib/rt.jar:"
        f"{DECOMP_TOOL_ROOT}/target/classes:"
        f"{DECOMP_TOOL_ROOT}/lib/sootclasses-trunk-jar-with-dependencies.jar",
        "createCG",
        "-p",
        "cg",
        "all-reachable:true",
        "-no-bodies-for-excluded",
        "-full-resolver",
        "-w",
        "-cp",
        ".:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-16/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-15/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-14/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-13/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-12/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-11/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-10/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-9/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-8/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-7/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-6/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-5/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-4/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-3/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-17/android.jar:"
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms/android-17/android-17-api.jar",
        "-android-jars",
        f"{DECOMP_TOOL_ROOT}/src/main/resources/android-platforms",
        "-projectPath",
        DECOMP_TOOL_ROOT,
        "-process-dir",
        apk_path,
        "-SDGFileName",
        apk_name
        ]


       # try:
        #    phase_metrics["Decompilation"] = run_phase(
         #       apk_name, CONSTANTS['DECOMPILATION_DISK_PATH'], "Decompilation", command_graph
         #)
        #except Exception as e:
         #   logging.error(f"Decompilation failed: {str(e)}")
          #  phase_metrics["Decompilation"] = {"time": 0, "memory": 0, "temp": 0, "battery": 0, "energy": 0, "disk": 0}
        # ✅ Write after phase 1
       # write_results(apk_name, run_number, phase_metrics)



        # --- Phase 2: Feature Extraction 1 ---
        print("==== Feature Extraction 1 ====")
        feature_ext_result = None
        try:
            res,feature_ext_result = custom_run_phase(
                apk_name,
                CONSTANTS['FEATURE_EXTRACTION_DISK_PATH'],
                "Feature Extraction 1",
                CONSTANTS['FEATURE_EXTRACTION_SCRIPT'],
                apk_name
            )

            # ✅ Ensure output is a PyTorch tensor or expected embedding structure
            if feature_ext_result is None:
                   raise ValueError("Feature Extraction 1 returned None! Expected a feature tensor.")

            phase_metrics["Feature Extraction 1"] = res

        except Exception as e:
            logging.error(f"Feature Extraction 1 failed: {str(e)}")
            phase_metrics["Feature Extraction 1"] = {
                "time": 0, "memory": 0, "temp": 0, "battery": 0, "energy": 0, "disk": 0
            }

        write_results(apk_name, run_number, phase_metrics)

        # --- Phase 3 : Feature Saving ---
        print("==== Feature Saving ====")
        
        try:
            # Ensure previous output is valid before saving
            if feature_ext_result is None:
                raise TypeError("Cannot save feature: previous step did not generate a torch embedding!")

            feature_save_path = os.path.join(
                FEATURE_SAVING_RESULT_EMBEDDINGS_ROOT,
                apk_name , "embedding.pt"
            )
        
            feature_saving_result ,_= custom_run_phase(
                apk_name,
                CONSTANTS['FEATURE_SAVING_DISK_PATH'],
                "Feature Saving",
                torch.save,
                feature_ext_result,
                feature_save_path
            )
        
            phase_metrics["Feature Saving"] = feature_saving_result
        
        except Exception as e:
            logging.error(f"Feature Saving failed: {str(e)}")
            phase_metrics["Feature Saving"] = {
                "time": 0, "memory": 0, "temp": 0, "battery": 0, "energy": 0, "disk": 0
            }
        
        write_results(apk_name, run_number, phase_metrics)





        # --- Phase 4: Testing ---
        print("==== Testing ====")
        command_classify = ["python", CONSTANTS['TESTING_SCRIPT'] , apk_name, orig_class]
        try:
            phase_metrics["Testing"] = run_phase(
                apk_name, CONSTANTS['TESTING_DISK_PATH'], "Testing", command_classify
            )
        except Exception as e:
            logging.error(f"Testing failed: {str(e)}")
            phase_metrics["Testing"] = {"time": 0, "memory": 0, "temp": 0, "battery": 0, "energy": 0, "disk": 0}
        # ✅ Write after phase 3
        write_results(apk_name, run_number, phase_metrics)

        return True

    except Exception as e:
        logging.error(f"Failed to process APK: {str(e)}")
        return False


if __name__ == "__main__":
    if len(sys.argv) != 5:
        print("Usage: python runwrap2.py <apk_name> <apk_path> <orig_class> <run_number>")
        sys.exit(1)

    try:
        apk_name = sys.argv[1]
        apk_path = sys.argv[2]
        run_number = int(sys.argv[4])
        orig_class= sys.argv[3]
        apk_path = os.path.join(APK_PATH_ROOT, apk_name + ".apk")
        if not os.path.exists(apk_path):
            print(f"Error: File not found - {apk_path}")
            sys.exit(1)

        success = process_single_apk(apk_name,apk_path,orig_class, run_number)
        sys.exit(0 if success else 1)
    except Exception as e:
        logging.error(f"Fatal error in main: {str(e)}")
        print(f"Fatal error: {str(e)}")
        sys.exit(1)
