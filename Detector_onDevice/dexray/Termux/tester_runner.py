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
ARCHIVE_DIR = os.path.join(LOG_DIR, f"imgtest{cur_type}")
SOURCE_FOLDER = f"/root/dexray_final/results/reserve/"  # Source APK folder for images
DESTINATION_FOLDER = f"img{cur_type}/results"     # For image output
PYTHON_SCRIPT = "classify.py"                    # Image processing script
MODEL_PATH = "/root/dexray_final/model3/"                      # Model file
output_csv_file = f"{cur_type}_image_test_results.csv"

def initialize_csv():
    if not os.path.exists(output_csv_file):
        header = [
            "APK Name", "Decompilation Time (s)", "Image Processing Time (s)", "Classification Time (s)", "Total Time (s)",
            "Decompilation Memory (MB)", "Image Processing Memory (MB)", "Classification Memory (MB)",
            "Decompilation Temperature (c)", "Image Processing Temperature (c)", "Classification Temperature (c)",
            "Decompilation Battery (%)", "Image Processing Battery (%)", "Classification Battery (%)",
            "Decompilation energy (j)", "Image Processing energy (j)", "Classification energy (j)",
            "Decompilation disk usage (MB)", "Image Processing disk usage (MB)", "Classification disk usage (MB)",
        ]
        with open(output_csv_file, "w", newline="") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(header)

def prepare_environment():
    os.makedirs(SOURCE_FOLDER, exist_ok=True)
    os.makedirs(DESTINATION_FOLDER, exist_ok=True)
    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)

def run_image_processing(image_file,run_number):
    apk_name = image_file.replace(".apk.png", "")
    image_path = os.path.join(SOURCE_FOLDER, image_file)
    
    cmd = [
        "python3", PYTHON_SCRIPT,
        "-m", MODEL_PATH,
        "-i", image_path,
        "-o", os.path.join(DESTINATION_FOLDER, f"{apk_name}_results.txt")
    ]
    
    print(f"Run {run_number}: Processing image {image_file}...")
    try:
        subprocess.run(cmd, check=True)
        print(f"Successfully processed {image_file}")
    except subprocess.CalledProcessError as e:
        print(f"Failed to process {image_file}: {e}")

def archive_logs(image_file, run_number):
    apk_name = image_file.replace(".apk.png", "")
    log_path = os.path.join(LOG_DIR, f"{apk_name}.log")
    if os.path.exists(log_path):
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        archive_name = f"{apk_name}_run{run_number}_{timestamp}.log"
        shutil.move(log_path, os.path.join(ARCHIVE_DIR, archive_name))
        print(f"Archived log: {archive_name}")

def clean_up():
    for f in os.scandir(DESTINATION_FOLDER):
        if f.is_file() and not f.name.endswith(".png"):
            os.remove(f.path)
    print("🧹 Cleaned up temp files for next run.")

# Monitoring functions (same as original)
def get_apk_name(pid):
    try:
        cmdline = psutil.Process(pid).cmdline()
        print(f"Full command line: {cmdline}")  # Debugging
        
        # Find the -i parameter (image path)
        try:
            image_path_index = cmdline.index("-i") + 1
            if image_path_index < len(cmdline):
                image_path = cmdline[image_path_index]
                # Extract base name and remove both .apk.png
                base_name = os.path.basename(image_path)
                apk_name = base_name.replace(".apk.png", "")
                return apk_name
        except ValueError:
            pass
            
        # Fallback if -i not found
        if len(cmdline) >= 6:  # Try to get from position if -i not found
            image_path = cmdline[5]
            base_name = os.path.basename(image_path)
            return base_name.replace(".apk.png", "")
            
        return f"unknown_{pid}"
    except Exception as e:
        print(f"Error getting APK name: {e}")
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
    monitor_pid = os.getpid()
    monitored_pids = set()
    while psutil.pid_exists(parent_pid):
        try:
            parent = psutil.Process(parent_pid)
            for child in parent.children(recursive=False):
                if child.pid != monitor_pid and child.pid not in monitored_pids:
                    log_top_data(child.pid, monitor_pid)
                    monitored_pids.add(child.pid)
        except Exception as e:
            print(f"Error monitoring parent PID {parent_pid}: {e}")
        time.sleep(0.1)

def launch_monitor():
    while True:
        parent_procs = os.getppid()
        if parent_procs:
            monitor_children(parent_procs)
            break
        time.sleep(0.1)

def main():
    # Fork for monitoring
    pid = os.fork()
    if pid == 0:
        launch_monitor()
        os._exit(0)
    else:
        initialize_csv()
        prepare_environment()
        
        start = datetime.now()
        start_idx = 1
        
        if os.path.exists("progress.txt"):
            start_idx = int(open("progress.txt").read().strip())

        image_files = [f for f in os.listdir(SOURCE_FOLDER) if f.endswith(".png")]
        if not image_files:
            print("No image files found to process.")
            return

        for i in range(start_idx, 6):
            image_files = [f for f in os.listdir(SOURCE_FOLDER) if f.endswith(".apk.png")]
            print(f"Found {len(image_files)} image files to process.")
    
            for image_file in image_files:# 5 runs
                with open("progress.txt", "w") as f:
                    f.write(str(i))
                print(f"\n================ RUN {i}/5 ================\n")
                run_image_processing(image_file,i)
                archive_logs(image_file, i)
            if i < 5: clean_up()
            
        end = datetime.now()
        if os.path.exists("progress.txt"):
            os.remove("progress.txt")

        print("\nAll 5 runs complete.")
        print(f"Total running time: {end-start}")

if __name__ == "__main__":
    main()
