import os
import shutil
import csv
import time
import subprocess
import pandas as pd
import sys
from datetime import datetime
import psutil
import threading

LOG_DIR = "apk_logs_testing"
ARCHIVE_DIR = os.path.join(LOG_DIR)
SOURCE_FOLDER = "datafiles"  
WORKING_FOLDER = "./" 
DESTINATION_FOLDER = "datafiles"  
PYTHON_SCRIPT = "./testing.py"  

output_csv_file = "apk_results_testing.csv"
# #=================================================================================================

def initialize_csv():
    
    header = ["APK Name", "Testing Time (s)", "Testing Memory (MB)", "Testing Temperature (c)", "Testing Battery (%)", "Testing energy (j)"]

    with open(output_csv_file, "w", newline="") as csvfile:  
        writer = csv.writer(csvfile)
        writer.writerow(header)

def prepare_environment():
    os.makedirs(SOURCE_FOLDER, exist_ok=True)
    os.makedirs(DESTINATION_FOLDER, exist_ok=True)
    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)

#=================================================================================================
    
def get_apk_name(pid):
    # try:
    cmdline = psutil.Process(pid).cmdline()
    print(f"command line of child process {cmdline}")
    # if len(cmdline) >= 4:
    print(cmdline)
    apk_path = cmdline[2]
    base_name = os.path.basename(apk_path)
    return base_name.replace(".data", "")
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
            # try:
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


            # except Exception as e:
                # print(f"Error monitoring PID {child_pid}: {e}")
            #time.sleep(0.1)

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


#=================================================================================================

# def already_processed(apk_name):
#     """ Check if the result for this APK already exists in the output folder. """
#     expected_output_path = os.path.join(DESTINATION_FOLDER, apk_name.replace(".apk", ".png"))
#     return os.path.exists(expected_output_path)

def process_apk(apk_data_name):
    """ Copies the APK, runs the script, and deletes it after processing. """
    # try:
    # if already_processed(apk_name.upper()):
    #     print(f" Skipping {apk_name}, already processed.")
    #     return

    apk_src = os.path.join(SOURCE_FOLDER, apk_data_name)  
    apk_dest = os.path.join(WORKING_FOLDER, apk_data_name)  

    shutil.copy2(apk_src, apk_dest)

    output_path = os.path.join(DESTINATION_FOLDER)

    cmd = ["python3", PYTHON_SCRIPT, apk_data_name]
    subprocess.run(cmd, check=True)

    os.remove(apk_dest)
    print(f"Processed: {apk_data_name}")

        
def archive_log(apk_name: str):
    logfile = os.path.join(LOG_DIR, f"{apk_name}.log")
    
    if os.path.exists(logfile):  
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        archive_file = os.path.join(ARCHIVE_DIR, f"{apk_name}_{timestamp}.log")
        shutil.move(logfile, archive_file)
        print(f"Log file archived: {archive_file}")

def main():
    pid = os.fork()
    if pid == 0:
        print(f"Child pid is {os.getpid()}")
        launch_monitor()
        os._exit(0)
    else:
        initialize_csv()
        prepare_environment()
        start = datetime.now()

        start_idx = 1
        if os.path.exists("progress.txt"):
            start_idx = int(open("progress.txt").read().strip())

    apk_data_files = [f for f in os.listdir(SOURCE_FOLDER) if f.endswith(".data")]

    # apk_files = [apk for apk in apk_files if not already_processed(apk)]
    if not apk_data_files:
        print(" No APK data files found to process.")
        return

    print(f"Total APKs to process: {len(apk_data_files)}")

    # Processing APKs sequentially
    for apk in apk_data_files:
        apk_name = apk.rsplit(".data", 1)[0] 
        for i in range(1,6):
            process_apk(apk)
            archive_log(apk_name)
            #if i < 5: clean_up()
    
            end = datetime.now()
        #os.remove("progress.txt")

        print("\n All 5 runs complete.")
        print("Running time:")
        print(end-start)

if __name__ == "__main__":
    main()
