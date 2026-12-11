import os
import shutil
import csv
import time
import subprocess
import psutil
import threading
from datetime import datetime

LOG_DIR = "apk_logs"
CSV_FILE = "result.csv"
LOG_FOLDER = "apk_logs/decompilation_FE1"
ARCHIVE_DIR = os.path.join(LOG_DIR, "decompilation_FE1")
ANDROID_DIRECTORY = "android/"
SOURCE_FOLDER = "../final_55"
WORKING_FOLDER = "./"
DESTINATION_FOLDER = "./results/final_55"
output_csv_file = "decompilation_FE1_apk_results.csv"
csv_path = "../class_based_sorted.csv"


def initialize_v():
    """Create the result.csv if it does not exist."""
    if not os.path.exists(CSV_FILE):
        with open(CSV_FILE, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["apk_name", "result", "run"])


def get_apk_order_from_csv(csv_path):
    """Read CSV and return ordered list of APK filenames that exist in SOURCE_FOLDER."""
    ordered_apks = []
    with open(csv_path, newline='') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            apk = row['md5_hash'].strip() + ".apk"
            full_path = os.path.join(SOURCE_FOLDER, apk)
            if os.path.isfile(full_path):
                ordered_apks.append(apk)
            else:
                print(f"[WARNING] APK '{apk}' listed in CSV not found in folder.")
    return ordered_apks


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
        "APK Name", "Decompilation Time (s)", "Feature Extraction Time (s)",
        "Decompilation Memory (MB)", "Feature Extraction Memory (MB)",
        "Decompilation Temperature (c)", "Feature Extraction Temperature (c)",
        "Decompilation Battery (%)", "Feature Extraction Battery (%)",
        "Decompilation energy (j)", "Feature Extraction energy (j)",
        "Decompilation disk usage (MB)", "Feature Extraction disk usage (MB)"
    ]
    with open(output_csv_file, "w", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(header)


def prepare_env():
    os.makedirs(WORKING_FOLDER, exist_ok=True)
    os.makedirs(DESTINATION_FOLDER, exist_ok=True)
    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)


def already_processed(apk_name, run):
    """Check if this apk+run is already processed by checking for archived log."""
    expected_log_path_pattern = f"{apk_name}_run{run}"
    # Check if any file in ARCHIVE_DIR starts with expected_log_path_pattern
    for file in os.listdir(ARCHIVE_DIR):
        if file.startswith(expected_log_path_pattern) and file.endswith(".log"):
            return True
    return False


def process_apk(apk_name, run):
    try:
        base_name = apk_name.replace(".apk", "")
        if already_processed(base_name, run):
            print(f"⏩ Skipping {apk_name} (Run {run}), already processed.")
            return

        print(f"[PROCESSING] {apk_name} - Run {run}")

        apk_src = os.path.join(SOURCE_FOLDER, apk_name)
        apk_dest = os.path.join(WORKING_FOLDER, apk_name)
        shutil.copy2(apk_src, apk_dest)

        # Run mamadroid.py for the apk
        cmd = ["python3", "mamadroid.py", "-f", apk_dest, "-d", ANDROID_DIRECTORY]
        subprocess.run(cmd, check=True)

        with open(CSV_FILE, "a", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([apk_name, "OK", run])

        os.remove(apk_dest)
        print(f"✅ Processed: {apk_name} (Run {run})")

    except Exception as e:
        print(f"❌ Error processing {apk_name}: {e}")


def archive_log(apk_name: str, run_nm):
    logfile = os.path.join(LOG_DIR, f"{apk_name}.log")
    if os.path.exists(logfile):
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        archive_file = os.path.join(ARCHIVE_DIR, f"{apk_name}_run{run_nm}_{timestamp}.log")
        shutil.move(logfile, archive_file)
        print(f"📁 Log file archived: {archive_file}")


# ========== Helper to find last processed APK and run ========== #

def find_resume_point(apk_files, csv_file):
    """
    Determine from the CSV file the last run and APK processed,
    and return (run_to_start, apk_index_to_start) to resume processing.
    """
    if not os.path.exists(csv_file):
        return 1, 0  # start from run 1 and first apk

    processed = []  # list of tuples (apk_name, run)
    with open(csv_file, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                run_num = int(row['run'])
                apk_name = row['apk_name']
                processed.append((apk_name, run_num))
            except Exception:
                continue

    if not processed:
        return 1, 0  # No processed records, start fresh

    # Sort by run ascending, and apk order in apk_files
    processed.sort(key=lambda x: (x[1], apk_files.index(x[0]) if x[0] in apk_files else -1))

    last_run = processed[-1][1]

    # Get all apks processed in last_run
    apks_in_last_run = [apk for apk, run in processed if run == last_run]

    # Find the first apk in apk_files not in apks_in_last_run to resume from
    for idx, apk in enumerate(apk_files):
        if apk not in apks_in_last_run:
            # Resume same run, from this apk index
            return last_run, idx

    # If all apks done in last_run, resume next run at apk 0
    return last_run + 1, 0


# ========== Main Execution ========== #

def main():
    # Fork once for monitoring child processes
    pid = os.fork()
    if pid == 0:
        launch_monitor()
        os._exit(0)
    else:
        initialize_csv()
        initialize_v()
        prepare_env()

        apk_files = get_apk_order_from_csv(csv_path)
        if not apk_files:
            print("[ERROR] No APKs found to process.")
            return

        print(f"Total APKs to process: {len(apk_files)}")

        # Find where to resume
        run_to_start, apk_start_index = find_resume_point(apk_files, CSV_FILE)
        print(f"Resuming from run {run_to_start}, apk index {apk_start_index} ({apk_files[apk_start_index] if apk_start_index < len(apk_files) else 'N/A'})")

        TOTAL_RUNS = 5
        for run in range(run_to_start, TOTAL_RUNS + 1):
            print(f"\n========== RUN {run}/{TOTAL_RUNS} ==========\n")
            for i in range(apk_start_index if run == run_to_start else 0, len(apk_files)):
                apk = apk_files[i]
                process_apk(apk, run)
                archive_log(apk.replace(".apk", ""), run)
            # After first run, next runs start from apk 0
            apk_start_index = 0

        print("\nProcess completed.")


if __name__ == "__main__":
    main()
