# '''
# Extract detection feature for each app according to included Android API

# input: smali files of an app stored under /app_name/
# output: detection features for the app stored in app_name.feature

# '''
# import os
# import sys
# import string
# import pickle as pkl
# import argparse
# import glob
# import operator

# def extract_feature(filedir):
# 	feature = []
# 	for dirpath, dirnames, filenames in os.walk(filedir):
# 		for filename in [f for f in filenames if f.endswith ('.smali')]:
# 			fn = os.path.join(dirpath, filename) # each smali file
# 			lines = open(fn,'r').readlines()
# 			lines = [line.strip() for line in lines]

# 			for line in lines:
# 				# get all class names in invoke
# 				try:
# 					start = line.index(', ') + len(', ')
# 					end = line.index(';', start)
# 					classes = line[start:end]
# 				except ValueError:
# 					classes = ''

# 				# get invoking method name
# 				try:
# 					start = line.index(';->') + len(';->')
# 					end = line.index('(', start)
# 					methods = line[start:end]
# 				except ValueError:
# 					methods = ''

# 				objects = classes.split('/')
# 				a = len(objects)
# 				current_class = classes[:-(len(objects[a-1])+1)]

# 				if current_class in packages: # android api

# 					fe = classes + ':' + methods
# 					feature.append(fe)
# 	return feature


# def main(names):

# 	family = ['android','google','java','javax', 'xml','apache', 'junit','json', 'dom']
# 	# correspond to the android.*, com.google.*, java.*, javax.*, org.xml.*, org.apache.*, junit.*, org.json, and org.w3c.dom.* packages

# 	global packages
# 	packages = open('android_package.name','r').readlines()
# 	packages = [package.strip() for package in packages] # packages correspond to family
#        	#print ('official package number:', len(packages))
#        	#print(names)
# 	return extract_feature(names)

import os
import sys
import json

def extract_feature(filedir):
    feature = []
    for dirpath, dirnames, filenames in os.walk(filedir):
        for filename in [f for f in filenames if f.endswith('.smali')]:
            fn = os.path.join(dirpath, filename)
            try:
                with open(fn, 'r') as f:
                    lines = f.readlines()
            except Exception as e:
                print(f" Error reading file {fn}: {e}")
                continue
            lines = [line.strip() for line in lines]

            for line in lines:
                try:
                    start = line.index(', ') + len(', ')
                    end = line.index(';', start)
                    classes = line[start:end]
                except ValueError:
                    classes = ''

                try:
                    start = line.index(';->') + len(';->')
                    end = line.index('(', start)
                    methods = line[start:end]
                except ValueError:
                    methods = ''

                objects = classes.split('/')
                a = len(objects)
                current_class = classes[:-(len(objects[a-1])+1)]

                if current_class in packages:  # android api
                    fe = classes + ':' + methods
                    feature.append(fe)
    return feature

def main(filedir, apk_name):
	global packages
	with open('android_package.name', 'r') as f:
		packages = f.readlines()
	packages = [package.strip() for package in packages]
	features = extract_feature(filedir)
	print(json.dumps(features)) 

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(" Incorrect number of arguments. Usage: python3 indi_feat_extr.py <decompiled_folder> <apk_name>")
        sys.exit(1)

    decompiled_folder = sys.argv[1]
    apk_name = sys.argv[2]

    if not os.path.isdir(decompiled_folder):
        print(f" {decompiled_folder} is not a valid directory!")
        sys.exit(1)

    main(decompiled_folder, apk_name)

