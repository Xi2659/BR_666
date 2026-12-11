import os
import gzip
import pickle
import pandas as pd

# 🔧 Root folder containing all APK subfolders
ROOT_DIR = './results'   # <-- change this to your main folder path if needed
FILENAME = 'source_to_sink.txt'  # the file to read in each subfolder

def pkg(x, depth=2):
    """
    Extracts simplified package name by taking first `depth` parts of the full path.
    Example: 'android.content.Context.registerReceiver' → 'androidcontent'
    """
    parts = x.strip().split('.')
    return ''.join(parts[:depth]) if len(parts) >= depth else ''.join(parts)

def simplify_edge(edge_line):
    """
    Converts 'caller -> callee' into 'pkgCallerTopkgCallee'
    """
    if '->' not in edge_line:
        return None
    caller, callee = [x.strip() for x in edge_line.split('->')]
    caller_pkg = pkg(caller)
    callee_pkg = pkg(callee)
    return f"{caller_pkg}To{callee_pkg}"

def process_apk_folder(apk_path):
    """
    Reads source_sinks.txt, converts to ACG-style tokens, and saves as test_acg.pickle
    """
    txt_path = os.path.join(apk_path, FILENAME)
    if not os.path.exists(txt_path):
        print(f"⚠️  No {FILENAME} found in {apk_path}, skipping...")
        return

    with open(txt_path, 'r', encoding='utf-8', errors='ignore') as f:
        lines = [line.strip() for line in f if '->' in line]

    converted = [simplify_edge(line) for line in lines if simplify_edge(line)]

    # ✅ Even if no valid edges, we still create an empty DataFrame for testing
    if not converted:
        print(f"⚠️  No valid edges found in {apk_path}, creating empty test_acg.pickle...")
        df = pd.DataFrame(columns=[0])  # create an empty column to match structure
        df['class'] = 'unknown'
    else:
        df = pd.DataFrame([converted])
        df['class'] = 'unknown'

    # Save inside the same folder
    out_path = os.path.join(apk_path, 'test_acg.pickle')
    with gzip.open(out_path, 'wb') as f:
        pickle.dump(df, f)

    print(f"✅ Created {out_path} ({len(converted)} edges)")


def main():
    print(f"🔍 Traversing APK folders in: {ROOT_DIR}")
    for folder in os.listdir(ROOT_DIR):
        apk_folder = os.path.join(ROOT_DIR, folder)
        if os.path.isdir(apk_folder):
            process_apk_folder(apk_folder)

if __name__ == "__main__":
    main()
