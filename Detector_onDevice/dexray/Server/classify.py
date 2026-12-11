import os
import argparse
import numpy as np
import tensorflow as tf
from PIL import Image
import time
import csv
import sys
import math
import time 
from androguard.core.apk import APK
from PIL import Image


import pybamm       
import csv
import threading
import psutil
import os
import shutil
peak_memory_usage = 0


monitor_thread = None
stop_monitoring = threading.Event()

output_csv_file = "final_image_test_results.csv"
capacity_mAh =5.0
TDP = 290
base_idle_power = 87
voltage=0.9

timmings = {}
memory_usages = {}
temperatures={}
battery_drain={}
disk_usages={}
# disk_usages={}
energy_usages={}
processes={}

ram_usages={}

def log_phase(apk_name: str, message: str):
    """Log phase markers to the APK-specific log file."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    logfile = f"apk_logs/{apk_name}.log"
    with open(logfile, "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")

        
def get_cpu_temperature():
    """Returns CPU temperature, including macOS alternative using iStats."""
    
    """Returns CPU temperature, including macOS alternative using iStats."""
    try:
        temps = psutil.sensors_temperatures()
        return temps["coretemp"][0].current if "coretemp" in temps else "N/A"
    except AttributeError:
        return "N/A"



def get_energy_consumption_mAh(time_elapsed_sec, power_watts):
    """Estimates energy consumption in mAh using PyBaMM."""
    model = pybamm.lithium_ion.DFN()
    sim = pybamm.Simulation(model)
    sim.solve([0, time_elapsed_sec])
    energy_consumed_mAh = (power_watts * time_elapsed_sec * 1000) / (voltage * 3600)
    return round(energy_consumed_mAh, 8)  

def get_battery_drain_percentage(time_elapsed_sec, power_watts):
    """Estimates battery drain percentage using PyBaMM."""
    energy_mAh = get_energy_consumption_mAh(time_elapsed_sec, power_watts)
    battery_drain = (energy_mAh / capacity_mAh) * 100
    return round(battery_drain, 8)

def measure_memory():
    return psutil.Process(os.getpid()).memory_info().rss / float(1024 * 1024) 

def memory_monitor(interval=0.1):
    """Thread function that continuously monitors and records peak memory usage."""
    global peak_memory_usage
    while not stop_monitoring.is_set():
        current_mem = measure_memory()
        if current_mem > peak_memory_usage:
            peak_memory_usage = current_mem
        time.sleep(interval)
        
def get_disk_space():
    """Returns used and free space in bytes for the given path (default: root)"""
    total, used, free = shutil.disk_usage("./results")
    return used

def start_calculating_metrics():
    global monitor_thread, stop_monitoring
    stop_monitoring.clear()
    disk_initial=get_disk_space()
    monitor_thread = threading.Thread(target=memory_monitor, daemon=True)
    monitor_thread.start()
    
    initial_cpu = psutil.cpu_percent(interval=1)
    initial_temp = get_cpu_temperature()  
    return initial_cpu, initial_temp, disk_initial

def stop_calculating_metrics(count, step, initial_cpu, initial_temp, time_elapsed,disk_initial):
    global monitor_thread, peak_memory_usage, stop_monitoring
    
    stop_monitoring.set()
    if monitor_thread is not None:
        monitor_thread.join()
    
    final_cpu = psutil.cpu_percent(interval=1)
    final_temp = get_cpu_temperature()  

    cpu_usage = psutil.cpu_percent(interval=1)
    power_watts = ((cpu_usage / 100) * TDP) + base_idle_power  
    battery_drainage = get_battery_drain_percentage(time_elapsed, power_watts)  
    
    # step_peak_memory = peak_memory_usage

    # peak_memory_usage = 0

    if count == 1:
        memory_usages[step] = peak_memory_usage
        temperatures[step] = max(final_temp - initial_temp, 0)
        # battery_drain[step] = max(battery_drainage, 0)
        disk_usages[step]=max(get_disk_space()-disk_initial,0)
        energy_usages[step] = max(get_energy_consumption_mAh(time_elapsed, power_watts), 0)
    else:
        memory_usages[step] = max(peak_memory_usage, measure_memory[step])
        temperatures[step] = max(final_temp - initial_temp, 0)
        # battery_drain[step] = max(battery_drainage, 0)
        disk_usages[step]=max(get_disk_space()-disk_initial,0)
        energy_usages[step] = max(max(get_energy_consumption_mAh(time_elapsed, power_watts), energy_usages[step]), 0)


#================================================================================================================================================



def write_csv_row(apk_name):
    row = [
        apk_name,
        timmings.get("testing", 0),
        memory_usages.get("testing", 0),
        temperatures.get("testing", 0),
        energy_usages.get("testing", 0),
        disk_usages.get("testing", 0),
    ]
    with open(output_csv_file, "a", newline="") as csvfile:  
        writer = csv.writer(csvfile)
        writer.writerow(row)


def reset_metrics():
    """Clears all global dictionaries to reset data for a new APK."""
    timmings.clear()
    memory_usages.clear()
    temperatures.clear()
    battery_drain.clear()
    disk_usages.clear()
    disk_usages.clear()
    energy_usages.clear()
    processes.clear()
    ram_usages.clear()


#================================================================================================================================================



IMG_SIZE = 128
ALLOWED_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.bmp'}

def parseargs():
    parser = argparse.ArgumentParser()
    parser.add_argument("-m", "--model", help="Path to the saved model directory", type=str, required=True)
    parser.add_argument("-i", "--image", help="Path to the image to classify", type=str, required=True)
    parser.add_argument("-o", "--output", help="Path to output results CSV file", type=str, required=True)
    return parser.parse_args()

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

    # check if the given image path exists
    if not os.path.isfile(args.image):
        print(f"Error: File {args.image} does not exist.")
        return

    model = tf.keras.models.load_model(args.model, compile=False)

    with open(args.output, 'w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["filename", "prediction", "confidence", "time_seconds"])

        file_path = args.image
        ext = os.path.splitext(file_path)[1].lower()
        #===============================================================#
        filename = os.path.basename(file_path)
        apk_name = filename.split("/")[-1].replace(".apk.png", "")
        initial_cpu,initial_temp,disk_initial=start_calculating_metrics()
        time.sleep(2)
        start_time = time.time()
        log_phase(apk_name, "Testing started")

        if ext in ALLOWED_EXTENSIONS:
            try:
                start = time.perf_counter()
                processed_img = preprocess_image(file_path)
                prediction = model.predict(processed_img)
                probability = float(prediction[0][0])
                class_label = 'malware' if probability >= 0.5 else 'goodware'
                elapsed = time.perf_counter() - start
                writer.writerow([filename, class_label, f"{probability:.4f}", f"{elapsed:.4f}"])
                print(f"{filename}: {class_label} ({probability:.4f}) in {elapsed:.2f}s")
            except Exception as e:
                filename = os.path.basename(file_path)
                print(f"Error processing {filename}: {str(e)}")
                writer.writerow([filename, "ERROR", "-", "-"])
        else:
            print(f"Error: Unsupported file type {ext}")
        
        time_elapsed=time.time() - start_time
        timmings["testing"] = time_elapsed
        log_phase(apk_name, "Testing ended")
        stop_calculating_metrics(1,"testing",initial_cpu,initial_temp,time_elapsed,disk_initial)
        write_csv_row(os.path.basename(filename))
    


if __name__ == "__main__":
    main()
