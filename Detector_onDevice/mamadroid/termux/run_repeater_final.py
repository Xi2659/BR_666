import logging
import os
import subprocess
import sys
import time
import shutil
import threading
import psutil
import csv
from datetime import datetime

# Constants and configurations
output_csv_file = "mamastat_apk_results.csv"
sampling_interval = 0.1
measure_duration = 10  
feature_path = "./Features"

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
# cpu_changes = {}
disk_usages = {}
energy_usages = {}
processes = {}
ram_usages = {}

# Configure logging
logging.basicConfig(filename="energy_log.txt", level=logging.INFO, 
                   format="%(asctime)s - %(levelname)s - %(message)s")

# Battery measurement paths (Android-specific)
voltage_path = "/sys/class/power_supply/battery/voltage_now"
current_path = "/sys/class/power_supply/battery/current_now"
temperature_path = "/sys/class/power_supply/battery/temp"

def read_value(path):
    """Read a value from a sysfs file."""
    try:
        with open(path, "r") as f:
            return int(f.read().strip())
    except (FileNotFoundError, PermissionError, ValueError) as e:
        logging.error(f"Failed to read {path}: {str(e)}")
        return 0  # Return default value if measurement fails

def get_disk_space():
    """Returns used disk space in bytes for the feature path."""
    try:
        total, used, free = shutil.disk_usage(feature_path)
        return used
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
        return (energy_consumed_joules / full_energy_J) * 100
    except Exception as e:
        logging.error(f"Battery drain calculation failed: {str(e)}")
        return 0

def sample_power(samples, interval, stop_event, start_signal):
    """Wait for a start signal then continuously sample power until stop_event is set."""
    try:
        start_signal.wait()  # synchronize the start time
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

def start_metric():
    """Starts all monitoring threads and returns initial metrics."""
    global monitor_thread, stop_monitoring
    
    try:
        stop_monitoring.clear()
        monitor_thread = threading.Thread(target=memory_monitor, daemon=True)
        monitor_thread.start()
        
        temp_initial = get_temperature()
        memory_initial = measure_memory()
        disk_initial = get_disk_space()
        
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

def stop_metric(step, temp_initial, memory_initial, disk_initial, time_elapsed, stop_event, sampler_thread, samples):
    """Stops monitoring and calculates final metrics."""
    global monitor_thread, peak_memory_usage, stop_monitoring
    
    try:
        stop_monitoring.set()
        if monitor_thread is not None:
            monitor_thread.join(timeout=1.0)
            
        stop_event.set()
        sampler_thread.join(timeout=1.0)

        # Calculate energy consumption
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

        # Calculate net energy
        if baseline_time != 0:
            net_energy_trap = energy_consumed_trap - (time_elapsed * baseline_energy_trap / baseline_time)
        else:
            net_energy_trap = energy_consumed_trap

        # Store metrics
        disk_usages[step] = max(get_disk_space() - disk_initial, 0)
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
        os.makedirs("apk_logs", exist_ok=True)
        logfile = f"apk_logs/{apk_name}.log"
        with open(logfile, "w") as f:
            f.write(f"{apk_name} [START] {datetime.now()}\n")
    except Exception as e:
        logging.error(f"Failed to create APK log: {str(e)}")

def log_phase(apk_name: str, message: str):
    """Log phase markers to APK log."""
    try:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        logfile = f"apk_logs/{apk_name}.log"
        with open(logfile, "a") as f:
            f.write(f"{timestamp} [PHASE] {message}\n")
    except Exception as e:
        logging.error(f"Failed to log phase: {str(e)}")

def write_results(apk_name: str, run_number: int, metrics: dict):
    """Write results to CSV."""
    output_csv = "mamastat_apk_results.csv"
    
    row = {
        "APK Name": apk_name,
        "Feature Extraction Time (s)": metrics.get("time", 0),
        "Feature Extraction Memory (MB)": metrics.get("memory", 0),
        "Feature Extraction Temperature (c)": metrics.get("temp", 0),
        "Feature Extraction Battery (%)": metrics.get("battery", 0),
        "Feature Extraction Energy (j)": metrics.get("energy", 0),
        "Feature Extraction Disk Usage (MB)": metrics.get("disk", 0)
    }
    
    try:
        file_exists = os.path.isfile(output_csv)
        
        with open(output_csv, "a", newline="") as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=row.keys())
            if not file_exists:
                writer.writeheader()
            writer.writerow(row)
    except Exception as e:
        logging.error(f"Failed to write results: {str(e)}")

import os
import shutil
import logging

def prepare_apk_environment(apk_txt_path: str) -> str:
    """
    Prepares the environment for MaMaStat processing:
    1. Creates graphs/<apk_name>/ directory.
    2. Copies the input .txt file to graphs/<apk_name>/final.txt.
    3. Returns apk_name to be used with MaMaStat.
    """
    try:
        # Extract APK name
        apk_name = os.path.splitext(os.path.basename(apk_txt_path))[0]

        # Define destination folder and file path
        apk_folder = os.path.join("graphs", apk_name)
        os.makedirs(apk_folder, exist_ok=True)

        dest_path = os.path.join(apk_folder, "{apk_name}.txt")

        # Only copy if final.txt doesn't already exist
        if not os.path.exists(dest_path):
            shutil.copy2(apk_txt_path, dest_path)
            logging.info(f"Copied {apk_txt_path} to {dest_path}")
        else:
            logging.info(f"{dest_path} already exists. Skipping copy.")

        return apk_name

    except Exception as e:
        logging.error(f"Failed to prepare APK environment: {str(e)}")
        raise

def process_single_apk(apk_txt_path: str, run_number: int):
    """Process a single APK text file with MaMaStat."""
    try:
        apk_name = prepare_apk_environment(apk_txt_path)
        log_apk(apk_name)
        # Prepare MaMaStat command with proper database format
        command = f"python3 MaMaStat.py -d {apk_name} -wf N"
        
        # Start monitoring
        log_phase(apk_name, "Feature extraction started")
        temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples = start_metric()
        
        # Execute command
        start_time = time.perf_counter()
        process = subprocess.Popen(
            command, 
            shell=True, 
            stdout=subprocess.PIPE, 
            stderr=subprocess.PIPE,
            universal_newlines=True
        )
        stdout, stderr = process.communicate()
        end_time = time.perf_counter()
        
        # Log command output
        if stdout:
            logging.info(f"MaMaStat stdout: {stdout}")
        if stderr:
            logging.error(f"MaMaStat stderr: {stderr}")
        
        # Stop monitoring and collect results
        log_phase(apk_name, "Feature extraction ended")
        metrics = stop_metric(
            "fe", temp_initial, memory_initial, disk_initial,
            end_time - start_time, stop_event, sampler_thread, samples
        )
        
        # Write results
        write_results(apk_name, run_number, {
            "time": end_time - start_time,
            "memory": metrics["memory"],
            "temp": metrics["temp"],
            "battery": metrics["battery"],
            "energy": metrics["energy"],
            "disk": metrics["disk"]
        })
        
        # Clean up (optional - comment out if you want to keep files)
        try:
            shutil.rmtree(os.path.join("graphs", "db", apk_name))
            for folder in ["Calls", "Families", "Packages"]:
                shutil.rmtree(os.path.join(folder, apk_name), ignore_errors=True)
        except Exception as e:
            logging.warning(f"Cleanup warning: {str(e)}")
        
        if process.returncode != 0:
            raise subprocess.CalledProcessError(
                process.returncode, 
                command, 
                stdout, 
                stderr
            )
            
        return True
        
    except subprocess.CalledProcessError as e:
        print(f"MaMaStat failed with return code {e.returncode}")
        print(f"Command: {e.cmd}")
        logging.error(f"Error output: {e.stderr}")
        return False
    except Exception as e:
        logging.error(f"Failed to process APK: {str(e)}")
        return False

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python run_repeater_final.py <apk_txt_path> <run_number>")
        sys.exit(1)
        
    try:
        apk_txt_path = sys.argv[1]
        run_number = int(sys.argv[2])
        
        if not os.path.exists(apk_txt_path):
            print(f"Error: File not found - {apk_txt_path}")
            sys.exit(1)
            
        success = process_single_apk(apk_txt_path, run_number)
        sys.exit(0 if success else 1)
    except Exception as e:
        logging.error(f"Fatal error in main: {str(e)}")
        print(f"Fatal error: {str(e)}")
        sys.exit(1)
