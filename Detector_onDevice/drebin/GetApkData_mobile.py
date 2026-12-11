import sys

import os
import time
import re

sys.path.append("Modules")
sys.path.append("androguard")

import CommonModules as CM
from CommonModules import logger
from androguard.misc import AnalyzeAPK
import BasicBlockAttrBuilder as BasicBlockAttrBuilder
import PScoutMapping as PScoutMapping
from xml.dom import minidom
import lxml 
import psutil, argparse, logging   
import csv
from datetime import datetime
import threading
import shutil
#========================================================================================================================================

output_csv_file = "apk_results.csv"
apk_folder = "../final_55"
feature_path="./datafiles/"


monitor_thread = None
stop_monitoring = threading.Event()
peak_temperature=0
sampling_interval = 0.1
measure_duration = 10  
baseline_time, baseline_energy_avg, baseline_energy_trap=0,0,0
peak_memory_usage = 0

timmings = {}
memory_usages = {}
temperatures={}
battery_drain={}
cpu_changes={}
disk_usages={}
energy_usages={}
processes={}
ram_usages={}


def log_phase(apk_name: str, message: str):
    """Log phase markers to the APK-specific log file with high-precision timestamp."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]  # Up to milliseconds
    print(apk_name)
    logfile = f"./apk_logs/{apk_name.split('.')[0]}.log"
    with open(logfile, "a") as f:
        f.write(f"{timestamp} [PHASE] {message}\n")

#========================================================================================================================================

def write_csv_row(apk_name):
    row = [
        apk_name,
        timmings.get("decompilation", 0),
        timmings.get("fe", 0),
        timmings.get("data_gen", 0),
        timmings.get("Total", 0),
        memory_usages.get("decompilation", 0),
        memory_usages.get("fe", 0),
        memory_usages.get("data_gen", 0),
        temperatures.get("decompilation", 0),
        temperatures.get("fe", 0),
        temperatures.get("data_gen", 0),
        battery_drain.get("decompilation", 0),
        battery_drain.get("fe", 0),
        battery_drain.get("data_gen", 0),
        energy_usages.get("decompilation", 0),
        energy_usages.get("fe", 0),
        energy_usages.get("data_gen", 0),
        disk_usages.get("decompilation", 0),
        disk_usages.get("fe", 0),
        disk_usages.get("data_gen", 0),
    ]
    with open(output_csv_file, "a", newline="") as csvfile:  
        writer = csv.writer(csvfile)
        writer.writerow(row)

def reset_metrics():
    """Clears all global dictionaries to reset data for a new APK."""
    timmings.clear()
    memory_usages.clear()
    temperatures.clear()
    battery_drain.clear()
    cpu_changes.clear()
    disk_usages.clear()
    energy_usages.clear()
    processes.clear()
    ram_usages.clear()

#========================================================================================================================================
voltage_path = "/sys/class/power_supply/battery/voltage_now"
current_path = "/sys/class/power_supply/battery/current_now"
temperature_path = "/sys/class/power_supply/battery/temp"
#========================================================================================================================================

def read_value(path):
    with open(path, "r") as f:
        return int(f.read().strip())

def get_disk_space():
    """Returns used and free space in bytes for the given path (default: root)"""
    total, used, free = shutil.disk_usage(feature_path)
    return used
    
def get_temperature():
    return read_value(temperature_path)/10

def measure_memory():
    return psutil.Process(os.getpid()).memory_info().rss / float(1024 * 1024)

def memory_monitor(interval=0.1):
    """Thread function that continuously monitors and records peak memory usage."""
    global peak_memory_usage, peak_temperature
    while not stop_monitoring.is_set():
        current_mem = measure_memory()
        current_temp=get_temperature()
        if current_mem > peak_memory_usage:
            peak_memory_usage = current_mem
        if current_temp > peak_temperature:
            peak_temperature = current_temp
        time.sleep(interval)
        
def get_power():
    voltage_u = read_value(voltage_path)
    current_u = read_value(current_path)
    voltage_V = voltage_u / 1e6 
    current_A = abs(current_u / 1e6)
    return voltage_V * current_A

def get_nominal_voltage(default_voltage=3.7):
    try:
        with open("/sys/class/power_supply/battery/constant_charge_voltage", "r") as f:
            voltage_u = int(f.read().strip())
        if voltage_u<0:
            voltage_u=3.7*1e6
        return voltage_u / 1e6
    except Exception:
        return default_voltage

def battery_drain_percentage(energy_consumed_joules):
    with open("/sys/class/power_supply/battery/charge_full", "r") as f:
        charge_full_uAh = int(f.read().strip())
    charge_full_Ah = abs(charge_full_uAh / 1e6)
    nominal_voltage = get_nominal_voltage()
    full_energy_Wh = charge_full_Ah * nominal_voltage
    full_energy_J = full_energy_Wh * 3600
    return (energy_consumed_joules / full_energy_J) * 100

def sample_power(samples, interval, stop_event, start_signal):
    """Wait for a start signal then continuously sample power until stop_event is set."""
    start_signal.wait() 
    while not stop_event.is_set():
        samples.append(get_power())
        time.sleep(interval)

def measure_energy(sampling_interval, measure_duration):
    samples = []
    stop_event = threading.Event()
    start_signal = threading.Event()
    sampler_thread = threading.Thread(target=sample_power, args=(samples, sampling_interval, stop_event, start_signal))
    sampler_thread.start()

    start_signal.set()
    start_time = time.perf_counter()
    time.sleep(measure_duration)
    end_time = time.perf_counter()

    stop_event.set()
    sampler_thread.join()

    time_elapsed = end_time - start_time

    average_power = sum(samples) / len(samples)
    energy_avg = average_power * time_elapsed

    effective_interval = time_elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval
    energy_trap = 0
    if len(samples) > 1:
        for i in range(len(samples) - 1):
            energy_trap += ((samples[i] + samples[i+1]) / 2) * effective_interval

    return time_elapsed, energy_avg, energy_trap

def start_metric(apk_name,step):
    global monitor_thread, stop_monitoring
    stop_monitoring.clear()
    monitor_thread = threading.Thread(target=memory_monitor, daemon=True)
    monitor_thread.start()
    samples = []
    temp_initial = get_temperature()
    memory_initial=measure_memory()
    disk_initial=get_disk_space()
    print("Initial temperature:", temp_initial)
    stop_event = threading.Event()
    start_signal = threading.Event()
    sampler_thread = threading.Thread(target=sample_power, args=(samples, sampling_interval, stop_event, start_signal))
    sampler_thread.start()
    start_signal.set()
    log_phase(apk_name, f"{step} started")
    return temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples
    
def stop_metric(cnt, apk_name, step, temp_initial, memory_initial,disk_initial,time_elapsed,stop_event,sampler_thread,samples,baseline_time, baseline_energy_trap):
    time.sleep(2)
    log_phase(apk_name, f"{step} ended")

    #=============================================

    global monitor_thread, peak_memory_usage, stop_monitoring
    stop_monitoring.set()
    if monitor_thread is not None:
        monitor_thread.join()
    stop_event.set()
    sampler_thread.join()

    average_power = sum(samples) / len(samples)
    energy_consumed_avg = average_power * time_elapsed

    effective_interval = time_elapsed / (len(samples) - 1) if len(samples) > 1 else sampling_interval
    energy_consumed_trap = 0
    if len(samples) > 1:
        for i in range(len(samples) - 1):
            energy_consumed_trap += ((samples[i] + samples[i+1]) / 2) * effective_interval

    net_energy_trap = energy_consumed_trap - (time_elapsed * baseline_energy_trap / baseline_time)

    #=============================================
    if cnt==1:
        timmings[step]=time_elapsed
        disk_usages[step]=get_disk_space()-disk_initial
        temperatures[step]=max(peak_temperature-temp_initial,0)
        memory_usages[step]=max((peak_memory_usage-memory_initial)/1024*1024,0)
        battery_drainage=battery_drain_percentage(net_energy_trap)
        battery_drain[step]=max(battery_drainage,0)
        energy_usages[step]= max(energy_consumed_avg,0)
    else: 
        timmings[step]+=time_elapsed
        disk_usages[step]=get_disk_space()-disk_initial
        temperatures[step]+=max(peak_temperature-temp_initial,0)
        memory_usages[step]= max(max((peak_memory_usage-memory_initial)/1024*1024,0),memory_usages[step])
        battery_drainage=battery_drain_percentage(net_energy_trap)
        battery_drain[step]+=max(battery_drainage,0)
        energy_usages[step]+= max(energy_consumed_avg,0)



#================================================================================================================================================



def parseargs():
    parser = argparse.ArgumentParser()
    parser.add_argument("-d", "--dir", help="The path to the APK files directory", type=str, required=True) 
    parser.add_argument("-cp", "--cpu", help="The number of CPUs to use, default value is the number of logical CPUs in the system", type=int, required=False, default= psutil.cpu_count())
    args = parser.parse_args()
    return args

def GetFromXML(ApkDirectoryPath, ApkFile,baseline_time,  baseline_energy_trap):
    '''
    Get requested permission etc. for an ApkFile from Manifest files.
    :param String ApkDirectoryPath
    :param String ApkFile
    :return RequestedPermissionSet
    :rtype Set([String])
    :return ActivitySet
    :rtype Set([String])
    :return ServiceSet
    :rtype Set([String])
    :return ContentProviderSet
    :rtype Set([String])
    :return BroadcastReceiverSet
    :rtype Set([String])
    :return HardwareComponentsSet
    :rtype Set([String])
    :return IntentFilterSet
    :rtype Set([String])
    '''
    ApkDirectoryPath = os.path.abspath(ApkDirectoryPath)
    ApkFileName = os.path.splitext(ApkFile)[0]

    RequestedPermissionSet = set()
    ActivitySet = set()
    ServiceSet = set()
    ContentProviderSet = set()
    BroadcastReceiverSet = set()
    HardwareComponentsSet = set()
    IntentFilterSet = set()
    try:
        #ApkFile = os.path.abspath(ApkFile)
        ApkFile=os.path.join(apk_folder,ApkFile)


#================================================================================================================================================

        temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric(ApkFileName,"decompilation")
        #time.sleep(2)
        start_time = time.time()

#================================================================================================================================================

        (a,  _,  _) = AnalyzeAPK(ApkFile)

#================================================================================================================================================

        time_elapsed=time.time() - start_time
        stop_metric(1,ApkFileName,"decompilation",temp_initial,memory_initial,disk_initial,time_elapsed,stop_event,sampler_thread,samples,baseline_time, baseline_energy_trap)

#================================================================================================================================================

        temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric(ApkFileName,"fe")
        #time.sleep(2)
        start_time = time.time()

#================================================================================================================================================
        f = open(os.path.splitext(ApkFile)[0] + ".xml", "w")
        f.write(lxml.etree.tostring( a.xml['AndroidManifest.xml'], pretty_print=True).decode() )
        f.close()
        print(os.path.splitext(ApkFile)[0] + ".xml")
    except Exception as e:
        print(e)
        logger.error(e)
        logger.error("Executing Androlyze on " + ApkFile + " to get AndroidManifest.xml Failed.")
        return
    try:
        f = open(os.path.splitext(ApkFile)[0] + ".xml", "r")
        Dom = minidom.parse(f)
        DomCollection = Dom.documentElement

        DomPermission = DomCollection.getElementsByTagName("uses-permission")
        for Permission in DomPermission:
            if Permission.hasAttribute("android:name"):
                RequestedPermissionSet.add(Permission.getAttribute("android:name"))

        DomActivity = DomCollection.getElementsByTagName("activity")
        for Activity in DomActivity:
            if Activity.hasAttribute("android:name"):
                ActivitySet.add(Activity.getAttribute("android:name"))

        DomService = DomCollection.getElementsByTagName("service")
        for Service in DomService:
            if Service.hasAttribute("android:name"):
                ServiceSet.add(Service.getAttribute("android:name"))

        DomContentProvider = DomCollection.getElementsByTagName("provider")
        for Provider in DomContentProvider:
            if Provider.hasAttribute("android:name"):
                ContentProviderSet.add(Provider.getAttribute("android:name"))

        DomBroadcastReceiver = DomCollection.getElementsByTagName("receiver")
        for Receiver in DomBroadcastReceiver:
            if Receiver.hasAttribute("android:name"):
                BroadcastReceiverSet.add(Receiver.getAttribute("android:name"))

        DomHardwareComponent = DomCollection.getElementsByTagName("uses-feature")
        for HardwareComponent in DomHardwareComponent:
            if HardwareComponent.hasAttribute("android:name"):
                HardwareComponentsSet.add(HardwareComponent.getAttribute("android:name"))

        DomIntentFilter = DomCollection.getElementsByTagName("intent-filter")
        DomIntentFilterAction = DomCollection.getElementsByTagName("action")
        for Action in DomIntentFilterAction:
            if Action.hasAttribute("android:name"):
                IntentFilterSet.add(Action.getAttribute("android:name"))


    except Exception as e:
        logger.error(e)
        logger.error("Cannot resolve " + "'s AndroidManifest.xml File!");
        return RequestedPermissionSet, ActivitySet, ServiceSet, ContentProviderSet, BroadcastReceiverSet, HardwareComponentsSet, IntentFilterSet
    finally:        
#================================================================================================================================================

        time_elapsed=time.time() - start_time
        stop_metric(1,ApkFileName,"fe",temp_initial,memory_initial,disk_initial,time_elapsed,stop_event,sampler_thread,samples,baseline_time, baseline_energy_trap)
       
#================================================================================================================================================

        f.close()
        return RequestedPermissionSet, ActivitySet, ServiceSet, ContentProviderSet, BroadcastReceiverSet, HardwareComponentsSet, IntentFilterSet

#================================================================================================================================================


def GetFromInstructions(ApkDirectoryPath, ApkFile, PMap, RequestedPermissionList,baseline_time,baseline_energy_trap):
    '''
    Get required permissions, used Apis and HTTP information for an ApkFile.
    Reloaded version of GetPermissions.

    :param String ApkDirectoryPath
    :param String ApkFile
    :param PScoutMapping.PScoutMapping PMap
    :param RequestedPermissionList List([String])
    :return UsedPermissions
    :rtype Set([String])
    :return RestrictedApiSet
    :rtype Set([String])
    :return SuspiciousApiSet
    :rtype Set([String])
    :return URLDomainSet
    :rtype Set([String])
    '''

    UsedPermissions = set()
    RestrictedApiSet = set()
    SuspiciousApiSet = set()
    URLDomainSet = set()
    ApkFileName = os.path.splitext(ApkFile)[0]
    # try:
    #ApkFile = os.path.abspath(ApkFile)
    ApkFile=os.path.join(apk_folder,ApkFile)
#================================================================================================================================================

    temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric(ApkFileName,"decompilation")
    #time.sleep(2)
    start_time = time.time()

#================================================================================================================================================

    a, d, dx = AnalyzeAPK(ApkFile)

#================================================================================================================================================

    time_elapsed=time.time() - start_time
    stop_metric(2,ApkFileName,"decompilation",temp_initial,memory_initial,disk_initial,time_elapsed,stop_event,sampler_thread,samples,baseline_time, baseline_energy_trap)

#================================================================================================================================================
   
    # except Exception as e:
    #     print(e)
    #     logger.error(e)
    #     logger.error("Executing Androlyze on " + ApkFile + " Failed.")
    #     return
#================================================================================================================================================

    temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric(ApkFileName,"fe")
    #time.sleep(2)
    start_time = time.time()

#================================================================================================================================================

    for _dex in d:
        for method in _dex.get_methods():
            g = dx.get_method(method)
            for BasicBlock in g.get_basic_blocks().get():
                Instructions = BasicBlockAttrBuilder.GetBasicBlockDalvikCode(BasicBlock)
                Apis, SuspiciousApis = BasicBlockAttrBuilder.GetInvokedAndroidApis(Instructions)
                Permissions, RestrictedApis = BasicBlockAttrBuilder.GetPermissionsAndApis(Apis, PMap,
                                                                                          RequestedPermissionList)
                UsedPermissions = UsedPermissions.union(Permissions)
                RestrictedApiSet = RestrictedApiSet.union(RestrictedApis)
                SuspiciousApiSet = SuspiciousApiSet.union(SuspiciousApis)
                for Instruction in Instructions:
                    URLSearch = re.search("https?://([\da-z\.-]+\.[a-z\.]{2, 6}|[\d.]+)[^'\"]*", Instruction, re.IGNORECASE)
                    if (URLSearch):
                        URL = URLSearch.group()
                        Domain = re.sub("https?://(.*)", "\g<1>",
                                        re.search("https?://([^/:\\\\]*)", URL, re.IGNORECASE).group(), 0, re.IGNORECASE)
                        URLDomainSet.add(Domain)
        # Got Set S6, S5, S7 described in Drebian paper
#================================================================================================================================================

    time_elapsed=time.time() - start_time
    stop_metric(2,ApkFileName,"fe",temp_initial,memory_initial,disk_initial,time_elapsed,stop_event,sampler_thread,samples,baseline_time, baseline_energy_trap)
#================================================================================================================================================

    return UsedPermissions, RestrictedApiSet, SuspiciousApiSet, URLDomainSet
#================================================================================================================================================


def ProcessingDataForGetApkData(ApkDirectoryPath, ApkFile, PMap,baseline_time, baseline_energy_trap):
    '''
    Produce .data file for a given ApkFile.

    :param String ApkDirectoryPath: absolute path of the ApkFile directory
    :param String ApkFile: absolute path of the ApkFile
    :param PScoutMapping.PScoutMapping() PMap: PMap for API mapping

    :return Tuple(String, Boolean)  ProcessingResult: The processing result, (ApkFile, True/False)
    True means successful. False means unsuccessful.
    '''
    ApkFileName = os.path.splitext(ApkFile)[0]
    try:
        # StartTime = time.time()
        # StartMemory = measure_memory() 
        logger.info("Start to process " + ApkFile + "...")
        print("Start to process " + ApkFile + "...")
        DataDictionary = {}
        RequestedPermissionSet, ActivitySet, ServiceSet, ContentProviderSet, BroadcastReceiverSet, HardwareComponentsSet,\
        IntentFilterSet = GetFromXML(ApkDirectoryPath, ApkFile,baseline_time,baseline_energy_trap)
        RequestedPermissionList = list(RequestedPermissionSet)
        ActivityList = list(ActivitySet)
        ServiceList = list(ServiceSet)
        ContentProviderList = list(ContentProviderSet)
        BroadcastReceiverList = list(BroadcastReceiverSet)
        HardwareComponentsList = list(HardwareComponentsSet)
        IntentFilterList = list(IntentFilterSet)
        DataDictionary["RequestedPermissionList"] = RequestedPermissionList
        DataDictionary["ActivityList"] = ActivityList
        DataDictionary["ServiceList"] = ServiceList
        DataDictionary["ContentProviderList"] = ContentProviderList
        DataDictionary["BroadcastReceiverList"] = BroadcastReceiverList
        DataDictionary["HardwareComponentsList"] = HardwareComponentsList
        DataDictionary["IntentFilterList"] = IntentFilterList
        # Got Set S2 and others
        UsedPermissions, RestrictedApiSet, SuspiciousApiSet, URLDomainSet = GetFromInstructions(ApkDirectoryPath,
                                                                                                ApkFile, PMap,
                                                                                                RequestedPermissionList,baseline_time, baseline_energy_trap)
        UsedPermissionsList = list(UsedPermissions)
        RestrictedApiList = list(RestrictedApiSet)
        SuspiciousApiList = list(SuspiciousApiSet)
        URLDomainList = list(URLDomainSet)
        DataDictionary["UsedPermissionsList"] = UsedPermissionsList
        DataDictionary["RestrictedApiList"] = RestrictedApiList
        DataDictionary["SuspiciousApiList"] = SuspiciousApiList
        DataDictionary["URLDomainList"] = URLDomainList
        # Set S6, S5, S7, S8
    #================================================================================================================================================

        temp_initial,memory_initial,disk_initial,stop_event,sampler_thread,samples=start_metric(ApkFileName,"data_gen")
        #time.sleep(2)
        start_time = time.time()

    #================================================================================================================================================


        output_folder = os.path.join(os.getcwd(), "datafiles")
    #        if not os.path.exists(output_folder):
    #           os.makedirs(output_folder)

        output_file_path = os.path.join(output_folder, os.path.splitext(os.path.basename(ApkFileName))[0] + ".data")
        CM.ExportToJson(output_file_path, DataDictionary)

    #================================================================================================================================================

        time_elapsed=time.time() - start_time
        stop_metric(1,ApkFileName,"data_gen",temp_initial,memory_initial,disk_initial,time_elapsed,stop_event,sampler_thread,samples,baseline_time, baseline_energy_trap)


#================================================================================================================================================

    except Exception as e:
        logger.error(e)
        timmings["Total"] = timmings["data_gen"]+timmings["decompilation"]+timmings["fe"]
        logger.error(e)
        logger.error(ApkFile + " processing failed in " + str(timmings["Total"])  + "s...")
        print(ApkFile + " processing failed in " + str(timmings["Total"])  + "s...")
        return ApkFile, False
    else:
        timmings["Total"] = timmings["data_gen"]+timmings["decompilation"]+timmings["fe"]
        logger.info(ApkFile + " processed successfully in " + str(timmings["Total"]) + "s")
        print(ApkFile + " processed successfully in " + str(timmings["Total"]) + "s")
        write_csv_row(os.path.basename(ApkFile))
        return ApkFile, True

#================================================================================================================================================


def GetApkData(ApkFile):
    '''
    Get Apk data dictionary for all Apk files under ApkDirectoryPath and store them in ApkDirectoryPath
    Used for next step's classification

    :param Tuple<string> *ApkDirectoryPaths: absolute path of the directories contained Apk files
    '''
    # ApkFileList = []
    # for ApkDirectoryPath in ApkDirectoryPaths:
    #     ApkFileList.extend(CM.ListApkFiles(ApkDirectoryPath))
    #     ApkFileList.extend(CM.ListFiles(ApkDirectoryPath, ""))
    # Because some apk files may not have extension....
    CWD = os.getcwd()
    os.chdir(os.path.join(CWD, "Modules"))
    ''' Change current working directory to import the mapping '''
    PMap = PScoutMapping.PScoutMapping()
    os.chdir(CWD)
    # pool = mp.Pool(int(ProcessNumber))
    # ProcessingResults = []
    # ScheduledTasks = []
    # ProgressBar = CM.ProgressBar()
    # for ApkFile in ApkFileList:
    #     for i in range(5):
    # reset_metrics()
    print("Measuring baseline consumption (no extra workload)...")
    baseline_time, baseline_energy_avg, baseline_energy_trap = measure_energy(sampling_interval, measure_duration)
    print("Baseline Energy (Trapezoidal method, J):", round(baseline_energy_trap, 2))
    print("Battery drain based on Trapezoidal integration (%):", round(battery_drain_percentage(baseline_energy_trap), 2))
    print("Baseline Time Elapse (s):", baseline_time)
    print()
    if 0:
    # if CM.FileExist(os.path.splitext(ApkFile)[0] + ".data"):
        pass
    else:
        # ProcessingDataForGetApkData(ApkDirectoryPath, ApkFile, PMap)
        ApkDirectoryPath = os.path.split(ApkFile)[0]
        # ScheduledTasks.append(ApkFile)
        ProcessingDataForGetApkData(ApkDirectoryPath, ApkFile, PMap,baseline_time, baseline_energy_trap)
    return

if __name__ == '__main__':
    # if len(sys.argv) < 3:
    #     raise Exception("[!] Usage: python3 apktoimage.py APK DESTINATION")
    # else:
    filename = sys.argv[1]
    # destination_folder = sys.argv[2]
    # initialize_csv()
    # Args = parseargs()
    # ProcessNumber = Args.cpu
    # ApkDirectoryPaths = Args.dir
    GetApkData(filename)
