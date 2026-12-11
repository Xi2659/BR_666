import os
import shutil
import csv
import time
import subprocess
import threading
import psutil
from datetime import datetime
import pandas as pd
import glob

cur_type = "class"

# Configurable Paths
LOG_DIR = "apk_logs"
ARCHIVE_DIR = os.path.join(LOG_DIR, f"feat{cur_type}")
SOURCE_FOLDER = f"../final_150/{cur_type}_based"  # Phone folder
DESTINATION_FOLDER = f"feat{cur_type}"  # Result folder
PYTHON_SCRIPT = "FeatureExtraction.py"

output_csv_file = f"{cur_type}_apk_results.csv"

#cpu_cmd = ["python3", "cpu_dets.py"]
#subprocess.run(cpu_cmd)

def initialize_csv():
    if not os.path.exists(output_csv_file):
        header = [
            "APK Name", "Decompilation Time (s)", "Call Graph Extraction Time (s)", "Save time (s)", "Total Time (s)",
            "Decompilation Memory (MB)", "Call Graph Extraction Memory (MB)", "Save Memory (MB)",
            "Decompilation Temperature (c)", "Call Graph Extraction Temperature (c)", "Save Temperature (c)",
            "Decompilation Battery (%)", "Call Graph Extraction Battery (%)", "Save Battery (%)",
            "Decompilation energy (j)", "Call Graph Extraction energy (j)", "Save energy (j)",
            "Decompilation disk usage (MB)", "Call Graph Extraction disk usage (MB)", "Save disk usage (MB)",
        ]
        with open(output_csv_file, "w", newline="") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(header)

def prepare_environment():
    os.makedirs(SOURCE_FOLDER, exist_ok=True)
    os.makedirs(DESTINATION_FOLDER, exist_ok=True)
    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)

def run_callgraph_extraction(run_number):
    csv_apk_order = pd.read_csv(f'../final_150/{cur_type}_based_sorted.csv')
    cg_dir = f"cg{cur_type}/benign"
    ordered_apk_names = csv_apk_order.iloc[:, 0].tolist()
    
    ordered_apk_filenames = [name for name in ordered_apk_names]
    apks_in_dir = {os.path.basename(apk).split(".")[0]: apk for apk in glob.glob(f"{cg_dir.rstrip('/')}/*.gexf")}

    apks = [apks_in_dir[apk_name] for apk_name in ordered_apk_filenames if apk_name in apks_in_dir]
    print(f"Found {len(apks)} APK files to process in CSV-specified order.")
    
    for apk_path in apks:
    
        cmd = ["python3", PYTHON_SCRIPT, "-a", os.path.basename(apk_path).split(".")[0], "-o", DESTINATION_FOLDER, "-d", f"cg{cur_type}", "-c", "degree"]
        print(f" Run {run_number}: Starting call graph extraction for {apk_path}...")
        subprocess.run(cmd, check=True)
    print(f" Run {run_number}: Finished.")

def archive_logs(apks, run_number):
    for apk in apks:
        apk_name = apk.replace(".apk", "")
        log_path = os.path.join(LOG_DIR, f"{apk_name}.log")
        if os.path.exists(log_path):
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            archive_name = f"{apk_name}_run{run_number}_{timestamp}.log"
            shutil.move(log_path, os.path.join(ARCHIVE_DIR, archive_name))
            print(f" Archived log: {archive_name}")

def clean_up():
    for f in os.scandir(DESTINATION_FOLDER):
        if f.is_file():
            os.remove(f.path)
    print("🧹 Cleaned up temp and result folders for next run.")
    
LOG_DIR = "apk_logs"
os.makedirs(LOG_DIR, exist_ok=True)

# Get APK name from a command line
def get_apk_name(pid):
    try:
        cmdline = psutil.Process(pid).cmdline()
        print(f"command line of child process {cmdline}")
        if len(cmdline) >= 4:
            apk_path = cmdline[3]
            base_name = os.path.basename(apk_path)
            return base_name.replace(".apk", "")
        return f"unknown_{pid}"
    except Exception:
        return f"unknown_{pid}"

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

                # Run top for the specific PIDs
                #top_output = subprocess.check_output(['top', '-b', '-n', '1', '-p', pid_list], text=True)
                #lines = top_output.strip().split('\n')[5:]  # Skip top header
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

        apks = [f for f in os.listdir(SOURCE_FOLDER) if f.endswith(".apk")]
        if not apks:
            print(" No APKs found to process.")
            return

        for i in range(start_idx, 6):  # 5 runs
            with open("progress.txt", "w") as f:
               f.write(str(i))
            print(f"\n================ RUN {i}/5 ================\n")
            run_callgraph_extraction(i)
            archive_logs(apks, i)
            if i < 5: clean_up()
            
        end = datetime.now()
        os.remove("progress.txt")

        print("\n All 5 runs complete.")
        print("Running time:")
        print(end-start)

if __name__ == "__main__":
    main()
