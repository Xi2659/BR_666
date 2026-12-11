import csv
import json
import os
import pickle as pkl
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime

import pandas as pd
import psutil

OUTPUT_DIR = "./output"
RESULTS_DIR = "./results"
NUM_RUNS = 5
LOG_DIR = "apk_logs"
ARCHIVE_DIR = os.path.join(LOG_DIR, "archive")
SOURCE_FOLDER = "../final_55"  # Folder containing APKs
WORKING_FOLDER = "./"  # Temporary working folder
output_csv_file = "master_runner.csv"

def initialize_csv():
    header = [
        "APK Name", "Decompilation Time (s)", "Feature Extraction Time (s)",
        "Decompilation Memory (MB)", "Feature Extraction Memory (MB)",
        "Decompilation Temperature (c)", "Feature Extraction Temperature (c)",
        "Decompilation Battery (%)", "Feature Extraction Battery (%)",
        "Decompilation Energy (J)", "Feature Extraction Energy (J)",
        "Decompilation disk usage (Bytes)", "Feature Extraction disk usage (Bytes)","OBFUSCATED"
    ]
    with open(output_csv_file, "w", newline="") as csvfile:  
        writer = csv.writer(csvfile)
        writer.writerow(header)

def archive_log(apk_name: str, run: int):
    """Archive log file with run number and timestamp"""
    logfile = os.path.join(LOG_DIR, f"{apk_name}.log")
    if os.path.exists(logfile):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        archive_file = os.path.join(ARCHIVE_DIR, f"{apk_name}_run{run}_{timestamp}.log")
        os.makedirs(ARCHIVE_DIR, exist_ok=True)
        shutil.move(logfile, archive_file)

def clear_directory(path):
    """Clear directory contents"""
    if os.path.exists(path):
        shutil.rmtree(path)
    os.makedirs(path, exist_ok=True)

def process_apk(apk_name: str, run: int):
    """Process single APK and collect metrics"""
    apk_path = os.path.join(SOURCE_FOLDER, apk_name)
    working_path = os.path.join(WORKING_FOLDER, apk_name)
    
    # Copy APK to working directory
    shutil.copy2(apk_path, working_path)
    
    try:
        # Start runner.py for this APK
        print(f"Runner_PY_Run_Run_Run")
        process = subprocess.Popen(
            ["python3", "phone_runner_v1.py", str(run), apk_name],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True
        )
        
        for line in process.stdout:
            print("RUNNER", line.strip())
        # Monitor CPU in background
        
    finally:
        # Clean up
        if os.path.exists(working_path):
            os.remove(working_path)

def get_apk_name(pid):
    # try:
    cmdline = psutil.Process(pid).cmdline()
    print(f"command line of child process {cmdline}")
    # if len(cmdline) >= 4:
    print(cmdline)

    if len(cmdline) == 1:
        cmdline = cmdline[0].split("\x00")
    print(f"command line of child process {cmdline}")


    apk_path = cmdline[3]
    base_name = os.path.basename(apk_path)
    return base_name.replace(".apk", "")
    # return f"unknown_{pid}"
    # except Exception:
        # return f"unknown_{pid}"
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
                p = psutil.Process(child_pid)
                all_descendants = [p.pid] + [desc.pid for desc in p.children(recursive=True)]
                
                all_descendants = [pid for pid in all_descendants if pid != monitor_pid]
                print(f"All Decendants: {all_descendants}")
                if not all_descendants:
                    break

                pid_list = ','.join(map(str, all_descendants))

                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]  # Millisecond precision

                # Run top for the specific PIDs
                # top_output = subprocess.check_output(['top', '-b', '-n', '1', '-p', pid_list], text=True)
                # lines = top_output.strip().split('\n')[5:]  # Skip top header
                lines = [f"{p.cpu_percent(interval=0.5)},{p.memory_percent()}"]
                print(f"Top line found: {lines}")
                print(log_file_path)
                with open(log_file_path, 'a') as f:
                    for line in lines:
                        f.write(f"{timestamp} {line}\n")

            except psutil.NoSuchProcess:
                # the process (or one of its children) died before we could sample
                break
            except Exception as e:
                # catch anything else you didn’t expect and stop monitoring
                print(f"Error monitoring PID {child_pid}: {e}")
                break

        os.remove(marker_path)

    threading.Thread(target=monitor, daemon=True).start()

def monitor_children(parent_pid):
    print(f"Monitoring children of PID {parent_pid}")
    monitor_pid = os.getpid()
    monitored_pids = set()

    while psutil.pid_exists(parent_pid):
        # try:
        parent = psutil.Process(parent_pid)
        children = parent.children(recursive=False)
        for child in children:
            if child.pid != monitor_pid and child.pid not in monitored_pids:
                print(f"Detected child PID {child.pid}")
                log_top_data(child.pid, monitor_pid)
                monitored_pids.add(child.pid)
        # except Exception as e:
            # print(f"Error monitoring parent PID {parent_pid}: {e}")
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

def main():
    pid = os.fork()
    if pid == 0:
        print(f"Child pid is {os.getpid()}")
        launch_monitor()
        os._exit(0)
    else:
        initialize_csv()
        clear_directory(OUTPUT_DIR)
        clear_directory(RESULTS_DIR)
        os.makedirs(ARCHIVE_DIR, exist_ok=True)
        
        # apk_files = [f for f in os.listdir(SOURCE_FOLDER) if f.endswith(".apk")]
        # print(f"Found {len(apk_files)} APKs to process")
        df = pd.read_csv(output_csv_file)

        csv_path = os.path.join(WORKING_FOLDER, "../class_based_sorted.csv")
        with open(csv_path, newline='') as csvfile:
            reader = csv.reader(csvfile)
            next(reader)  # skip header
            ordered_apks = [row[0].strip() + ".apk" for row in reader if row]

        # 2️⃣ Filter to those that actually still need processing (<5 runs) and exist on disk:
        apk_files_to_process = [
            apk for apk in ordered_apks
            if os.path.exists(os.path.join(SOURCE_FOLDER, apk))
            and df[df["APK Name"] == apk].shape[0] < 5
        ]
        # print(f"Total APKs to process: {len(apk_files_to_process)}")
        print(f"Total APKs to process: {len(apk_files_to_process)}\n")

        for run in range(1, NUM_RUNS + 1):
            print(f"\n=== Run {run}/{NUM_RUNS} ===")
            
            for apk in apk_files_to_process:
                print(f"\nProcessing {apk} (Run {run})...")
                apk_basename = os.path.splitext(apk)[0]
                
                try:
                    avg_cpu, max_cpu = process_apk(apk, run)
                
                    print(f"✅ Completed {apk} (Run {run})")
                    
                except Exception as e:
                    print(f"❌ Failed to process {apk}: {str(e)}")
                
                finally:
                    archive_log(apk_basename, run)
                    if os.path.exists("temp_metrics.csv"):
                        os.remove("temp_metrics.csv")
            
            results_dir = "results"
            if run == 1:
                # Archive only results of Run 1
                archive_root = "archive"
                run_archive = os.path.join(archive_root, "run_1")
                os.makedirs(run_archive, exist_ok=True)

                if os.path.exists(results_dir):
                    for item in os.listdir(results_dir):
                        src = os.path.join(results_dir, item)
                        dst = os.path.join(run_archive, item)
                        shutil.move(src, dst)

                print(f"📦 Archived results of Run 1 → {run_archive}")
            else:
                # For all other rounds, simply delete results (no archive)
                if os.path.exists(results_dir):
                    for item in os.listdir(results_dir):
                        path = os.path.join(results_dir, item)
                        if os.path.isfile(path):
                            os.remove(path)
                        else:
                            shutil.rmtree(path)

                print(f"🧹 Cleared results folder for Run {run} (no archive)")

if __name__ == "__main__":
    main()

