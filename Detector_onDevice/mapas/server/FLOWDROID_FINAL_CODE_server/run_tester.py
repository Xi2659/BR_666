#!/usr/bin/env python3

import os
import shutil
import time
import subprocess
import pandas as pd
import psutil
import threading
import glob
from datetime import datetime
import csv

# =========================================
# CONFIGURATION
# =========================================
LOG_DIR = "apk_logs"
ARCHIVE_DIR = os.path.join(LOG_DIR, "testing")
RESULTS_FOLDER = "results"   # where all apk_name/test_acg.pickle files exist
WORKING_FOLDER = "./"
PYTHON_SCRIPT = "testing.py"
OUTPUT_CSV_FILE = "pickle_results_metrics.csv"

# =========================================
# SETUP
# =========================================

def initialize_csv():
    """Initialize result CSV file with header if not exists."""
    if not os.path.exists(OUTPUT_CSV_FILE):
        header = [
            "APK Name",
            "Testing Time (s)",
            "Testing Memory (MB)",
            "Testing Temperature (C)",
            "Testing Energy (J)",
            "Testing disk usage (MB)"
        ]
        with open(OUTPUT_CSV_FILE, "w", newline="") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(header)
        print(f"[INFO] Created CSV file: {OUTPUT_CSV_FILE}")
    else:
        print(f"[INFO] Using existing CSV file: {OUTPUT_CSV_FILE}")

def prepare_environment():
    os.makedirs(RESULTS_FOLDER, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)
    os.makedirs(ARCHIVE_DIR, exist_ok=True)

# =========================================
# CPU LOGGING (SAME LOGIC AS ORIGINAL)
# =========================================

def get_pickle_name(pid):
    """
    Extract APK name safely using the path structure 'results/apk_name/test_acg.pickle'.
    """
    try:
        cmdline = psutil.Process(pid).cmdline()
        # Attempt to find a file path argument
        pickle_path = None
        for arg in cmdline:
            if "results" in arg and "test_acg.pickle" in arg:
                pickle_path = arg
                break

        if pickle_path and os.path.exists(pickle_path):
            apk_name = os.path.basename(os.path.dirname(pickle_path))
            return apk_name
        else:
            # fallback: unknown
            return "unknown_apk"
    except Exception as e:
        print(f"[WARN] Could not extract pickle name for PID {pid}: {e}")
        return "unknown_apk"

def log_top_data(child_pid, monitor_pid):
    """Log CPU and memory for a child process (same as apk runner style)."""
    apk_name = get_pickle_name(child_pid)
    print(f"[INFO] Monitoring: {apk_name}")
    log_file_path = os.path.join(LOG_DIR, f"{apk_name}.log")
    marker_path = os.path.join(LOG_DIR, f".pid_{child_pid}")

    if os.path.exists(marker_path):
        return

    with open(marker_path, 'w') as f:
        f.write("logging")

    with open(log_file_path, 'w') as f:
        f.write("Timestamp    %CPU %MEM\n")

    def monitor():
        while psutil.pid_exists(child_pid):
            try:
                p = psutil.Process(child_pid)
                all_descendants = [p.pid] + [desc.pid for desc in p.children(recursive=True)]
                all_descendants = [pid for pid in all_descendants if pid != monitor_pid]

                if not all_descendants:
                    break

                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
                lines = [f"{p.cpu_percent(interval=0.5):.2f},{p.memory_percent():.2f}"]
                with open(log_file_path, 'a') as f:
                    for line in lines:
                        f.write(f"{timestamp} {line}\n")

            except (psutil.NoSuchProcess, psutil.AccessDenied):
                print(f"[monitor] Process ended — stopping monitor for {apk_name}")
                break
            except Exception as e:
                print(f"[monitor] Error: {e}")
                break

        if os.path.exists(marker_path):
            os.remove(marker_path)

    threading.Thread(target=monitor, daemon=True).start()

def monitor_children(parent_pid):
    """Monitor child processes spawned by the runner."""
    print(f"[INFO] Monitoring children of PID {parent_pid}")
    monitor_pid = os.getpid()
    monitored_pids = set()

    while psutil.pid_exists(parent_pid):
        parent = psutil.Process(parent_pid)
        children = parent.children(recursive=False)
        for child in children:
            if child.pid != monitor_pid and child.pid not in monitored_pids:
                print(f"[INFO] Detected child PID {child.pid}")
                log_top_data(child.pid, monitor_pid)
                monitored_pids.add(child.pid)
        time.sleep(0.1)

def launch_monitor():
    """Launch background monitor process for CPU logging."""
    while True:
        parent_pid = os.getppid()
        if parent_pid:
            print(f"[INFO] Detected parent PID {parent_pid}, launching monitor...")
            monitor_children(parent_pid)
            break
        time.sleep(0.1)

# =========================================
# PROCESS EXECUTION
# =========================================

def process_pickle(pickle_path):
    """Runs the testing script for a given pickle file."""
    apk_name = os.path.basename(os.path.dirname(pickle_path))
    print(f"\n[INFO] Processing: {apk_name}")

    # Change to script directory (like in APK runner)
    try:
        subprocess.run(["python3", PYTHON_SCRIPT, pickle_path], check=True, timeout=900)
    except subprocess.TimeoutExpired:
        print(f"[WARN] Timeout while processing {apk_name}")
    except subprocess.CalledProcessError as e:
        print(f"[ERROR] Subprocess failed with code {e.returncode}")

    print(f"[INFO] Completed processing {apk_name}")

def archive_log(apk_name: str, run: int):
    """Archive log file with run number and timestamp"""
    logfile = os.path.join(LOG_DIR, f"{apk_name}.log")
    if os.path.exists(logfile):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        archive_file = os.path.join(ARCHIVE_DIR, f"{apk_name}_run{run}_{timestamp}.log")
        os.makedirs(ARCHIVE_DIR, exist_ok=True)
        shutil.move(logfile, archive_file)

def already_processed(apk_name):
    """Check if log already exists for this pickle."""
    folder_path = os.path.join(LOG_DIR)
    search_pattern = os.path.join(folder_path, f"{apk_name}_*.log")
    return len(glob.glob(search_pattern)) > 0

# =========================================
# MAIN EXECUTION
# =========================================

def main():
    pid = os.fork()
    if pid == 0:
        print(f"Child PID (monitor): {os.getpid()}")
        launch_monitor()
        os._exit(0)
    else:
        initialize_csv()
        prepare_environment()
        start = datetime.now()

    # Find all pickle files
    pickle_paths = glob.glob(os.path.join(RESULTS_FOLDER, "*", "test_acg.pickle"))
    if not pickle_paths:
        print("⚠️ No pickle test files found.")
        return

    # Sort by folder name for consistent processing
    pickle_paths.sort()
    print(f"[INFO] Total pickles to process: {len(pickle_paths)}")

    for path in pickle_paths:
        apk_name = os.path.basename(os.path.dirname(path))
        print(f"[INFO] Running 5 tests for: {apk_name}")

        for run_id in range(1, 6):
            print(f"[INFO] Run {run_id}/5 for {apk_name}")
            process_pickle(path)
            archive_log(apk_name,run_id)


    end = datetime.now()
    print(f"\n✅ All pickle tests completed successfully.")
    print(f"⏱️ Total runtime: {end - start}")

if __name__ == "__main__":
    main()
