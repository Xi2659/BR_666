import os
import time
import csv
import threading
import psutil
import shutil
import subprocess
from datetime import datetime

# Configuration
NUM_RUNS = 5
LOG_DIR = "apk_logs"
RESULTS_DIR = "model_results"
TEMP_FEATURES_DIR = "temp_features"  # Temporary folder for current APK
ORIGINAL_FEATURES_DIR = "Features"   # Original folder with all APK features
ARCHIVE_DIR = os.path.join(LOG_DIR, "testing")
output_csv_file = "testing_apk_mamadroid.csv"

# Ensure directories exist
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(RESULTS_DIR, exist_ok=True)
os.makedirs(TEMP_FEATURES_DIR, exist_ok=True)
os.makedirs(os.path.join(TEMP_FEATURES_DIR, "Families"), exist_ok=True)
os.makedirs(os.path.join(TEMP_FEATURES_DIR, "Packages"), exist_ok=True)
os.makedirs(ARCHIVE_DIR, exist_ok=True)


def log_processed(apk_name, run):
    with open("result.csv", "a", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([apk_name, "OK", run])

def initialize_result_csv():
    if not os.path.exists("result.csv"):
        with open("result.csv", "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["apk_name", "result", "run"])

def get_apk_list_from_csv(csv_path):
    apk_list = []
    with open(csv_path, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            apk = row['md5_hash'].strip()
            apk_list.append(apk)
    return apk_list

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


# ========== CPU Monitoring Functions ========== #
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


# ========== Results Handling ========== #
def initialize_csv():
    if os.path.exists(output_csv_file): return
    """Initialize the results CSV file with CPU metrics"""
    header = [
        "APK Name",
        "Testing Time (s)",
        "Testing Memory (MB)",
        "Testing Temperature (c)",
        "Testing Battery (%)",
        "Testing Energy (j)",
        "Testing Disk Usage (MB)"
    ]
    
    with open(output_csv_file, "w", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(header)

def save_model_results(apk_name, results):
    """Save model results to individual files"""
    result_file = os.path.join(RESULTS_DIR, f"{apk_name}_results.txt")
    with open(result_file, "w") as f:
        f.write(f"APK Name: {results['apk_name']}\n")
        f.write(f"Family Prediction: {'Malware' if results['family_prediction'] == 1 else 'Benign'}\n")
        if results['family_probability']:
            f.write(f"Family Probabilities: [Benign: {results['family_probability'][0]:.4f}, Malware: {results['family_probability'][1]:.4f}]\n")
        f.write(f"Package Prediction: {'Malware' if results['package_prediction'] == 1 else 'Benign'}\n")
        if results['package_probability']:
            f.write(f"Package Probabilities: [Benign: {results['package_probability'][0]:.4f}, Malware: {results['package_probability'][1]:.4f}]\n")

def calculate_cpu_stats(log_file):
    """Calculate average and max CPU usage from log file"""
    cpu_values = []
    try:
        with open(log_file, "r") as f:
            next(f)  # Skip header
            for line in f:
                parts = line.strip().split(",")
                if len(parts) >= 2:
                    cpu_values.append(float(parts[1]))
        if cpu_values:
            return sum(cpu_values)/len(cpu_values), max(cpu_values)
    except:
        pass
    return 0, 0

def archive_log(apk_name: str, run_number: int):
    """Archive the log file after processing."""
    logfile = os.path.join(LOG_DIR, f"{apk_name}.log")
    if os.path.exists(logfile):
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        archive_file = os.path.join(ARCHIVE_DIR, f"{apk_name}_run{run_number}_{timestamp}.log")
        os.makedirs(ARCHIVE_DIR, exist_ok=True)
        shutil.move(logfile, archive_file)
        print(f"Log archived: {archive_file}")

# ========== Feature Management ========== #
def clear_temp_features():
    """Clear the temporary features directory"""
    for root, dirs, files in os.walk(TEMP_FEATURES_DIR):
        for f in files:
            os.unlink(os.path.join(root, f))
        for d in dirs:
            shutil.rmtree(os.path.join(root, d))
    
    os.makedirs(os.path.join(TEMP_FEATURES_DIR, "Families"), exist_ok=True)
    os.makedirs(os.path.join(TEMP_FEATURES_DIR, "Packages"), exist_ok=True)

def prepare_apk_features(apk_name):
    """Copy one APK's features to the temp directory"""
    clear_temp_features()
    
    # Copy family features
    src_family = os.path.join(ORIGINAL_FEATURES_DIR, "Families", f"{apk_name}.csv")
    dst_family = os.path.join(TEMP_FEATURES_DIR, "Families", f"{apk_name}.csv")
    if os.path.exists(src_family):
        print("I am familia")
        shutil.copy2(src_family, dst_family)
    
    # Copy package features
    src_package = os.path.join(ORIGINAL_FEATURES_DIR, "Packages", f"{apk_name}.csv")
    dst_package = os.path.join(TEMP_FEATURES_DIR, "Packages", f"{apk_name}.csv")
    if os.path.exists(src_package):
        print("I am packagia")
        shutil.copy2(src_package, dst_package)
    print("Successful Transfer of CSV")

def get_apk_list():
    """Get list of all APKs from the original features directory"""
    family_dir = os.path.join(ORIGINAL_FEATURES_DIR, "Families")
    return [os.path.splitext(f)[0] for f in os.listdir(family_dir) if f.endswith('.csv')]

# ========== Main Runner Function ========== #
def run_testing(features_dir, family_model_path, package_model_path):
    """Run testing for all APKs in the features directory"""

    initialize_csv()
    initialize_result_csv()
    apk_list = get_apk_list_from_csv("../class_based_sorted.csv")  # Ordered from CSV

    # Get resume point
    resume_run, resume_index = get_resume_point(apk_list, "result.csv")
    if resume_run > NUM_RUNS:
        print("✅ All runs completed.")
        return

    print(f"Resuming from run {resume_run}, APK index {resume_index}")


    for run in range(resume_run, NUM_RUNS + 1):
        print(f"\n🏁 Starting run {run}/{NUM_RUNS}")
        start_index = resume_index if run == resume_run else 0

        for apk_name in apk_list[start_index:]:
            print(f"\nStarting analysis for APK: {apk_name}")
            ff=os.path.join(ORIGINAL_FEATURES_DIR,"Families",f"{apk_name}.csv")
            if not os.path.exists(ff):
                  print(f"Missing Feature CSV {apk_name}")
                  continue
            prepare_apk_features(apk_name)

            try:
                cmd = [
                    "python", 
                    "mama_testing.py",
                    "-a", apk_name,
                    "-fd", TEMP_FEATURES_DIR,
                    "-fm", family_model_path,
                    "-pm", package_model_path
                ]

                start_time = time.perf_counter()
                result = subprocess.run(cmd)
                end_time = time.perf_counter()

                elapsed = end_time - start_time
                log_file = os.path.join(LOG_DIR, f"{apk_name}.log")
                avg_cpu, max_cpu = calculate_cpu_stats(log_file)

                archive_log(apk_name, run)
                log_processed(apk_name, run)
                print(f"✅ Completed {apk_name} - Run {run}")

            except subprocess.CalledProcessError as e:
                print(f"❌ Error during run {run} for {apk_name}: {e.stderr}")
            except KeyboardInterrupt:
                print("\n🛑 Interrupted! You can resume later.")
                return
            finally:
                clear_temp_features()

if __name__ == "__main__":
    # Set your paths here or get them from command line
    features_dir = "./Features"
    family_model_path = "./final_models/family_model.joblib"
    package_model_path = "./final_models/package_model.joblib"
    
    # Run testing for all APKs
    run_testing(features_dir, family_model_path, package_model_path)
