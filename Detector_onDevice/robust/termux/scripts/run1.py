import subprocess
import shutil
import os
import time
import csv
import psutil
import threading
from datetime import datetime
from paths import *

# Constants for all file/directory paths
CONSTANTS = {
    'BASE_DIR': '/root/robust/robustpaper/codes/test/benchmarking',

    'INPUT_CSV': INPUT_CSV,
    'RESULTS_CSV': MASTER_CSV_BENCH_RESULTS,
    'PROCESSED_CSV': CHECKPOINT_CSV_BENCH_RESULT,

    'LOG_DIR': CPU_LOG_DIR_BENCH_RESULT,
    'ARCHIVE_DIR': ARCHIVE_DIR_CPU_LOG_BENCH_RESULT,

    'GRAPH_GEN_PATH': DECOMP_TOOL_ROOT,

    'EMBEDDING_GEN_PATH': FEATURE_EXTRACTION_SCRIPT,
    'CLASSIFY_GEN_PATH': TESTING_SCRIPT,
}
NUM_RUNS = 5  # Only one run per APK

def empty_directory(dir_path):
    """Delete all files and folders inside a directory (but keep the directory)."""
    if not os.path.exists(dir_path):
        return

    for filename in os.listdir(dir_path):
        file_path = os.path.join(dir_path, filename)
        try:
            if os.path.isfile(file_path) or os.path.islink(file_path):
                os.unlink(file_path)  # remove file
            elif os.path.isdir(file_path):
                shutil.rmtree(file_path)  # remove folder
        except Exception as e:
            print(f"Failed to delete {file_path}: {e}")

# ========== CPU Monitoring Functions ========== #
def get_apk_name(pid):
    try:
        cmdline = psutil.Process(pid).cmdline()
        print(f"command line of child process {cmdline}")
        if len(cmdline) >= 2:
            for arg in cmdline:
                if '.apk' in arg:
                    return os.path.basename(arg).replace('.apk', '')
        return f"unknown_{pid}"
    except Exception:
        return f"unknown_{pid}"


def log_top_data(child_pid, monitor_pid):
    apk_name = get_apk_name(child_pid)
    print("found apk_name",apk_name)
    log_file_path = os.path.join(CONSTANTS['LOG_DIR'], f"{apk_name}.log")
    marker_path = os.path.join(CONSTANTS['LOG_DIR'], f".pid_{child_pid}")

    if os.path.exists(marker_path):
        return

    with open(marker_path, 'w') as f:
        f.write("logging")
    with open(log_file_path, 'a') as f:
        f.write("Timestamp    PID   USER      PR  NI    VIRT    RES    SHR S  %CPU %MEM     TIME+ COMMAND\n")

    def monitor():
        while psutil.pid_exists(child_pid):
            try:
                p = psutil.Process(child_pid)
                all_descendants = [p.pid] + [desc.pid for desc in p.children(recursive=True)]
                all_descendants = [pid for pid in all_descendants if pid != monitor_pid]
                if not all_descendants:
                    break

                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                line = f"{p.cpu_percent(interval=0.5)},{p.memory_percent()}"

                with open(log_file_path, 'a') as f:
                    f.write(f"{timestamp} {line}\n")

            except Exception as e:
                print(f"Error monitoring PID {child_pid}: {e}")

        os.remove(marker_path)

    threading.Thread(target=monitor, daemon=True).start()


def monitor_children(parent_pid):
    print(f"Monitoring children of PID {parent_pid}")
    monitor_pid = os.getpid()
    monitored_pids = set()

    while psutil.pid_exists(parent_pid):
        try:
            parent = psutil.Process(parent_pid)
            children = parent.children(recursive=False)
            for child in children:
                if child.pid != monitor_pid and child.pid not in monitored_pids:
                    print(f"Detected child PID {child.pid}")
                    log_top_data(child.pid, monitor_pid)
                    monitored_pids.add(child.pid)
        except Exception as e:
            print(f"Error monitoring parent PID {parent_pid}: {e}")
        time.sleep(0.1)


def launch_monitor():
    while True:
        parent_procs = os.getppid()
        if parent_procs:
            print(f"Detected phone_runner.py with PID {parent_procs}")
            monitor_children(parent_procs)
            break
        time.sleep(0.1)


# ========== CSV Handling ========== #
def initialize_csv():
    if os.path.exists(CONSTANTS['RESULTS_CSV']):
        return

    header = [
        "APK Name",
        "Decompilation Time (s)",
        "Decompilation Memory (MB)",
        "Decompilation Temperature (c)",
        "Decompilation Battery (%)",
        "Decompilation Energy (j)",
        "Decompilation Disk Usage (MB)",
        "Feature Extraction 1 Time (s)",
        "Feature Extraction 1 Memory (MB)",
        "Feature Extraction 1 Temperature (c)",
        "Feature Extraction 1 Battery (%)",
        "Feature Extraction 1 Energy (j)",
        "Feature Extraction 1 Disk Usage (MB)",
        "Feature Saving Time (s)",
        "Feature Saving Memory (MB)",
        "Feature Saving Temperature (c)",
        "Feature Saving Battery (%)",
        "Feature Saving Energy (j)",
        "Feature Saving Disk Usage (MB)",
        "Testing Time (s)",
        "Testing Memory (MB)",
        "Testing Temperature (c)",
        "Testing Battery (%)",
        "Testing Energy (j)",
        "Testing Disk Usage (MB)"
    ]

    with open(CONSTANTS['RESULTS_CSV'], "w", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(header)


def archive_log(apk_name: str, run_number: int):
    logfile = os.path.join(CONSTANTS['LOG_DIR'], f"{apk_name}.log")
    if os.path.exists(logfile):
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        archive_file = os.path.join(CONSTANTS['ARCHIVE_DIR'], f"{apk_name}_run{run_number}_{timestamp}.log")
        os.makedirs(CONSTANTS['ARCHIVE_DIR'], exist_ok=True)
        shutil.move(logfile, archive_file)
        print(f"Log archived: {archive_file}")


def initialize_result_csv():
    if not os.path.exists(CONSTANTS['PROCESSED_CSV']):
        with open(CONSTANTS['PROCESSED_CSV'], "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["apk_name", "result", "run"])


def log_processed(apk_name, run):
    with open(CONSTANTS['PROCESSED_CSV'], "a", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([apk_name, "OK", run])


def get_resume_point(apk_list, result_file):
    if not os.path.exists(result_file):
        return 1, 0

    completed = set()
    with open(result_file, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            completed.add((row['apk_name'], int(row['run'])))

    for run in range(1, NUM_RUNS + 1):
        for i, apk in enumerate(apk_list):
            if (apk, run) not in completed:
                return run, i

    return NUM_RUNS + 1, 0


# ========== UPDATED: Read CSV using APK_PATH_ROOT ========== #
def get_apk_info_from_csv(csv_file):
    apk_info = []

    if not os.path.exists(csv_file):
        print(f"CSV file not found: {csv_file}")
        return apk_info

    with open(csv_file, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if 'md5_hash' in row and 'family_class' in row:
                apk_name = row['md5_hash']
                apk_path = os.path.join(APK_PATH_ROOT, apk_name + ".apk")
                apk_info.append({
                    'name': apk_name,
                    'apk_path': apk_path,
                    'orig_class': row['family_class']
                })
            else:
                print(f"Skipping invalid row: {row}")

    return apk_info


def process_apk(apk_name: str,apk_path: str, apk_orig_class: str, run_number: int):
    # ensure no stale log exists for this apk
    
    # apk_name = os.path.splitext(os.path.basename(apk_path))[0]
    # live_log = os.path.join(CONSTANTS['LOG_DIR'], f"{apk_name}.log")
    # if os.path.exists(live_log):
    #     os.remove(live_log)

    print(f"\n🔁 Processing {apk_name} (Run {run_number})")

    try:

        result = subprocess.Popen(
            ["python", BENCHMARKING_SCRIPT_2, apk_name, apk_path,apk_orig_class, str(run_number)]
        )

        log_file = os.path.join(CONSTANTS['LOG_DIR'], f"{apk_name}.log")

        waited = 0
        while not os.path.exists(log_file) and waited < 5:
            time.sleep(0.5)
            waited += 0.5

        if os.path.exists(log_file):
            with open(log_file, "r") as f:
                content = f.read()
                if "Timestamp" not in content:
                    time.sleep(0.5)

        result.wait()
        print(f"[✓] {apk_name} processed successfully")
        return True

    except subprocess.CalledProcessError as e:
        print(f"[✗] Failed to process {apk_name}")
        print("Return code:", e.returncode)
        print("stdout:", e.stdout)
        print("stderr:", e.stderr)
        return False


def main():
    pid = os.fork()
    if pid == 0:
        launch_monitor()
        os._exit(0)
    else:
        initialize_csv()
        initialize_result_csv()
        os.makedirs(CONSTANTS['LOG_DIR'], exist_ok=True)

        apk_info = get_apk_info_from_csv(CONSTANTS['INPUT_CSV'])
        if not apk_info:
            return

        apk_list = [info['name'] for info in apk_info]
        resume_run, resume_index = get_resume_point(apk_list, CONSTANTS['PROCESSED_CSV'])

        if resume_run > NUM_RUNS:
            print("✅ All runs completed already.")
            return

        print(f"Resuming from run {resume_run}, APK index {resume_index}")

        for run_number in range(resume_run, NUM_RUNS + 1):
            print(f"\n🏁 Starting run {run_number} of {NUM_RUNS}")
           # empty_directory(TESTING_RESULTS)
            #mpty_directory(FEATURE_SAVING_RESULT_EMBEDDINGS_ROOT)
           # empty_directory(FEATURE_EXTRACTION_INTERMEDIATE_RESULTS)
            #empty_directory(GRAPH_ROOT)
            start_index = resume_index if run_number == resume_run else 0

            for i in range(start_index, len(apk_info)):
                info = apk_info[i]
                print(info)
                apk_path = info['apk_path']
                apk_name = info['name']
                apk_orig_class = info['orig_class']

                try:
                    process_apk(apk_name,apk_path, apk_orig_class, run_number)
                    archive_log(apk_name, run_number)
                    log_processed(apk_name, run_number)
                    empty_directory(FEATURE_EXTRACTION_INTERMEDIATE_RESULTS)
                except KeyboardInterrupt:
                    print("\n❌ Interrupted! Resume later.")
                    return
                except Exception as e:
                    print(f"❌ Error processing {apk_name}: {e}")
            if (run_number!=NUM_RUNS):
                      empty_directory(TESTING_RESULTS)
                      empty_directory(FEATURE_SAVING_RESULT_EMBEDDINGS_ROOT)
                      empty_directory(FEATURE_EXTRACTION_INTERMEDIATE_RESULTS)
                      empty_directory(GRAPH_ROOT)


if __name__ == "__main__":
    main()
