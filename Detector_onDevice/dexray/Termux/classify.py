import sys
import math
import psutil
import csv
import shutil
import threading
import logging 
import numpy as np
import tensorflow as tf
from PIL import Image
import argparse
import os
import time

#================================================#

import threading
output_csv_file = "final55_apk_testing.csv"

monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature=0
sampling_interval = 0.1
measure_duration = 10  
baseline_time, baseline_energy_avg, baseline_energy_trap=0,0,0
feature_path="./results/reserve/"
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
        timmings.get("testing", 0),
        memory_usages.get("testing", 0),
        temperatures.get("testing", 0),
        battery_drain.get("testing", 0),
        energy_usages.get("testing", 0),
        disk_usages.get("testing", 0),
    ]
    with open(output_csv_file, "a", newline="") as csvfile:  
        writer = csv.writer(csvfile)
        writer.writerow(row)

def initialize_csv():
    if not os.path.exists(output_csv_file):
        header = [
            "APK Name", 
            "Testing Time (s)",
            "Testing Memory (MB)",
            "Testing Temperature (c)",
            "Testing Battery (%)",
            "Testing energy (j)",
            "Testing Disk Usage (MB)"
        ]
        with open(output_csv_file, "w", newline="") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(header)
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

    net_energy_trap = energy_consumed_trap - (time_elapsed * baseline_energy_trap / baseline_time)
    disk_usages[step]=get_disk_space()-disk_initial
    temperatures[step]=max(peak_temperature-temp_initial,0)
    memory_usages[step]=max((peak_memory_usage-memory_initial)/1024*1024,0)
    battery_drainage=battery_drain_percentage(net_energy_trap)
    battery_drain[step]=max(battery_drainage,0)
    energy_usages[step]= max(energy_consumed_avg,0)
    
#--------------------------------------------------------------------------------------------------------#

def parseargs():
    parser = argparse.ArgumentParser()
    parser.add_argument("-m", "--model", help="Path to the saved model directory", type=str, required=True)
    parser.add_argument("-i", "--input", help="Path to the image file to classify", type=str, required=True)
    parser.add_argument("-o", "--output", help="Path to output results file", type=str, required=True)
    args = parser.parse_args()
    return args

IMG_SIZE = 128
ALLOWED_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.bmp'}

def preprocess_image(image_path):
    img = Image.open(image_path).convert('L')
    img_array = np.array(img)
    img_tensor = tf.convert_to_tensor(img_array, dtype=tf.uint8)
    original_height = img_array.shape[0]
    img_reshaped = tf.reshape(img_tensor, [original_height, 1, 1])
    img_float = tf.image.convert_image_dtype(img_reshaped, tf.float32)
    img_resized = tf.image.resize(img_float, [IMG_SIZE*IMG_SIZE, 1])
    img_final = tf.reshape(img_resized, [IMG_SIZE*IMG_SIZE, 1])
    return tf.expand_dims(img_final, axis=0)

def main():
    args = parseargs()
    initialize_csv()
    # Verify input file exists and has valid extension
    if not os.path.isfile(args.input):
        print(f"Error: Input file {args.input} does not exist")
        return
    if os.path.splitext(args.input)[1].lower() not in ALLOWED_EXTENSIONS:
        print(f"Error: Input file must be one of {ALLOWED_EXTENSIONS}")
        return

    # Load model without custom objects (for prediction only)
    model = tf.keras.models.load_model(args.model, compile=False)

    #------------------------------------------------------------------------------------------#
    print("Measuring baseline consumption (no extra workload)...")
    global baseline_time, baseline_energy_avg, baseline_energy_trap
    baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
    print("Baseline Energy (Average method, J):", round(baseline_energy_avg, 2))
    print("Baseline Energy (Trapezoidal method, J):", round(baseline_energy_trap, 2))
    print("Battery drain based on Average method (%):", round(battery_drain_percentage(baseline_energy_avg), 2))
    print("Battery drain based on Trapezoidal integration (%):", round(battery_drain_percentage(baseline_energy_trap), 2))
    print("Baseline Time Elapse (s):", baseline_time)
    print()

    #================================================================================================#
    with open(args.output, 'w') as f:
        f.write("filename\tprediction\tconfidence\ttime(seconds)\n")

        try:
            # Time the prediction
            temp_initial, memory_initial, disk_initial, stop_event, sampler_thread, samples = start_metric()
            apk_name = os.path.splitext(os.path.basename(args.input))[0].replace(".apk", "")
            log_phase(apk_name, "Testing started")
            time.sleep(2)
            start_time = time.perf_counter()

            processed_img = preprocess_image(args.input)
            prediction = model.predict(processed_img)
            probability = float(prediction[0][0])
            class_label = 'malware' if probability >= 0.5 else 'goodware'

            end_time = time.perf_counter()
            log_phase(apk_name, "Testing Ended")
            stop_metric("testing", temp_initial, memory_initial, disk_initial, end_time - start_time, stop_event, sampler_thread, samples)
            timmings['testing'] = end_time - start_time
            elapsed = end_time - start_time

            # Write to output
            write_csv_row(apk_name)
            f.write(f"{os.path.basename(args.input)}\t{class_label}\t{probability:.4f}\t{elapsed:.4f}\n")
            print(f"Processed {os.path.basename(args.input)} in {elapsed:.2f}s - {class_label} ({probability:.4f})")

        except Exception as e:
            print(f"Error processing {os.path.basename(args.input)}: {str(e)}")
            f.write(f"{os.path.basename(args.input)}\tERROR\t-\t-\n")

if __name__ == "__main__":
    main()
