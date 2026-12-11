import os
import dgl
import torch
import csv
import argparse
from core.model import MalwareDetector
import threading

import psutil
import shutil
import time

attributes = {'external', 'entrypoint', 'native', 'public', 'static', 'codesize'}

output_csv_file = f"apk_TESTING_metrics.csv"

monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature=0
sampling_interval = 0.1
measure_duration = 10
baseline_time, baseline_energy_avg, baseline_energy_trap=0,0,0
feature_path=f"feat"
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

def initialize_csv():
    if not os.path.exists(output_csv_file):
        header = [
            "APK Name", "Testing Time (s)", "Total Time",
            "Testing Memory (MB)",
            "Testing Temperature (c)",
            "Testing Battery (%)",
            "Testing energy (j)",
            "Testing disk usage (MB)"
        ]
        
        with open(output_csv_file, "w", newline="") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(header)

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


def test_model(feature_path, model_chkpoint):
    apk_hash = os.path.basename(feature_path).split(".")[0]
    
    model = MalwareDetector(input_dimension=253, convolution_algorithm="SAGEConv", convolution_count=3)
    model.load_state_dict(torch.load(model_chkpoint, map_location="cpu")["state_dict"])
    model.eval()
    
    graphs, _ = dgl.data.utils.load_graphs(feature_path)
    g = dgl.add_self_loop(graphs[0])
    
    for attribute in attributes & set(g.ndata.keys()):
        g.ndata[attribute] = g.ndata[attribute].view(-1, 1)
        
    if len(g.ndata.keys()) > 0:
        features = torch.cat([g.ndata[x] for x in g.ndata.keys()], dim=1).float()
    else:
        features = features = (g.in_degrees() + g.out_degrees()).view(-1, 1).float()
        
    g.ndata.clear()
    g.ndata['features'] = features
    
    temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()
    log_phase(apk_hash, "testing started")
    start_time = time.perf_counter()
    
    confidence = torch.nn.Sigmoid()(model(g))
    
    end_time = time.perf_counter()
    log_phase(apk_hash, "decomp ended")
    stop_metric("Testing",temp_initial,memory_initial,disk_initial,end_time-start_time,stop_event,sampler_thread,samples)
    timmings["Testing"]=end_time-start_time
    
    timmings["total"] = timmings["Testing"]
    
    write_csv_row(apk_hash)
    
    if not os.path.exists(f"apk_TESTING_outputs.csv"):
        with open(f"apk_TESTING_outputs.csv", "w") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(["APK Hash", "Malware Confidence"])
            
    with open(f"apk_TESTING_outputs.csv", "a") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow([apk_hash, confidence.item()])
        
if __name__ == "__main__":
    tic = time.time()
    print("Measuring baseline consumption (no extra workload)...")
    baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
    print("Baseline Energy (Average method, J):", round(baseline_energy_avg, 2))
    print("Baseline Energy (Trapezoidal method, J):", round(baseline_energy_trap, 2))
    print("Battery drain based on Average method (%):", round(battery_drain_percentage(baseline_energy_avg), 2))
    print("Battery drain based on Trapezoidal integration (%):", round(battery_drain_percentage(baseline_energy_trap), 2))
    print("Baseline Time Elapse (s):", baseline_time)
    print()
    
    initialize_csv()
    
    parser = argparse.ArgumentParser(description='Test APKS')
    parser.add_argument(
        '-f', '--file-name',
        help='Specific Feature path',
        required=True
    )
    parser.add_argument(
        '-m', '--model-path',
        help='Model to load',
        required=True
    )
    
    args = parser.parse_args()
    feature_path = args.file_name
    model_path = args.model_path
    
    test_model(feature_path, model_path)
    
    print(f"Total processing time: {time.time() - tic} seconds")