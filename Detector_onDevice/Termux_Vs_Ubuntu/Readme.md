# Page & RAM Logger Benchmark + Analysis (Android Termux + Ubuntu Case Study)

This project benchmarks and analyzes the relationship between **low-level memory page operations** and **observed RAM usage** on an Android device.  

The study is **application-specific**:  
- It focuses on **Termux**, a Linux terminal emulator for Android.  
- It benchmarks the **launch of Termux** and the **startup of Ubuntu inside Termux (via proot-distro)**.  

By observing these controlled workloads, we compare the kernel’s reported **page allocations/frees** against real **RAM usage changes**, and quantify the **discrepancy** between the two.

---

## 📌 Why This Project?

- **Motivation:** Android’s memory management involves **page-level bookkeeping** (alloc/free) that doesn’t always match directly with user-visible **RAM usage**.  
- **Goal:** Measure and analyze how **page allocations/freeing** correlate with **actual RAM usage**, specifically during a **heavy process startup** (Termux + Ubuntu).  
- **Use Case:** Useful for OS research, performance tuning, and understanding overhead when running **Linux distributions inside Termux**.

---

## 📌 Part 1: Data Collection (Logger)

### What it Logs
1. **Page statistics** from `/proc/vmstat`:
   - `pgalloc_normal`: Number of normal pages allocated by the kernel.
   - `pgfree`: Number of pages freed back to the kernel.
2. **RAM statistics** from `/proc/meminfo`:
   - `MemTotal (MB)`: Total physical memory available on the device.
   - `MemAvailable (MB)`: Estimated free memory available to applications.
3. **System Events**:
   - Termux launch  
   - Ubuntu launch inside Termux  
   - Termux force-stop  

### Logging Mechanism
- A background **thread** continuously logs every 0.1 seconds.
- Each experiment is executed in multiple **rounds** for statistical reliability.
- CSV logs contain both **raw metrics** and **event markers**.

### Example Log (Raw)
| Round | Timestamp | pgalloc_normal | pgfree | MemAvailable (MB) | MemTotal (MB) | Event            |
|-------|-----------|----------------|--------|-------------------|---------------|------------------|
| 1     | 12:00:01  | 1234567        | 987654 | 2048              | 6144          |                  |
| 1     | 12:00:05  |                |        |                   |               | Termux Started   |
| 1     | 12:00:15  |                |        |                   |               | Ubuntu Started   |
| 1     | 12:00:25  |                |        |                   |               | Termux Stopped   |

---

## 📌 Part 2: Data Processing (Derived Metrics)

Once raw logs are collected, we enhance them with **derived metrics** using Pandas:

```python
import pandas as pd

# Load cleaned log
df = pd.read_csv("page_log_clean.csv")

# 1. RAM usage
df["MemUsed (MB)"] = df["MemTotal (MB)"] - df["MemAvailable (MB)"]

# 2. Page allocation/free deltas (between consecutive samples)
df["Total Pages Allocated"] = df["pgalloc_normal"].diff().fillna(0).astype(int)
df["Total Pages Freed"] = df["pgfree"].diff().fillna(0).astype(int)

# 3. Convert pages to MB (1 page = 4 KB = 0.00390625 MB)
df["Size of Pages Allocated (MB)"] = df["Total Pages Allocated"] * 4 / 1024
df["Size of Pages Freed (MB)"] = df["Total Pages Freed"] * 4 / 1024

# 4. RAM perspective of memory change
df["MemUsed Change (MB)"] = df["MemUsed (MB)"].diff().fillna(0)

# 5. Page perspective of memory change
df["Pages Memory Change (MB)"] = (df["Total Pages Allocated"] - df["Total Pages Freed"]) * 4 / 1024

# 6. Difference between RAM-based and Page-based views
df["Diff (MB)"] = df["MemUsed Change (MB)"] - df["Pages Memory Change (MB)"]

# Save results
df.to_csv("page_log_with_metrics.csv", index=False)
print("✅ Metrics calculated and saved in page_log_with_metrics.csv")
