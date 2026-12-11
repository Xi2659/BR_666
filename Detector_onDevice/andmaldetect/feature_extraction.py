import argparse
import os
import sys
import traceback
from pathlib import Path
from typing import Dict, List, Optional

import dgl
import networkx as nx
import torch
from androguard.core.analysis.analysis import MethodAnalysis
from androguard.misc import AnalyzeAPK
from pygtrie import StringTrie

import psutil
import csv
import shutil
import threading
import time

ATTRIBUTES = ['external', 'entrypoint', 'native', 'public', 'static', 'codesize', 'api', 'user']
# package_directory = os.path.dirname(os.path.abspath(__file__))

output_csv_file = f"apk_FEATURE_metrics.csv"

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
            "APK Name", "Decompilation Time (s)", "Call Graph Extraction Time (s)", "Feature Extraction Time (s)",
            "Data gen time (s)", "Decompilation Memory (MB)", "Call Graph Extraction Memory (MB)", "Feature Extraction Memory (MB)"
            "Data gen Memory (MB)", "Decompilation Temperature (c)", "Call Graph Extraction Temperature (c)", "Feature Extraction Temperature (c)",
            "Data gen Temperature (c)", "Decompilation Battery (%)", "Call Graph Extraction Battery (%)", "Feature Extraction Battery (%)",
            "Data gen Battery (%)", "Decompilation energy (j)", "Call Graph Extraction energy (j)", "Feature Extraction energy (j)",
            "Data gen energy (j)", "Decompilation disk usage (MB)", "Call Graph Extraction disk usage (MB)", "Feature Extraction disk usage (MB)",
            "Data gen disk usage (MB)"
        ]
        
        with open(output_csv_file, "w", newline="") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(header)
            
def write_csv_row(apk_name):
    row = [
        apk_name,
        timmings.get("decompilation", 0),
        timmings.get("cg", 0),
        timmings.get("feat", 0),
        timmings.get("save", 0),
        memory_usages.get("decompilation", 0),
        memory_usages.get("cg", 0),
        memory_usages.get("feat", 0),
        memory_usages.get("save", 0),
        temperatures.get("decompilation", 0),
        temperatures.get("cg", 0),
        temperatures.get("feat", 0),
        temperatures.get("save", 0),
        battery_drain.get("decompilation", 0),
        battery_drain.get("cg", 0),
        battery_drain.get("feat", 0),
        battery_drain.get("save", 0),
        energy_usages.get("decompilation", 0),
        energy_usages.get("cg", 0),
        energy_usages.get("feat", 0),
        energy_usages.get("save", 0),
        disk_usages.get("decompilation", 0),
        disk_usages.get("cg", 0),
        disk_usages.get("feat", 0),
        disk_usages.get("save", 0)
    ]
    with open(output_csv_file, "a", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(row)

def log_phase(apk_name: str, message: str):
    """Log phase markers to the APK-specific log file."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    logfile = f"apk_logs/{apk_name}.log"
    with open(logfile, "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")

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


def memoize(function):
    """
    Alternative to @lru_cache which could not be pickled in ray
    :param function: Function to be cached
    :return: Wrapped function
    """
    memo = {}

    def wrapper(*args):
        if args in memo:
            return memo[args]
        else:
            rv = function(*args)
            memo[args] = rv
            return rv

    return wrapper

class FeatureExtractors:
    NUM_PERMISSION_GROUPS = 20
    NUM_API_PACKAGES = 226
    NUM_OPCODE_MAPPINGS = 21

    @staticmethod
    def _get_opcode_mapping() -> Dict[str, int]:
        """
        Group opcodes and assign them an ID
        :return: Mapping from opcode group name to their ID
        """
        mapping = {x: i for i, x in enumerate(['nop', 'mov', 'return',
                                               'const', 'monitor', 'check-cast', 'instanceof', 'new',
                                               'fill', 'throw', 'goto/switch', 'cmp', 'if', 'unused',
                                               'arrayop', 'instanceop', 'staticop', 'invoke',
                                               'unaryop', 'binop', 'inline'])}
        mapping['invalid'] = -1
        return mapping

    @staticmethod
    @memoize
    def _get_instruction_type(op_value: int) -> str:
        """
        Get instruction group name from instruction
        :param op_value: Opcode value
        :return: String containing ID of :instr:
        """
        if 0x00 == op_value:
            return 'nop'
        elif 0x01 <= op_value <= 0x0D:
            return 'mov'
        elif 0x0E <= op_value <= 0x11:
            return 'return'
        elif 0x12 <= op_value <= 0x1C:
            return 'const'
        elif 0x1D <= op_value <= 0x1E:
            return 'monitor'
        elif 0x1F == op_value:
            return 'check-cast'
        elif 0x20 == op_value:
            return 'instanceof'
        elif 0x22 <= op_value <= 0x23:
            return 'new'
        elif 0x24 <= op_value <= 0x26:
            return 'fill'
        elif 0x27 == op_value:
            return 'throw'
        elif 0x28 <= op_value <= 0x2C:
            return 'goto/switch'
        elif 0x2D <= op_value <= 0x31:
            return 'cmp'
        elif 0x32 <= op_value <= 0x3D:
            return 'if'
        elif (0x3E <= op_value <= 0x43) or (op_value == 0x73) or (0x79 <= op_value <= 0x7A) or (
                0xE3 <= op_value <= 0xED):
            return 'unused'
        elif (0x44 <= op_value <= 0x51) or (op_value == 0x21):
            return 'arrayop'
        elif (0x52 <= op_value <= 0x5F) or (0xF2 <= op_value <= 0xF7):
            return 'instanceop'
        elif 0x60 <= op_value <= 0x6D:
            return 'staticop'
        elif (0x6E <= op_value <= 0x72) or (0x74 <= op_value <= 0x78) or (0xF0 == op_value) or (
                0xF8 <= op_value <= 0xFB):
            return 'invoke'
        elif 0x7B <= op_value <= 0x8F:
            return 'unaryop'
        elif 0x90 <= op_value <= 0xE2:
            return 'binop'
        elif 0xEE == op_value:
            return 'inline'
        else:
            return 'invalid'

    @staticmethod
    def _mapping_to_bitstring(mapping: List[int], max_len) -> torch.Tensor:
        """
        Convert opcode mappings to bitstring
        :param max_len:
        :param mapping: List of IDs of opcode groups (present in an method)
        :return: Binary tensor of length `len(opcode_mapping)` with value 1 at positions specified by :poram mapping:
        """
        size = torch.Size([1, max_len])
        if len(mapping) > 0:
            indices = torch.LongTensor([[0, x] for x in mapping]).t()
            values = torch.LongTensor([1] * len(mapping))
            tensor = torch.sparse.LongTensor(indices, values, size)
        else:
            tensor = torch.sparse.LongTensor(size)
        # Sparse tensor is normal tensor on CPU!
        return tensor.to_dense().squeeze()

    @staticmethod
    def _get_api_trie() -> StringTrie:
        apis = open(os.path.join("metadata", "api.list")).readlines()
        api_list = {x.strip(): i for i, x in enumerate(apis)}
        api_trie = StringTrie(separator='.')
        for k, v in api_list.items():
            api_trie[k] = v
        return api_trie

    @staticmethod
    @memoize
    def get_api_features(api: MethodAnalysis) -> Optional[torch.Tensor]:
        if not api.is_external():
            return None
        api_trie = FeatureExtractors._get_api_trie()
        name = str(api.class_name)[1:-1].replace('/', '.')
        _, index = api_trie.longest_prefix(name)
        if index is None:
            indices = []
        else:
            indices = [index]
        feature_vector = FeatureExtractors._mapping_to_bitstring(indices, FeatureExtractors.NUM_API_PACKAGES)
        return feature_vector

    @staticmethod
    @memoize
    def get_user_features(user: MethodAnalysis) -> Optional[torch.Tensor]:
        if user.is_external():
            return None
        opcode_mapping = FeatureExtractors._get_opcode_mapping()
        opcode_groups = set()
        for instr in user.get_method().get_instructions():
            instruction_type = FeatureExtractors._get_instruction_type(instr.get_op_value())
            instruction_id = opcode_mapping[instruction_type]
            if instruction_id >= 0:
                opcode_groups.add(instruction_id)
        # 1 subtraction for 'invalid' opcode group
        feature_vector = FeatureExtractors._mapping_to_bitstring(list(opcode_groups), len(opcode_mapping) - 1)
        return torch.LongTensor(feature_vector)


def process(source_file: Path, dest_dir: Path):
    try:
        apk_name = source_file.stem.replace(".apk", "")
        
        temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()
        log_phase(apk_name, "decomp started")
        start_time = time.perf_counter()
        _, _, dx = AnalyzeAPK(source_file)
        end_time = time.perf_counter()
        log_phase(apk_name, "decomp ended")
        stop_metric("decompilation",temp_initial,memory_initial,disk_initial,end_time-start_time,stop_event,sampler_thread,samples)
        timmings["decompilation"]=end_time-start_time
        
        temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()
        log_phase(apk_name, "cg saving started")
        start_time = time.perf_counter()
        cg = dx.get_call_graph()
        end_time = time.perf_counter()
        log_phase(apk_name, "cg saved")
        stop_metric("cg",temp_initial,memory_initial,disk_initial,end_time-start_time,stop_event,sampler_thread,samples)
        timmings["cg"]=end_time-start_time
        
        temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()
        log_phase(apk_name, "feature extraction started")
        start_time = time.perf_counter()
        mappings = {}
        for node in cg.nodes():
            features = {
                "api": torch.zeros(FeatureExtractors.NUM_API_PACKAGES),
                "user": torch.zeros(FeatureExtractors.NUM_OPCODE_MAPPINGS)
            }
            if node.is_external():
                features["api"] = FeatureExtractors.get_api_features(node)
            else:
                features["user"] = FeatureExtractors.get_user_features(node)
            mappings[node] = features
        nx.set_node_attributes(cg, mappings)
        cg = nx.convert_node_labels_to_integers(cg)
        end_time = time.perf_counter()
        log_phase(apk_name, "feature extraction ended")
        stop_metric("feat",temp_initial,memory_initial,disk_initial,end_time-start_time,stop_event,sampler_thread,samples)
        timmings["feat"]=end_time-start_time
        
        temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric()
        log_phase(apk_name, "saving started")
        start_time = time.perf_counter()
        dg = dgl.from_networkx(cg, node_attrs=ATTRIBUTES)
        dest_dir = dest_dir / f'{apk_name}.fcg'
        dgl.data.utils.save_graphs(str(dest_dir), [dg])
        end_time = time.perf_counter()
        log_phase(apk_name, "saving ended")
        stop_metric("save",temp_initial,memory_initial,disk_initial,end_time-start_time,stop_event,sampler_thread,samples)
        timmings["save"]=end_time-start_time
        
        print(f"Processed {source_file}")
        write_csv_row(apk_name)
    except:
        print(f"Error while processing {source_file}")
        traceback.print_exception(*sys.exc_info())
        return

if __name__ == '__main__':
    tic = time.time()
    print("Measuring baseline consumption (no extra workload)...")
    baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
    print("Baseline Energy (Average method, J):", round(baseline_energy_avg, 2))
    print("Baseline Energy (Trapezoidal method, J):", round(baseline_energy_trap, 2))
    print("Battery drain based on Average method (%):", round(battery_drain_percentage(baseline_energy_avg), 2))
    print("Battery drain based on Trapezoidal integration (%):", round(battery_drain_percentage(baseline_energy_trap), 2))
    print("Baseline Time Elapse (s):", baseline_time)
    print()
    
    parser = argparse.ArgumentParser(description='Preprocess APK Dataset into Graphs')
    parser.add_argument(
        '-f', '--file-name',
        help='Specific APK File',
        required=True
    )
    parser.add_argument(
        '-d', '--dest-dir',
        help='The directory to store processed graphs',
        required=True
    )
    
    initialize_csv()
    
    args = parser.parse_args()
    apk_file = Path(args.file_name)
    
    if not apk_file.exists():
        raise FileNotFoundError(f'{apk_file} not found')
    
    dest_dir = Path(args.dest_dir)
    if not dest_dir.exists():
        # raise FileNotFoundError(f'{dest_dir} not found')
        os.makedirs(dest_dir, exist_ok=True)
    
    apk_file_name = apk_file.stem
    dest_files = set([x.name for x in dest_dir.iterdir() if x.is_file()])
    
    if apk_file_name in dest_files:
        print(f"{apk_file_name} already Done!")
        exit()
    
    process(apk_file, dest_dir)
    print("DONE")
    
    print(f"Total processing time: {time.time() - tic} seconds")
