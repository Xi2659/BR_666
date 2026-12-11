import csv
import subprocess
import threading
import time
from datetime import datetime


def adb(cmd):
    return subprocess.check_output(["adb", "shell"] + cmd, text=True)


def get_page_stats():
    """Return (pgalloc_normal, pgfree) cumulative counts"""
    output = adb(["cat", "/proc/vmstat"])
    pgalloc, pgfree = 0, 0
    for line in output.splitlines():
        if line.startswith("pgalloc_normal"):
            pgalloc = int(line.split()[1])
        elif line.startswith("pgfree"):
            pgfree = int(line.split()[1])
    return pgalloc, pgfree


def get_ram_stats():
    """Return (MemAvailable_MB, MemTotal_MB)"""
    output = adb(["cat", "/proc/meminfo"])
    total, avail = 0, 0
    for line in output.splitlines():
        if line.startswith("MemTotal:"):
            total = int(line.split()[1]) // 1024
        elif line.startswith("MemAvailable:"):
            avail = int(line.split()[1]) // 1024
    return avail, total


def page_logger(writer, stop_event, round_no):
    """Continuously log cumulative page alloc/free counts + RAM every 1s until stop_event is set"""
    while not stop_event.is_set():
        alloc, free = get_page_stats()
        avail, total = get_ram_stats()

        timestamp = datetime.now().strftime("%H:%M:%S")
        writer.writerow([round_no, timestamp, alloc, free, avail, total, ""])
        # print(f"[Round {round_no}] Pages: Alloc={alloc}  Free={free} | RAM: Avail={avail}MB Total={total}MB")

        time.sleep(0.1)  # log every second


def run_benchmark(rounds=5, outfile="page_ram_log.csv"):
    with open(outfile, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        # CSV header
        writer.writerow(["Round", "Timestamp", "pgalloc_normal", "pgfree", "MemAvailable (MB)", "MemTotal (MB)", "Event"])

        for i in range(rounds):
            print(f"\n🔄 Running Round {i+1}/{rounds}...")

            # Start page+RAM logger in background
            stop_event = threading.Event()
            t = threading.Thread(target=page_logger, args=(writer, stop_event, i+1))
            t.start()

            try:
                time.sleep(5)
                adb(["am", "start", "-n", "com.termux/.app.TermuxActivity"])
                writer.writerow([i+1, datetime.now().strftime("%H:%M:%S"), "", "", "", "", "Termux Started"])
                time.sleep(10)

                adb(["input", "text", "proot-distro\\ login\\ ubuntu"])
                adb(["input", "keyevent", "66"])
                writer.writerow([i+1, datetime.now().strftime("%H:%M:%S"), "", "", "", "", "Ubuntu Started"])
                time.sleep(10)

                adb(["am", "force-stop", "com.termux"])
                writer.writerow([i+1, datetime.now().strftime("%H:%M:%S"), "", "", "", "", "Termux Stopped"])
                time.sleep(5)

            finally:
                stop_event.set()
                t.join()

    print(f"\n✅ Benchmark finished. Data saved in {outfile}")


# 🔹 Call the main function
if __name__ == "__main__":
    run_benchmark(rounds=100, outfile="6GB_FINAL_WBG.csv")
