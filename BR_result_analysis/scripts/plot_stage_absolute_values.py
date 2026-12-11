#!/usr/bin/env python3
"""
Plot absolute Time/Memory/Disk/CPU values per stage for each output.csv under papers/.
Saves PNG files to a `graphs/` folder next to each CSV.

Usage examples:
    python scripts/plot_stage_absolute_values.py --stage "Decompilation"

Options:
  --root  : root papers directory (defaults to ../papers)
  --stage : stage name to plot (required)
  --label-length : how many chars of md5 to use for x-labels (default 4)

Behavior:
  - Reads `class_based_sorted.csv` under ROOT/graphs/graphs/ to obtain apk order (md5_hash column).
  - For each `output.csv` found under ROOT, finds columns matching the stage and keywords [time, memory, disk, cpu].
  - Plots up to four y-axes with independent scales (time, memory, disk, cpu) and x-axis as ordered apk names.
"""

import os
import argparse
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'papers'))
CLASS_ORDER_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'graphs', 'graphs', 'class_based_sorted.csv'))

KEYWORDS = {
    'time': ['time'],
    'memory': ['memory', 'mem'],
    'disk': ['disk', 'storage'],
    'cpu': ['cpu', 'processor']
}

COLORS = {
    'time': 'tab:blue',
    'memory': 'tab:green',
    'disk': 'tab:orange',
    'cpu': 'tab:red'
}

MARKERS = {
    'time': 'o',
    'memory': 's',
    'disk': 'D',
    'cpu': '^'
}

# Hard-coded stages (use these by default)
STAGES = [
    'Decompilation',
    'Feature Extraction 1',
    'Feature Extraction 2',
    'Feature Saving',
    'Testing'
]


def find_output_csvs(root):
    out = []
    for dirpath, _, filenames in os.walk(root):
        for f in filenames:
            if f.lower() == 'output.csv':
                out.append(os.path.join(dirpath, f))
    return out


def read_class_order(path):
    if not os.path.exists(path):
        return []
    try:
        df = pd.read_csv(path)
        if 'md5_hash' in df.columns:
            return df['md5_hash'].astype(str).tolist()
    except Exception:
        return []
    return []


def detect_column(df_cols, stage, keyword_list):
    # look for columns that contain both the stage and any of the keywords
    stage_lower = stage.lower()
    for col in df_cols:
        low = col.lower()
        if stage_lower in low and any(k in low for k in keyword_list):
            return col
    return None


def sanitize_filename(s):
    return s.replace('/', '_').replace('\\', '_').replace(':', '_')


def plot_for_csv(csv_path, stage, apk_order, label_length=4):
    base_dir = os.path.dirname(csv_path)
    try:
        df = pd.read_csv(csv_path)
    except Exception as e:
        print(f"Failed to read {csv_path}: {e}")
        return
    if df.shape[0] == 0:
        print(f"Empty CSV: {csv_path}")
        return
    # find apk name column (case-insensitive match 'apk name')
    apk_col = None
    for c in df.columns:
        if c.strip().lower() == 'apk name' or c.strip().lower() == 'apk_name' or c.strip().lower() == 'md5_hash':
            apk_col = c
            break
    if apk_col is None:
        # fallback: use the first column as identifier
        apk_col = df.columns[0]
    df[apk_col] = df[apk_col].astype(str)

    # Determine x order
    if apk_order:
        # filter to apk values present in df
        ordered = [a for a in apk_order if a in df[apk_col].values]
        if not ordered:
            # fallback to df order
            ordered = df[apk_col].tolist()
    else:
        ordered = df[apk_col].tolist()

    # Filter df to only rows in ordered and keep that order
    df = df[df[apk_col].isin(ordered)].copy()
    df[apk_col] = pd.Categorical(df[apk_col], categories=ordered, ordered=True)
    df = df.sort_values(apk_col)

    x_labels = [str(a)[:label_length] for a in df[apk_col].astype(str).tolist()]
    x = list(range(len(x_labels)))

    # detect columns
    cols = df.columns.tolist()
    found = {}
    for k, kwlist in KEYWORDS.items():
        col = detect_column(cols, stage, kwlist)
        if col:
            # convert to numeric
            series = pd.to_numeric(df[col], errors='coerce')
            found[k] = (col, series.astype(float).tolist())

    # Special-case fallback: for Feature Saving, if no stage-specific disk column found,
    # try a generic 'disk usage' column (some CSVs use a global disk usage column).
    if 'disk' not in found and stage.strip().lower() == 'feature saving':
        fallback_col = None
        for col in cols:
            low = col.lower()
            # look for phrase like 'disk usage' or 'diskusage'
            if 'disk usage' in low or 'diskusage' in low or ( 'disk' in low and 'usage' in low ): 
                fallback_col = col
                break
        if fallback_col:
            series = pd.to_numeric(df[fallback_col], errors='coerce')
            found['disk'] = (fallback_col, series.astype(float).tolist())

    if not found:
        print(f"No matching columns for stage '{stage}' in {csv_path}")
        return

    # create graphs dir
    graphs_dir = os.path.join(base_dir, 'graphs')
    os.makedirs(graphs_dir, exist_ok=True)

    # Setup figure size based on number of APKs
    fig_w = max(10, len(x_labels) * 0.35)
    fig, host = plt.subplots(figsize=(fig_w, 5), dpi=200)
    axes = {'time': host}
    host.set_xlabel('APK (first {n} chars)'.format(n=label_length))
    host.set_xticks(x)
    host.set_xticklabels(x_labels, rotation=60, ha='right', fontsize=7)

    # Map which keyword uses which axis side
    # host (left) - time
    # cpu -> right
    # memory -> additional right
    # disk -> additional left (offset)

    # Plot time first if present
    lines = []
    labels = []
    if 'time' in found:
        col, y = found['time']
        # compute max (nan-aware)
        arr = np.array(y, dtype=float)
        max_val = np.nanmax(arr) if np.isfinite(np.nanmax(arr)) else None
        max_label = f"{col} (max={max_val:.2f})" if max_val is not None and np.isfinite(max_val) else f"{col} (max=NA)"
        l, = host.plot(x, y, color=COLORS['time'], marker=MARKERS['time'], linestyle='--', label=max_label)
        host.set_ylabel(col, color=COLORS['time'])
        host.tick_params(axis='y', labelcolor=COLORS['time'])
        lines.append(l)
        labels.append(max_label)

    # cpu on right
    if 'cpu' in found:
        cpu_ax = host.twinx()
        axes['cpu'] = cpu_ax
        col, y = found['cpu']
        arr = np.array(y, dtype=float)
        max_val = np.nanmax(arr) if np.isfinite(np.nanmax(arr)) else None
        max_label = f"{col} (max={max_val:.2f})" if max_val is not None and np.isfinite(max_val) else f"{col} (max=NA)"
        l, = cpu_ax.plot(x, y, color=COLORS['cpu'], marker=MARKERS['cpu'], linestyle='--', label=max_label)
        cpu_ax.set_ylabel(col, color=COLORS['cpu'])
        cpu_ax.tick_params(axis='y', labelcolor=COLORS['cpu'])
        lines.append(l)
        labels.append(max_label)

    # memory on additional right (offset)
    if 'memory' in found:
        mem_ax = host.twinx()
        axes['memory'] = mem_ax
        # offset the spine
        mem_ax.spines['right'].set_position(('outward', 60))
        col, y = found['memory']
        arr = np.array(y, dtype=float)
        max_val = np.nanmax(arr) if np.isfinite(np.nanmax(arr)) else None
        max_label = f"{col} (max={max_val:.2f})" if max_val is not None and np.isfinite(max_val) else f"{col} (max=NA)"
        l, = mem_ax.plot(x, y, color=COLORS['memory'], marker=MARKERS['memory'], linestyle='--', label=max_label)
        mem_ax.set_ylabel(col, color=COLORS['memory'])
        mem_ax.tick_params(axis='y', labelcolor=COLORS['memory'])
        lines.append(l)
        labels.append(max_label)

    # disk on additional left (offset)
    if 'disk' in found:
        disk_ax = host.twinx()
        axes['disk'] = disk_ax
        # move to left side
        disk_ax.spines['left'].set_position(('outward', 60))
        disk_ax.yaxis.set_label_position('left')
        disk_ax.yaxis.set_ticks_position('left')
        col, y = found['disk']
        arr = np.array(y, dtype=float)
        max_val = np.nanmax(arr) if np.isfinite(np.nanmax(arr)) else None
        max_label = f"{col} (max={max_val:.2f})" if max_val is not None and np.isfinite(max_val) else f"{col} (max=NA)"
        l, = disk_ax.plot(x, y, color=COLORS['disk'], marker=MARKERS['disk'], linestyle='--', label=max_label)
        disk_ax.set_ylabel(col, color=COLORS['disk'])
        disk_ax.tick_params(axis='y', labelcolor=COLORS['disk'])
        lines.append(l)
        labels.append(max_label)

    # Legend
    if lines:
        host.legend(lines, labels, loc='upper left', fontsize=9)

    plt.title(f"{sanitize_filename(os.path.basename(base_dir))} - {stage} Absolute Values")
    fig.tight_layout()

    # Save image
    safe_stage = sanitize_filename(stage)
    img_name = f"{safe_stage}.png"
    img_path = os.path.join(graphs_dir, img_name)
    plt.savefig(img_path, bbox_inches='tight', dpi=200)
    plt.close(fig)
    print(f"Saved graph: {img_path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default=ROOT)
    parser.add_argument('--stage', required=False,
                        help='(optional) single stage to plot; if omitted the script will iterate hard-coded stages')
    parser.add_argument('--label-length', type=int, default=4)
    args = parser.parse_args()

    apk_order = read_class_order(CLASS_ORDER_PATH)
    csvs = find_output_csvs(args.root)
    if not csvs:
        print('No output.csv files found under', args.root)
        return
    for csv in csvs:
        if args.stage:
            plot_for_csv(csv, args.stage, apk_order, label_length=args.label_length)
        else:
            for stage in STAGES:
                plot_for_csv(csv, stage, apk_order, label_length=args.label_length)

if __name__ == '__main__':
    main()
