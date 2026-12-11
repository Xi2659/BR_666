#!/usr/bin/env python3
"""
Add per-stage Power columns to each `output.csv` under the papers/ tree.
Power is computed as Energy / Time (element-wise). The script detects stage-specific
energy and time columns by matching the stage name and keywords.

By default it will skip CSVs that already contain the power column unless --overwrite is given.

Usage:
  python scripts/add_power_columns_to_output_csvs.py --root ../papers --dry-run

Options:
  --root       Root papers directory (default ../papers)
  --stages     Space-separated list of stages to consider (default common stages)
  --overwrite  Overwrite existing power columns
  --round      Number of decimal places to round the computed power to (optional)
  --dry-run    Do not write files; just report what would be changed
  --verbose    Print extra information

"""

import os
import argparse
import pandas as pd
import numpy as np
import tempfile
import shutil

DEFAULT_STAGES = [
    'Decompilation',
    'Feature Extraction 1',
    'Feature Extraction 2',
    'Feature Saving',
    'Testing'
]

KEYWORDS = {
    'energy': ['energy', 'battery', 'mwh', 'joule'],
    'time': ['time', 'duration', 'ms', 's']
}


def find_output_csvs(root):
    out = []
    for dirpath, _, filenames in os.walk(root):
        for f in filenames:
            if f.lower() == 'output.csv':
                out.append(os.path.join(dirpath, f))
    return out


def detect_column(cols, stage, keywords):
    stage_lower = stage.lower()
    for col in cols:
        low = col.lower()
        if stage_lower in low and any(k in low for k in keywords):
            return col
    return None


def safe_write_csv(df, path):
    # atomic write
    dirn = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(prefix='tmp_', dir=dirn, suffix='.csv')
    os.close(fd)
    try:
        df.to_csv(tmp, index=False)
        shutil.move(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except Exception:
                pass


def process_csv(csv_path, stages, overwrite=False, round_digits=None, dry_run=False, verbose=False):
    try:
        df = pd.read_csv(csv_path)
    except Exception as e:
        print(f"Failed to read {csv_path}: {e}")
        return False
    cols = df.columns.tolist()
    changed = False
    for stage in stages:
        energy_col = detect_column(cols, stage, KEYWORDS['energy'])
        time_col = detect_column(cols, stage, KEYWORDS['time'])
        if not energy_col or not time_col:
            # Some datasets use generic columns (e.g., 'energy' or 'disk usage') for certain stages.
            # For now, only compute when stage-specific columns are found.
            if verbose:
                print(f"  Skipping stage '{stage}' in {csv_path}: missing energy or time column (found: energy={energy_col}, time={time_col})")
            continue
        # target column name
        safe_stage = stage.replace('/', '_').replace(' ', '_')
        power_col_name = f"{safe_stage}_Power"
        if power_col_name in cols and not overwrite:
            if verbose:
                print(f"  {csv_path} already contains {power_col_name}, skipping (use --overwrite to replace)")
            continue
        # compute power = energy / time (element-wise, numeric coercion)
        energy_ser = pd.to_numeric(df[energy_col], errors='coerce')
        time_ser = pd.to_numeric(df[time_col], errors='coerce')
        # avoid division by zero
        with np.errstate(divide='ignore', invalid='ignore'):
            power = energy_ser / time_ser
        if round_digits is not None:
            power = power.round(round_digits)
        df[power_col_name] = power
        changed = True
        if verbose:
            print(f"  Will add/overwrite column '{power_col_name}' in {csv_path} (energy='{energy_col}', time='{time_col}')")
    if changed and not dry_run:
        try:
            safe_write_csv(df, csv_path)
            if verbose:
                print(f"  Wrote updated CSV: {csv_path}")
        except Exception as e:
            print(f"Failed to write {csv_path}: {e}")
            return False
    return changed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default=os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'papers')))
    parser.add_argument('--stages', nargs='+', default=DEFAULT_STAGES)
    parser.add_argument('--overwrite', action='store_true')
    parser.add_argument('--round', dest='round_digits', type=int, default=None)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--verbose', action='store_true')
    args = parser.parse_args()

    csvs = find_output_csvs(args.root)
    if not csvs:
        print('No output.csv files found under', args.root)
        return 1

    changed_any = False
    for c in csvs:
        if args.verbose:
            print('Processing', c)
        changed = process_csv(c, args.stages, overwrite=args.overwrite, round_digits=args.round_digits, dry_run=args.dry_run, verbose=args.verbose)
        if changed:
            changed_any = True

    if args.dry_run:
        print('Dry-run complete. No files were modified.')
    else:
        if changed_any:
            print('Processing complete; some CSVs were modified.')
        else:
            print('Processing complete; no changes made.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
