import os
import shutil
import csv
import time
import subprocess
import datetime
import psutil
import threading
from datetime import datetime

LOG_DIR = "apk_logs"
final_type = "final_55"
ARCHIVE_DIR = os.path.join(LOG_DIR, "final55")
SOURCE_FOLDER = f"/root/{final_type}"
WORKING_FOLDER = "./"
DESTINATION_FOLDER = f"./results/{final_type}"
SAVING_FOLDER=f"./results/"
PYTHON_SCRIPT = "./apktoimage.py"
output_csv_file = f"{final_type}_apk_results.csv"

# ======================================================= #
def initialize_csv():
    header = [
        "APK Name", "Decompilation Time (s)", "Feature Extraction Time (s)", "Data gen time (s)", "Total Time (s)",
        "Decompilation Memory (MB)", "Feature Extraction Memory (MB)", "Data gen Memory (MB)",
        "Decompilation Temperature (c)", "Feature Extraction Temperature (c)", "Data gen Temperature (c)",
        "Decompilation Battery (%)", "Feature Extraction Battery (%)", "Data gen Battery (%)",
        "Decompilation energy (j)", "Feature Extraction energy (j)", "Data gen energy (j)",
        "Decompilation disk usage (MB)", "Feature Extraction disk usage (MB)", "Data gen disk usage (MB)",
    ]
    with open(output_csv_file, "w", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(header)

# =========================================================== #
def prepare_env():
    os.makedirs(WORKING_FOLDER, exist_ok=True)
    os.makedirs(DESTINATION_FOLDER, exist_ok=True)
    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)

# =========================================================== #
def already_processed(apk_name):
    expected_output_path = os.path.join(DESTINATION_FOLDER, apk_name.replace(".apk", ".png"))
    return os.path.exists(expected_output_path)

# =========================================================== #
def process_apk(apk_name, run):
    try:
        if already_processed(apk_name):
            print(f"⏩ Skipping {apk_name}, already processed.")
            return

        apk_src = os.path.join(SOURCE_FOLDER, apk_name)
        apk_dest = os.path.join(WORKING_FOLDER, apk_name)
        shutil.copy2(apk_src, apk_dest)

        output_path = DESTINATION_FOLDER
        cmd = ["python3", PYTHON_SCRIPT, apk_name, output_path]
        subprocess.run(cmd, check=True)

        os.remove(apk_dest)
        for f in os.scandir(output_path):
            if run == 1:
                reserve_folder = os.path.join(SAVING_FOLDER, "reserve")
                os.makedirs(reserve_folder, exist_ok=True)
                for f in os.scandir(output_path):
                    if f.is_file() and f.name.endswith('.png'):
                        shutil.copy2(f.path, os.path.join(reserve_folder, f.name))
                
            if f.is_file():
                os.remove(f.path)
        print(f"✅ Processed: {apk_name}")
    except Exception as e:
        print(f"❌ Error processing {apk_name}: {e}")

# =========================================================== #
def archive_log(apk_name: str, run_nm):
    logfile = os.path.join(LOG_DIR, f"{apk_name}.log")
    if os.path.exists(logfile):
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        archive_file = os.path.join(ARCHIVE_DIR, f"{apk_name}_run{run_nm}_{timestamp}.log")
        shutil.move(logfile, archive_file)
        print(f"📁 Log file archived: {archive_file}")

# =========================================================== #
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

# =========================================================== #
def main():
    pid = os.fork()
    if pid == 0:
        launch_monitor()
        os._exit(0)
    else:
        initialize_csv()
        prepare_env()
        start = datetime.now()

        apk_files = [f for f in os.listdir(SOURCE_FOLDER) if f.lower().endswith(".apk")]
        apk_files = [apk for apk in apk_files if not already_processed(apk)]
        print(f"Total APKs to process: {len(apk_files)}")
    
        for i in range(1, 6):
            print(f"\n========== RUN {i}/5 ==========\n")
            for apk in apk_files:
                apk_name = apk.rsplit(".apk", 1)[0]
                process_apk(apk,i)
                archive_log(apk_name,i)
                
        end = datetime.now()
        print("\n All 5 runs complete")
        print("Running Time:")
        print(end-start)
# =========================================================== #
if __name__ == "__main__":
    main()
