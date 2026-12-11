import subprocess
import shutil
import os
import time
import csv
import psutil
import threading
from datetime import datetime

NUM_RUNS = 5
LOG_DIR = "apk_logs"
ARCHIVE_DIR = os.path.join(LOG_DIR, "markov")
output_csv_file = "mamastat_apk_results.csv"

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

# =========================================================== #
def log_top_data(child_pid, monitor_pid):
    apk_name = get_apk_name(child_pid)
    print(apk_name)
    log_file_path = os.path.join(LOG_DIR, f"{apk_name}.log")
    marker_path = os.path.join(LOG_DIR, f".pid_{child_pid}")

    if os.path.exists(marker_path):
        return

    with open(marker_path, 'w') as f:
        f.write("logging")

    with open(log_file_path, 'w') as f:
        f.write("Timestamp    PID   USER      PR  NI    VIRT    RES    SHR S  %CPU %MEM     TIME+ COMMAND\n")

    def monitor():
        while psutil.pid_exists(child_pid):
            try:
                # Collect all descendant PIDs including child_pid
                p = psutil.Process(child_pid)
                all_descendants = [p.pid] + [desc.pid for desc in p.children(recursive=True)]
                
                # Exclude the monitor script's own PID
                all_descendants = [pid for pid in all_descendants if pid != monitor_pid]
                print(f"All Decendants: {all_descendants}")
                if not all_descendants:
                    break

                pid_list = ','.join(map(str, all_descendants))
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

              
                lines = [f"{p.cpu_percent(interval=0.5)},{p.memory_percent()}"]
                print(f"Top line found: {lines}")

                with open(log_file_path, 'a') as f:
                    for line in lines:
                        f.write(f"{timestamp} {line}\n")

            except Exception as e:
                print(f"Error monitoring PID {child_pid}: {e}")
            #time.sleep(0.1)

        os.remove(marker_path)

    threading.Thread(target=monitor, daemon=True).start()


# =========================================================== #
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
    # Assume 'phone_runner.py' is the parent script we're watching
    while True:
        parent_procs = os.getppid()
        if parent_procs:
            print(f"Detected phone_runner.py with PID {parent_procs}")
            monitor_children(parent_procs)
            break
        time.sleep(0.1)


# ========== APK Processing Functions ========== #
def initialize_csv():
    if os.path.exists(output_csv_file): return
    header = [
        "APK Name",
        "Feature Extraction Time (s)",
        "Feature Extraction Memory (MB)",
        "Feature Extraction CPU (%)",
        "Feature Extraction Temperature (c)",
        "Feature Extraction Battery (%)",
        "Feature Extraction Energy (j)",
        "Feature Extraction Disk Usage (Bytes)"
    ]
    
    with open(output_csv_file, "w", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(header)

def archive_log(apk_name: str, run_number: int):
    """Archive the log file after processing."""
    logfile = os.path.join(LOG_DIR, f"{apk_name}.log")
    if os.path.exists(logfile):
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        archive_file = os.path.join(ARCHIVE_DIR, f"{apk_name}_run{run_number}_{timestamp}.log")
        os.makedirs(ARCHIVE_DIR, exist_ok=True)
        shutil.move(logfile, archive_file)
        print(f"Log archived: {archive_file}")

def initialize_result_csv():
    if not os.path.exists("result.csv"):
        with open("result.csv", "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["apk_name", "result", "run"])

def log_processed(apk_name, run):
    with open("result.csv", "a", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([apk_name, "OK", run])

def get_resume_point(apk_list, result_file):
    if not os.path.exists(result_file):
        return 1, 0  # First run, no APK done yet

    completed = set()
    with open(result_file, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            completed.add((row['apk_name'], int(row['run'])))

    for run in range(1, NUM_RUNS + 1):
        for i, apk in enumerate(apk_list):
            if (apk, run) not in completed:
                return run, i  # Resume from here
    return NUM_RUNS + 1, 0  # All done


def process_apk(apk_txt_path: str, run_number: int):
    """Process a single APK text file."""
    apk_name = os.path.splitext(os.path.basename(apk_txt_path))[0]
    print(f"\n🔁 Processing {apk_name} (Run {run_number})")
    
    try:    
        result = subprocess.Popen(
            ["python", "run_repeater_final.py", apk_txt_path, str(run_number)]
        )
        result.wait()
        print(f"[✓] {apk_name} processed successfully")
        return True
    except subprocess.CalledProcessError as e:
        print(f"[✗] Failed to process {apk_name}")
        print("Return code:", e.returncode)
        print("stdout:", e.stdout)
        print("stderr:", e.stderr)
        return False

def get_apk_order_from_csv(csv_path):
    ordered_apks = []
    with open(csv_path, newline='') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            apk = row['md5_hash'].strip() + ".txt"
            full_path = os.path.join("graphs", apk)
            if os.path.isfile(full_path):
                ordered_apks.append(apk)
            else:
                print(f"[WARNING] APK '{apk}' listed in CSV not found.")
    return ordered_apks


def main():
    # Initialize environment
    pid = os.fork()
    if pid == 0:
        launch_monitor()
        os._exit(0)
    else:
        initialize_csv()
        initialize_result_csv()
        os.makedirs(LOG_DIR, exist_ok=True)
        
        apk_files = get_apk_order_from_csv("../class_based_sorted.csv")
        if not apk_files:
            print("No APK text files found.")
            return

        resume_run, resume_index = get_resume_point(apk_files, "result.csv")
        if resume_run > NUM_RUNS:
            print("✅ All runs completed already.")
            return

        print(f"Resuming from run {resume_run}, APK index {resume_index}")

        for run_number in range(resume_run, NUM_RUNS + 1):
            print(f"\n🏁 Starting run {run_number} of {NUM_RUNS}")
            start_index = resume_index if run_number == resume_run else 0

            for apk_file in apk_files[start_index:]:
                apk_path = os.path.join("graphs", apk_file)
                try:
                    process_apk(apk_path, run_number)
                    apk_name = os.path.splitext(apk_file)[0]
                    archive_log(apk_name, run_number)
                    log_processed(apk_file, run_number)
                except KeyboardInterrupt:
                    print("\n❌ Interrupted! You can safely resume later.")
                    return
                except Exception as e:
                    print(f"❌ Error processing {apk_file}: {e}")


if __name__ == "__main__":
    main()
