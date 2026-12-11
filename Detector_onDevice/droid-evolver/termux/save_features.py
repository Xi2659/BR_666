import sys
import os
import pickle as pkl
FEATURE_FOLDER = sys.argv[1]
apk_name = sys.argv[2]
features_path = sys.argv[3]  

import json
features = json.load(sys.stdin)

with open(os.path.join(FEATURE_FOLDER, apk_name + '.feature'), 'wb') as result_file:
    pkl.dump(features, result_file)
print(f"Features saved to {os.path.join(FEATURE_FOLDER, apk_name + '.feature')}")
print("=================================================================================")
