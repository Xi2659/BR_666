import os
import subprocess
import csv
import time
import shutil
import psutil
import threading
from datetime import datetime

LOG_DIR = "apk_logs"
ARCHIVE_DIR = os.path.join(LOG_DIR, "final55")
output_csv_file = "final_55_apk_results.csv"

# ======================================================= #
# New monitoring functions from phone code
def get_apk_name(pid):
    try:
        cmdline = psutil.Process(pid).cmdline()
        if len(cmdline) >= 2:
            for arg in cmdline:
                if '.apk' in arg:
                    return os.path.basename(arg).replace('.apk', '')     
        return f"unknown_{pid}"
    except Exception:
        return f"unknown_{pid}"

def log_top_data(child_pid, monitor_pid, apk_name):
    log_file_path = os.path.join(LOG_DIR, f"{apk_name}.log")
    marker_path = os.path.join(LOG_DIR, f".pid_{child_pid}")

    if os.path.exists(marker_path):
        return

    with open(marker_path, 'w') as f:
        f.write("logging")

    with open(log_file_path, 'w') as f:
        f.write("Timestamp,CPU(%),MEM(%)\n")

    def monitor():
        while psutil.pid_exists(child_pid):
            try:
                p = psutil.Process(child_pid)
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                
                # Get CPU and memory usage
                cpu_percent = p.cpu_percent(interval=0.5)
                mem_percent = p.memory_percent()
                
                with open(log_file_path, 'a') as f:
                    f.write(f"{timestamp},{cpu_percent},{mem_percent}\n")

            except Exception as e:
                print(f"Error monitoring PID {child_pid}: {e}")
            
            time.sleep(0.1)

        os.remove(marker_path)

    threading.Thread(target=monitor, daemon=True).start()

def monitor_process(process):
    """Monitor a subprocess and log its resource usage"""
    apk_name = get_apk_name(process.pid)
    log_top_data(process.pid, os.getpid(), apk_name)
    return apk_name

# ======================================================= #
def initialize_csv():
    header = [
        "APK Name", "Decompilation Time (s)", "Feature Extraction Time (s)", "Featurn Saving time (s)", "Total Time (s)",
        "Decompilation Memory (MB)", "Feature Extraction Memory (MB)", "Feature Saving MemTempory (MB)",
        "Decompilation erature (c)", "Feature Extraction Temperature (c)", "Feature Saving Temperature (c)",
        "Decompilation energy (j)", "Feature Extraction energy (j)", "Feature Saving energy (j)",
        "Decompilation disk usage (MB)", "Feature Extraction disk usage (MB)", "Feature Saving disk usage (MB)",
    ]
    with open(output_csv_file, "w", newline="") as csvfile:  
        writer = csv.writer(csvfile)
        writer.writerow(header)

def archive_log(apk_name: str):
    """Move the log file to an archive location after the process ends."""
    logfile = os.path.join(LOG_DIR, f"{apk_name}.log")
    
    if os.path.exists(logfile):  # Ensure log file exists before moving
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        archive_file = os.path.join(ARCHIVE_DIR, f"{apk_name}_{timestamp}.log")
        shutil.move(logfile, archive_file)
        print(f"Log file archived: {archive_file}")

def process_apk(apk, destination_folder):
    """Process a single APK with monitoring"""
    start_time = time.time()
    
    # Start the process
    process = subprocess.Popen(
        ["python3", "apktoimage.py", apk, destination_folder],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    
    # Start monitoring
    apk_name = monitor_process(process)
    
    # Wait for process to complete
    process.wait()
    
    end_time = time.time()
    elapsed = end_time - start_time
    
    # Log metrics
    print(f"Processed {apk} in {elapsed:.2f} seconds")
    return apk_name

# ======================================================= #
def main():
    # Create necessary directories
    os.makedirs(LOG_DIR, exist_ok=True)
    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    
    apk_folder = os.getcwd()  # Get current directory
    destination_folder = os.path.join(apk_folder, "results/final_55")
    os.makedirs(destination_folder, exist_ok=True)
    
    initialize_csv()
    
    for i in range(5):
        for apk in os.listdir(apk_folder):
            if apk.endswith(".apk"):
                print(f"🔹 Processing: {apk}")
                apk_name = process_apk(apk, destination_folder)
                archive_log(apk_name)

if __name__ == "__main__":
    main()