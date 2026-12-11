import joblib
import time
import os
import argparse
import psutil
import csv
import shutil
import threading
import logging

# --------------------------------------- # 

cur_type = "class"

output_csv_file = f"apk_{cur_type.upper()}_TESTING_metrics.csv"

monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature=0
sampling_interval = 0.1
measure_duration = 10
baseline_time, baseline_energy_avg, baseline_energy_trap=0,0,0
feature_path=f"./cg{cur_type}/benign"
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

# --------------------------------------- # 
# to change
def log_phase(apk_name: str, message: str):
    """Log phase markers to the APK-specific log file."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    logfile = f"apk_logs/{apk_name}.log"
    with open(logfile, "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")
        
        
def write_csv_row(apk_name):
    row = [
        apk_name,
        timmings.get("Testing", 0),
        timmings.get("total", 0),
        memory_usages.get("Testing", 0),
        temperatures.get("Testing", 0),
        battery_drain.get("Testing", 0),
        energy_usages.get("Testing", 0),
        disk_usages.get("Testing", 0),
    ]
    with open(output_csv_file, "a", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(row)
        
def initialize_csv():
    if not os.path.exists(output_csv_file):
        header = [
            "APK Name", "Testing Extraction Time", "Total Time",
            "Testing Memory",
            "Testing Memory %",
            "Testing RAM %",
            "Testing Temperature",
            "Testing Battery",
            "Testing CPU",
            "Testing Energy",
            "Testing Total Energy",
            "Testing Net Energy"
        ]
        with open(output_csv_file, "w", newline="") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(header)
        
# --------------------------------------- # 
logging.basicConfig(filename="energy_log.txt", level=logging.INFO, format="%(asctime)s - %(message)s")

# Battery measurement functions
voltage_path = "/sys/class/power_supply/battery/voltage_now"
current_path = "/sys/class/power_supply/battery/current_now"
temperature_path = "/sys/class/power_supply/battery/temp"

# --------------------------------------- # 

def read_value(path):
    with open(path, "r") as f:
        return int(f.read().strip())

def get_disk_space():
    """Returns used and free space in bytes for the given path (default: root)"""
    total, used, free = shutil.disk_usage(feature_path)
    return used/1000000
    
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

    # net_energy_avg = energy_consumed_avg - (time_elapsed * baseline_energy_avg / baseline_time)
    net_energy_trap = energy_consumed_trap - (time_elapsed * baseline_energy_trap / max(baseline_time, 1e-6))
    # temp_final = get_temperature()
    # temp_change=temp_final-temp_initial
    # memory_change=memory_final-memory_initial
    disk_usages[step]=get_disk_space()-disk_initial
    temperatures[step]=max(peak_temperature-temp_initial,0)
    memory_usages[step]=max((peak_memory_usage-memory_initial)/1024*1024,0)
    battery_drainage=battery_drain_percentage(net_energy_trap)
    battery_drain[step]=max(battery_drainage,0)
    # cpu_changes[step]=max(round(final_cpu , 5)-initial_cpu,0)
    energy_usages[step]= max(energy_consumed_avg,0)

TRUTH_CSV_PATH = f"../final_150/{cur_type}_based_sorted_with_malware.csv"

def load_ground_truth_labels(truth_csv_path):
    label_map = {}
    try:
        with open(truth_csv_path, 'r') as truth_file:
            reader = csv.DictReader(truth_file)
            for row in reader:
                apk_hash = row["md5_hash"].lower()
                label = int(row["malware"])
                label_map[apk_hash] = label
        print(f"[DEBUG] Loaded {len(label_map)} ground truth labels")
    except Exception as e:
        print(f"[ERROR] Could not load ground truth labels: {e}")
    return label_map

def classify_one_apk_with_accuracy(apk_name, feature_vector_csv, model_path):
    print(f"[DEBUG] Loading feature vectors from: {feature_vector_csv}")
    if not os.path.exists(feature_vector_csv):
        print("[ERROR] Feature vector file not found.")
        return
    
    row = None

    try:
        with open(feature_vector_csv, 'r') as f:
            reader = csv.reader(f)
            header = next(reader)
            # data = list(reader)
            for line in reader:
                if line[0] == apk_name:
                    row = line
                    break
    except Exception as e:
        print(f"[ERROR] Failed to read or parse feature vector CSV: {e}")
        return
    
    if row is None:
        print(f"[ERROR] No feature vector found for {apk_name}")
        return

    # print(f"[DEBUG] Loaded {len(data)} APK feature vectors")

    print(f"[DEBUG] Loading model from: {model_path}")
    if not os.path.exists(model_path):
        print("[ERROR] Model file not found.")
        return

    try:
        clf = joblib.load(model_path)
    except Exception as e:
        print(f"[ERROR] Failed to load model: {e}")
        return

    model_feature_count = clf.n_features_in_
    print(f"[DEBUG] Model expects {model_feature_count} features\n")

    label_map = load_ground_truth_labels(TRUTH_CSV_PATH)
    label_map = {k.lower(): v for k, v in label_map.items()}  # Normalize keys

    results = []
    correct_predictions = 0
    skipped = 0
    
    apk_hash = row[0].lower()
    if apk_hash not in label_map:
        print(f"[WARNING] No ground truth label for {apk_hash}, skipping.")
        skipped += 1
        return

    try:
        vector = [float(i) for i in row[1:-1]]  # Exclude hash and label from features
    except ValueError as e:
        print(f"[ERROR] Could not parse feature vector for {apk_hash}: {e}")
        skipped += 1
        return

    true_label = label_map[apk_hash]

    if len(vector) < model_feature_count:
        missing = model_feature_count - len(vector)
        print(f"[WARNING] {apk_hash}: Padding {missing} missing features with 0.")
        vector += [0.0] * missing
    elif len(vector) > model_feature_count:
        extra = len(vector) - model_feature_count
        print(f"[WARNING] {apk_hash}: Truncating {extra} extra features.")
        vector = vector[:model_feature_count]

    try:
        sha256 = apk_hash  # Just use the hash directly from the CSV
        temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()

        time.sleep(2)
        start_time = time.perf_counter()
        

        prediction = clf.predict([vector])[0]
        proba = clf.predict_proba([vector])[0]
        label = 'Malware' if prediction == 1 else 'Benign'
        correct = prediction == true_label
        if correct:
            correct_predictions += 1
        results.append((apk_hash, label, proba[0], proba[1], true_label, prediction))
        
        
        end_time = time.perf_counter()
        
        stop_metric("Testing",temp_initial,memory_initial,disk_initial,end_time-start_time,stop_event,sampler_thread,samples)
        timmings["Testing"]=end_time-start_time
        
        timmings["total"] = timmings.get("Testing", 0)
        
        write_csv_row(sha256)  # Log metrics
    except Exception as e:
        print(f"[ERROR] Failed prediction for {apk_hash}: {e}")
        skipped += 1
        return
        
    if not os.path.exists(f"apk_{cur_type.upper()}_TESTING_outputs.csv"):
        with open(f"apk_{cur_type.upper()}_TESTING_outputs.csv", "w") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(["APK Hash", "Label", "Benign Confidence", "Malware Confidence", "True Label", "Predicted Label"])
            
    with open(f"apk_{cur_type.upper()}_TESTING_outputs.csv", "a") as csvfile:
        writer = csv.writer(csvfile)
        for apk_hash, label, benign_conf, malware_conf, true_label, pred_label in results:
            writer.writerow([apk_hash, label, benign_conf, malware_conf, true_label, pred_label])

def classify_multiple_apks_with_accuracy(feature_vector_csv, model_path):
    print(f"[DEBUG] Loading feature vectors from: {feature_vector_csv}")
    if not os.path.exists(feature_vector_csv):
        print("[ERROR] Feature vector file not found.")
        return

    try:
        with open(feature_vector_csv, 'r') as f:
            reader = csv.reader(f)
            header = next(reader)
            data = list(reader)
    except Exception as e:
        print(f"[ERROR] Failed to read or parse feature vector CSV: {e}")
        return

    print(f"[DEBUG] Loaded {len(data)} APK feature vectors")

    print(f"[DEBUG] Loading model from: {model_path}")
    if not os.path.exists(model_path):
        print("[ERROR] Model file not found.")
        return

    try:
        clf = joblib.load(model_path)
    except Exception as e:
        print(f"[ERROR] Failed to load model: {e}")
        return

    model_feature_count = clf.n_features_in_
    print(f"[DEBUG] Model expects {model_feature_count} features\n")

    label_map = load_ground_truth_labels(TRUTH_CSV_PATH)
    label_map = {k.lower(): v for k, v in label_map.items()}  # Normalize keys

    results = []
    correct_predictions = 0
    skipped = 0

    for row in data:
        apk_hash = row[0].lower()
        if apk_hash not in label_map:
            print(f"[WARNING] No ground truth label for {apk_hash}, skipping.")
            skipped += 1
            continue

        try:
            vector = [float(i) for i in row[1:-1]]  # Exclude hash and label from features
        except ValueError as e:
            print(f"[ERROR] Could not parse feature vector for {apk_hash}: {e}")
            skipped += 1
            continue

        true_label = label_map[apk_hash]

        if len(vector) < model_feature_count:
            missing = model_feature_count - len(vector)
            print(f"[WARNING] {apk_hash}: Padding {missing} missing features with 0.")
            vector += [0.0] * missing
        elif len(vector) > model_feature_count:
            extra = len(vector) - model_feature_count
            print(f"[WARNING] {apk_hash}: Truncating {extra} extra features.")
            vector = vector[:model_feature_count]

        try:
            sha256 = apk_hash  # Just use the hash directly from the CSV
            temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()

            time.sleep(2)
            start_time = time.perf_counter()
            
    
            prediction = clf.predict([vector])[0]
            proba = clf.predict_proba([vector])[0]
            label = 'Malware' if prediction == 1 else 'Benign'
            correct = prediction == true_label
            if correct:
                correct_predictions += 1
            results.append((apk_hash, label, proba[0], proba[1], true_label, prediction))
            
            
            end_time = time.perf_counter()
            
            stop_metric("Testing",temp_initial,memory_initial,disk_initial,end_time-start_time,stop_event,sampler_thread,samples)
            timmings["Testing"]=end_time-start_time
            
            timmings["total"] = timmings.get("Testing", 0)
            
            write_csv_row(sha256)  # Log metrics
        except Exception as e:
            print(f"[ERROR] Failed prediction for {apk_hash}: {e}")
            skipped += 1
            continue
        
    with open(f"apk_{cur_type.upper()}_TESTING_outputs.csv", "w") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["APK Hash", "Label", "Benign Confidence", "Malware Confidence", "True Label", "Predicted Label"])
        for apk_hash, label, benign_conf, malware_conf, true_label, pred_label in results:
            writer.writerow([apk_hash, label, benign_conf, malware_conf, true_label, pred_label])

    total = len(results)
    accuracy = correct_predictions / total if total > 0 else 0

    print("\n=== Classification Results ===")
    for apk_hash, label, benign_conf, malware_conf, true_label, pred_label in results:
        print(f"{apk_hash}: Predicted={label} (Benign {benign_conf:.2f}, Malware {malware_conf:.2f}) | True Label={'Malware' if true_label == 1 else 'Benign'}")

    print(f"\n=== Accuracy Summary ===")
    print(f"Correct Predictions: {correct_predictions}/{total}")
    print(f"Accuracy: {accuracy * 100:.2f}%")
    print(f"Skipped (no label or error): {skipped}")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('-a', '--apk_name', required=False, help='APK name to classify')
    parser.add_argument('-f', '--feature_csv', required=True, help='Path to multiple APK feature vector CSV')
    parser.add_argument('-m', '--model', required=True, help='Path to trained model file')
    args = parser.parse_args()
    
    initialize_csv()

    if not args.apk_name:
        classify_multiple_apks_with_accuracy(args.feature_csv, args.model)
    else:
        classify_one_apk_with_accuracy(args.apk_name, args.feature_csv, args.model)

if __name__ == '__main__':
    main()
