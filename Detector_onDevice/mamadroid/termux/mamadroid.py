"""
info: This is the first script to run after succesfully compiling the Appgraph.java file.
It uses soot to generate the callgraph and parses the graph and abstract the API calls for use by the MaMaStat.py script.
It accepts two arguments using the -f (or --file ) and -d (or --dir) options which specifies respectively, the APK file
(or directory with APK files) to analyze and the to your Android platform directory. Use the -h option to view the help message.
You can also edit the amount of memory allocated to the JVM heap space to fit your machine capabilities.
"""

import psutil
import os
import time
import csv
import shutil
import threading
import logging
import glob
import datetime
from subprocess import Popen, PIPE
import parseGraph
import shlex
import argparse
import abstractGraph

# ================================================

output_csv_file = "decompilation_FE1_apk_results.csv"

monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature = 0
peak_memory_usage = 0
sampling_interval = 0.1
measure_duration = 10
baseline_time, baseline_energy_avg, baseline_energy_trap = 1,1,1
feature_path = "./"


timmings = {}
memory_usages = {}
temperatures = {}
battery_drain = {}
cpu_changes = {}
disk_usages = {}
energy_usages = {}
processes = {}
ram_usages = {}


def log_apk(apk_name: str):
    """Initialize APK-specific log file."""
    try:
        os.makedirs("apk_logs", exist_ok=True)
        logfile = f"apk_logs/{apk_name}.log"
        with open(logfile, "w") as f:
            f.write(f"{apk_name} [START] {datetime.datetime.now()}\n")
    except Exception as e:
        logging.error(f"Failed to create APK log: {str(e)}")

def log_phase(apk_name: str, message: str):
    """Log phase markers to APK log."""
    try:
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        logfile = f"apk_logs/{apk_name}.log"
        with open(logfile, "a") as f:
            try:
                f.write(f"{timestamp} [PHASE] {message}\n")
            except Exception as e:
                logging.error(f"Failed to write message in log file: {str(e)}")
    except Exception as e:
        logging.error(f"Failed to log phase: {str(e)}")


# ================================================


def write_csv_row(apk_name):
    header = [
        "APK Name",
        "Decompilation Time (s)",
        "Feature Extraction Time (s)",
        "Decompilation Memory (MB)",
        "Feature Extraction Memory (MB)",
        "Decompilation Temperature (c)",
        "Feature Extraction Temperature (c)",
        "Decompilation Battery (%)",
        "Feature Extraction Battery (%)",
        "Decompilation energy (j)",
        "Feature Extraction energy (j)",
        "Decompilation disk usage (MB)",
        "Feature Extraction disk usage (MB)",
    ]
    row = {
        "APK Name": apk_name,
        "Decompilation Time (s)": timmings.get("decompilation", 0),
        "Feature Extraction Time (s)": timmings.get("fe1", 0),
        "Decompilation Memory (MB)": memory_usages.get("decompilation", 0),
        "Feature Extraction Memory (MB)": memory_usages.get("fe1", 0),
        "Decompilation Temperature (c)": temperatures.get("decompilation", 0),
        "Feature Extraction Temperature (c)": temperatures.get("fe1", 0),
        "Decompilation Battery (%)": battery_drain.get("decompilation", 0),
        "Feature Extraction Battery (%)": battery_drain.get("fe1", 0),
        "Decompilation energy (j)": energy_usages.get("decompilation", 0),
        "Feature Extraction energy (j)": energy_usages.get("fe1", 0),
        "Decompilation disk usage (MB)": disk_usages.get("decompilation", 0),
        "Feature Extraction disk usage (MB)": disk_usages.get("fe1", 0),
    }
    with open(output_csv_file, "a", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=header)
        writer.writerow(row)


# ================================================================================================================================================


logging.basicConfig(
    filename="energy_log.txt", level=logging.INFO, format="%(asctime)s - %(message)s"
)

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
    return read_value(temperature_path) / 10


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
        if voltage_u < 0:
            voltage_u = 3.7 * 1e6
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
    sampler_thread = threading.Thread(
        target=sample_power, args=(samples, sampling_interval, stop_event, start_signal)
    )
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

    effective_interval = (
        time_elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval
    )
    energy_trap = 0
    if len(samples) > 1:
        for i in range(len(samples) - 1):
            energy_trap += ((samples[i] + samples[i + 1]) / 2) * effective_interval

    return time_elapsed, energy_avg, energy_trap


def start_metric():
    global monitor_thread, stop_monitoring
    stop_monitoring.clear()
    monitor_thread = threading.Thread(target=memory_monitor, daemon=True)
    monitor_thread.start()
    samples = []
    temp_initial = get_temperature()
    memory_initial = measure_memory()
    disk_initial = get_disk_space()
    print("Initial temperature:", temp_initial)
    stop_event = threading.Event()
    start_signal = threading.Event()
    sampler_thread = threading.Thread(
        target=sample_power, args=(samples, sampling_interval, stop_event, start_signal)
    )
    sampler_thread.start()
    start_signal.set()
    return (
        temp_initial,
        memory_initial,
        disk_initial,
        stop_event,
        sampler_thread,
        samples,
    )


def stop_metric(
    step,
    temp_initial,
    memory_initial,
    disk_initial,
    time_elapsed,
    stop_event,
    sampler_thread,
    samples,
):
    global monitor_thread, peak_memory_usage, stop_monitoring

    stop_monitoring.set()
    if monitor_thread is not None:
        monitor_thread.join()
    # memory_final=measure_memory()
    stop_event.set()
    sampler_thread.join()

    average_power = sum(samples) / len(samples)
    energy_consumed_avg = average_power * time_elapsed

    effective_interval = (
        time_elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval
    )
    energy_consumed_trap = 0
    if len(samples) > 1:
        for i in range(len(samples) - 1):
            energy_consumed_trap += (
                (samples[i] + samples[i + 1]) / 2
            ) * effective_interval

    # net_energy_avg = energy_consumed_avg - (time_elapsed * baseline_energy_avg / baseline_time)
    net_energy_trap = energy_consumed_trap - (
        time_elapsed * baseline_energy_trap / baseline_time
    )
    # temp_final = get_temperature()
    # temp_change=temp_final-temp_initial
    # memory_change=memory_final-memory_initial
    disk_usages[step] = get_disk_space() - disk_initial
    temperatures[step] = max(peak_temperature - temp_initial, 0)
    memory_usages[step] = max(peak_memory_usage - memory_initial, 0)
    battery_drainage = battery_drain_percentage(net_energy_trap)
    battery_drain[step] = max(battery_drainage, 0)
    timmings[step] = time_elapsed
    # cpu_changes[step]=max(round(final_cpu , 5)-initial_cpu,0)
    energy_usages[step] = max(energy_consumed_avg, 0)


# =====================================================================================================#


def parseargs():
    parser = argparse.ArgumentParser(
        description="MaMaDroid - Analyze Android Apps for Maliciousness. For optimum performance, run on a machine with more than 16G RAM. Minimum RAM requirement is 4G."
    )
    parser.add_argument(
        "-f",
        "--file",
        help="APK file to analyze or a directory with more than one APK to analyze.",
        type=str,
        required=True,
    )
    parser.add_argument(
        "-d",
        "--dir",
        help="The path to your Android platform directory",
        type=str,
        required=True,
    )
    args = parser.parse_args()
    return args


def _make_dirs(_base_dir):
    try:
        os.mkdir(_base_dir + "/graphs")
        os.mkdir(_base_dir + "/package")
        os.mkdir(_base_dir + "/family")
        os.mkdir(_base_dir + "/class")
    except OSError:
        print(
            "MaMaDroid Info: One or more of the default directory already exists. Skipping directory creation..."
        )


def _repeated_function(app, _app_dir):
    try:
        if os.path.isfile(app + ".txt"):
            print("MaMaDroid Info: Finished call graph extraction, now parsing...")
            _graphFile = parseGraph.parse_graph(app + ".txt", _app_dir)
            print("MaMaDroid Info: Finished parsing the graph, now abstracting...")
            abstractGraph._preprocess_graph(_graphFile, _app_dir)
            os.remove(app + ".txt")
        else:
            print("MaMaDroid Info: There was an error extracting call graphs from", app)
    except Exception as err:
        print("MaMaDroid Info:", err)


def main():
    _base_dir = os.getcwd()

    apps = parseargs()

    if os.path.isdir(apps.file):
        _apk_dir = apps.file.split("/")[-1]
        if len(_apk_dir) == 0:
            _apk_dir = apps.file.split("/")[-2]

        _app_dir = _base_dir + "/" + _apk_dir
        _make_dirs(_app_dir)

        for app in glob.glob(apps.file + "/*.apk"):
            print("Measuring baseline consumption (no extra workload)...")
            baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
            print("Baseline Energy (Average method, J):", round(baseline_energy_avg, 2))
            print("Baseline Energy (Trapezoidal method, J):", round(baseline_energy_trap, 2))
            print("Battery drain based on Average method (%):", round(battery_drain_percentage(baseline_energy_avg), 2))
            print("Battery drain based on Trapezoidal integration (%):", round(battery_drain_percentage(baseline_energy_trap), 2))
            print("Baseline Time Elapse (s):", baseline_time)
            print()
            # ====================================================#
            log_apk(app)
            apk_name = os.path.splitext(os.path.basename(app))[0]
            (
                temp_initial,
                memory_initial,
                disk_initial,
                stop_event,
                sampler_thread,
                samples,
            ) = start_metric()
            log_phase(apk_name,"Decompilation started")
            start_time = time.perf_counter()
            # =======================================================#
            cmd ="java -Xms4g -Xmx16g -XX:+UseConcMarkSweepGC -cp ./soot_jars/soot-infoflow-android.jar:./soot_jars/soot-infoflow.jar:./soot_jars/soot-trunk.jar:.:./soot_jars/axml-2.0.jar Appgraph " + app + " " + apps.dir
            ran = Popen(shlex.split(cmd))
            while 1:
                check = Popen.poll(ran)
                if check is not None:  # check if process is still running
                    break
            # ==========================================================#
            end_time = time.perf_counter()
            log_phase(apk_name,"Decompilation Ended")
            stop_metric(
                "decompilation",
                temp_initial,
                memory_initial,
                disk_initial,
                end_time - start_time,
                stop_event,
                sampler_thread,
                samples,
            )
            timmings["decompilation"] = end_time - start_time
            # ============================================================#
            if ran.communicate()[1]:
                # ====================================#
                (
                    temp_initial,
                    memory_initial,
                    disk_initial,
                    stop_event,
                    sampler_thread,
                    samples,
                ) = start_metric()
                log_phase(apk_name,"FE1 started")
                start_time = time.perf_counter()
                # =========================================#
                _repeated_function(app, _app_dir)
                # =========================================#
                end_time = time.perf_counter()
                log_phase(apk_name,"FE1 Ended")
                stop_metric(
                    "fe1",
                    temp_initial,
                    memory_initial,
                    disk_initial,
                    end_time - start_time,
                    stop_event,
                    sampler_thread,
                    samples,
                )
                timmings["fe1"] = end_time - start_time

            else:
                (
                    temp_initial,
                    memory_initial,
                    disk_initial,
                    stop_event,
                    sampler_thread,
                    samples,
                ) = start_metric()
                log_phase(apk_name,"FE1 started")
                start_time = time.perf_counter()
                # =========================================#
                _repeated_function(app, _app_dir)
                # =========================================#
                end_time = time.perf_counter()
                log_phase(apk_name,"FE1 Ended")
                stop_metric(
                    "fe1",
                    temp_initial,
                    memory_initial,
                    disk_initial,
                    end_time - start_time,
                    stop_event,
                    sampler_thread,
                    samples,
                )
                timmings["fe1"] = end_time - start_time
            clean_name = app.rsplit(".apk", 1)[0]
            write_csv_row(clean_name)

    else:
        _make_dirs(_base_dir)
        print("Measuring baseline consumption (no extra workload)...")
        baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
        print("Baseline Energy (Average method, J):", round(baseline_energy_avg, 2))
        print("Baseline Energy (Trapezoidal method, J):", round(baseline_energy_trap, 2))
        print("Battery drain based on Average method (%):", round(battery_drain_percentage(baseline_energy_avg), 2))
        print("Battery drain based on Trapezoidal integration (%):", round(battery_drain_percentage(baseline_energy_trap), 2))
        print("Baseline Time Elapse (s):", baseline_time)
        print()
        # ====================================================#
        clean_name = os.path.splitext(os.path.basename(apps.file))[0]
        final_name = os.path.splitext(os.path.basename(apps.file.lstrip("./")))[0]
        log_apk(clean_name)
        (
            temp_initial,
            memory_initial,
            disk_initial,
            stop_event,
            sampler_thread,
            samples,
        ) = start_metric()
        log_phase(clean_name,"Decompilation started")
        start_time = time.perf_counter()
        #=================================================================#
        cmd = (
            "java -Xms4g -Xmx16g -XX:+UseConcMarkSweepGC -cp ./soot_jars/soot-infoflow-android.jar:./soot_jars/soot-infoflow.jar:./soot_jars/soot-trunk.jar:.:./soot_jars/axml-2.0.jar Appgraph "
            + apps.file
            + " "
            + apps.dir
        )
        ran = Popen(shlex.split(cmd))
        while 1:
            check = Popen.poll(ran)
            if check is not None:  # check if process is still running
                break
        end_time = time.perf_counter()
        log_phase(clean_name,"Decompilation Ended")
        stop_metric(
            "decompilation",
            temp_initial,
            memory_initial,
            disk_initial,
            end_time - start_time,
            stop_event,
            sampler_thread,
            samples,
        )
        timmings["decompilation"] = end_time - start_time
        if ran.communicate()[1]:
            # ====================================#
            (
                temp_initial,
                memory_initial,
                disk_initial,
                stop_event,
                sampler_thread,
                samples,
            ) = start_metric()
            log_phase(clean_name,"FE1 started")
            start_time = time.perf_counter()
            # =========================================#
            _repeated_function(apps.file, _base_dir)
            # =========================================#
            end_time = time.perf_counter()
            log_phase(clean_name,"FE1 Ended")
            stop_metric(
                "fe1",
                temp_initial,
                memory_initial,
                disk_initial,
                end_time - start_time,
                stop_event,
                sampler_thread,
                samples,
            )
            timmings["fe1"] = end_time - start_time
        else:
            # ====================================#
            (
                temp_initial,
                memory_initial,
                disk_initial,
                stop_event,
                sampler_thread,
                samples,
            ) = start_metric()
            log_phase(clean_name,"FE1 started")
            start_time = time.perf_counter()
            # =========================================#
            _repeated_function(apps.file, _base_dir)
            # =========================================#
            end_time = time.perf_counter()
            log_phase(clean_name,"FE1 Ended")
            stop_metric(
                "fe1",
                temp_initial,
                memory_initial,
                disk_initial,
                end_time - start_time,
                stop_event,
                sampler_thread,
                samples,
            )
            timmings["fe1"] = end_time - start_time
        clean_name = apps.file.rsplit(".apk", 1)[0]
        write_csv_row(final_name)
        


if __name__ == "__main__":
    main()
