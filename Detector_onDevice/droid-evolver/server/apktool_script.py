import os
import time
import psutil
import subprocess
import csv
import psutil
import time
import datetime
import random

import sys
def decompile_apk(apk_folder,apk_path, output_folder):
    apk_name = os.path.basename(apk_path)
    full_apk_path= os.path.join(apk_folder, apk_path)
    decompile_folder = os.path.join(output_folder, apk_name.replace(".apk", ""))
    
    cmd = ["apktool", "d", full_apk_path, "-o", decompile_folder, "-f"]
    subprocess.run(cmd)


if __name__=="__main__":
    apk_folder = sys.argv[1]
    apk_path = sys.argv[2]
    output_folder = sys.argv[3]
    decompile_apk(apk_folder,apk_path, output_folder)
    print("Decompilation complete.")
    print("=================================================================================")


