#!/usr/bin/env python3
"""
Basic runner: run all .py files in the `scripts/` folder in lexicographic order.
This variant is intentionally simple and does not pass arguments to the scripts.

Usage:
  python scripts/run_all_basic.py [--dry-run] [--stop-on-fail]
"""

import os
import sys
import subprocess
import argparse

HERE = os.path.dirname(__file__)
SCRIPTS_DIR = os.path.abspath(HERE)

# Hard-coded execution order (relative filenames inside scripts/). Edit this list to change order.
ORDERED_SCRIPTS = [
    'convert_xls_to_csv.py',
    'add_power_columns_to_output_csvs.py',
    'generate_intra_device_correlation.py',
    'generate_inter_device_correlation.py',
    'analyze_intra_device_correlation.py',
    'plot_stage_absolute_values.py',
    'plot_resource_wise.py',
    'plot_resource_across_devices.py',
    'plot_papers_across_devices.py',
    'create_resource_csvs.py',
    'calculate_statistics.py',
]

def find_scripts():
    # Use ORDERED_SCRIPTS but only return files that actually exist in the directory.
    out = []
    for name in ORDERED_SCRIPTS:
        path = os.path.join(SCRIPTS_DIR, name)
        # skip the runner itself
        if os.path.abspath(path) == os.path.abspath(__file__):
            continue
        if os.path.exists(path) and path.endswith('.py'):
            out.append(path)
        else:
            # skip missing scripts but print a short warning
            print(f"(run_all_basic) skipping missing script: {name}")
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--stop-on-fail', action='store_true')
    args = parser.parse_args()

    scripts = find_scripts()
    if not scripts:
        print('No scripts found')
        return 1

    for script in scripts:
        cmd = [sys.executable, script]
        print('->', ' '.join(cmd))
        if args.dry_run:
            continue
        res = subprocess.run(cmd)
        if res.returncode != 0:
            print(f"Script {script} failed with exit code {res.returncode}")
            if args.stop_on_fail:
                return res.returncode
    print('Done')
    return 0


if __name__ == '__main__':
    sys.exit(main())
