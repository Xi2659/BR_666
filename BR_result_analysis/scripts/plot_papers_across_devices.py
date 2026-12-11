#!/usr/bin/env python3
"""
Create paper-wise plots per device: for each device, resource and stage, create a PNG where each line is a paper (dataset).

Output structure:
  papers/graphs/<device>/resource-<resource>__stage-<stage>.png

This script:
  - Scans immediate subdirectories of `papers/` as papers/datasets.
  - For each device in DEVICES, looks for `<dataset>/<device>/output.csv`.
  - For each (device, resource, stage) collects a series from each paper (if available) aligned to class-based APK order and plots them.

Usage:
  python scripts/plot_papers_across_devices.py

Options:
  --root        Root papers directory (defaults to ../papers)
  --devices     List of devices relative paths (defaults are hard-coded at top)
  --resources   List of resources to plot (time, memory, disk, cpu)
  --stages      List of stages (defaults to the usual stages)
  --label-length Number of md5 chars to show on x-axis (default 4)

"""

import os
import argparse
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'papers'))
CLASS_ORDER_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'graphs', 'graphs', 'class_based_sorted.csv'))

# Default devices (change this list to include/exclude devices)
DEFAULT_DEVICES = [
    os.path.join('apk', '4gb'),
    os.path.join('apk', '6gb'),
    os.path.join('apk', '8gb'),
    os.path.join('apk', '12gb'),
    'server',
    os.path.join('termux', '4gb'),
    os.path.join('termux', '6gb'),
    os.path.join('termux', '8gb'),
    os.path.join('termux', '12gb')
]

KEYWORDS = {
    'time': ['time'],
    'memory': ['memory', 'mem'],
    'disk': ['disk', 'storage'],
    'cpu': ['cpu', 'processor']
}

DEFAULT_STAGES = [
    'Decompilation',
    'Feature Extraction 1',
    'Feature Extraction 2',
    'Feature Saving',
    'Testing'
]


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


def find_datasets(root):
    # immediate subdirectories
    out = []
    if not os.path.isdir(root):
        return out
    for name in os.listdir(root):
        full = os.path.join(root, name)
        if os.path.isdir(full):
            out.append(full)
    return out


def detect_column(df_cols, stage, keyword_list):
    stage_lower = stage.lower()
    for col in df_cols:
        low = col.lower()
        if stage_lower in low and any(k in low for k in keyword_list):
            return col
    return None


def sanitize_filename(s):
    return s.replace('/', '_').replace('\\', '_').replace(':', '_')


def load_series_from_paper(paper_dir, device_relpath, stage, resource, apk_order):
    """Return (paper_label, aligned_values, column_name) or None if not available"""
    csv_path = os.path.join(paper_dir, device_relpath, 'output.csv')
    paper_label = os.path.basename(paper_dir)
    if not os.path.exists(csv_path):
        return None
    try:
        df = pd.read_csv(csv_path)
    except Exception as e:
        print(f"Failed to read {csv_path}: {e}")
        return None
    if df.shape[0] == 0:
        return None
    # find apk id column
    apk_col = None
    for c in df.columns:
        lowc = c.strip().lower()
        if lowc in ('apk name', 'apk_name', 'md5_hash'):
            apk_col = c
            break
    if apk_col is None:
        apk_col = df.columns[0]
    df[apk_col] = df[apk_col].astype(str)

    cols = df.columns.tolist()
    col = detect_column(cols, stage, KEYWORDS.get(resource, []))
    # special fallback for Feature Saving disk usage: try generic disk usage column
    if not col and resource == 'disk' and stage.strip().lower() == 'feature saving':
        for c in cols:
            low = c.lower()
            if 'disk usage' in low or 'diskusage' in low or ('disk' in low and 'usage' in low):
                col = c
                break
    if not col:
        return None

    # align to apk_order
    if apk_order:
        ordered = apk_order
    else:
        ordered = df[apk_col].tolist()

    # build map from apk value to row index
    row_map = {str(v): i for i, v in enumerate(df[apk_col].astype(str).tolist())}
    vals = []
    for apk in ordered:
        if apk in row_map:
            raw = df.iloc[row_map[apk]][col]
            v = pd.to_numeric(raw, errors='coerce')
            try:
                v = float(v)
            except Exception:
                v = np.nan
            vals.append(v)
        else:
            vals.append(np.nan)
    return (paper_label, vals, col)


def plot_papers_for_device(device_relpath, resource, stage, papers_dirs, apk_order, label_length=4, out_root=None):
    """Collect series from each paper for the given device/resource/stage and plot lines per paper."""
    series = []
    for paper_dir in papers_dirs:
        s = load_series_from_paper(paper_dir, device_relpath, stage, resource, apk_order)
        if s:
            series.append(s)

    if not series:
        # nothing to plot for this device-resource-stage
        return

    # x labels
    if apk_order:
        x_labels = [str(a)[:label_length] for a in apk_order]
        x = list(range(len(x_labels)))
    else:
        x = list(range(len(series[0][1])))
        x_labels = [str(i) for i in x]

    # prepare output dir: papers/graphs/<device>/
    if out_root is None:
        out_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'papers', 'graphs'))
    device_out = os.path.join(out_root, device_relpath.replace(os.sep, '_'))
    os.makedirs(device_out, exist_ok=True)

    fig_w = max(10, len(x_labels) * 0.35)
    fig, ax = plt.subplots(figsize=(fig_w, 5), dpi=200)
    ax.set_xlabel(f"APK (first {label_length} chars)")
    ax.set_xticks(x)
    ax.set_xticklabels(x_labels, rotation=60, ha='right', fontsize=7)

    color_cycle = plt.rcParams['axes.prop_cycle'].by_key().get('color', None)
    if not color_cycle:
        color_cycle = ['tab:blue', 'tab:orange', 'tab:green', 'tab:red', 'tab:purple']

    lines = []
    labels = []
    for i, (paper_label, vals, colname) in enumerate(series):
        color = color_cycle[i % len(color_cycle)]
        arr = np.array(vals, dtype=float)
        max_val = np.nanmax(arr) if np.isfinite(np.nanmax(arr)) else None
        max_label = f"{paper_label} (max={max_val:.2f})" if max_val is not None and np.isfinite(max_val) else f"{paper_label} (max=NA)"
        l, = ax.plot(x, vals, marker='o', linestyle='--', color=color, label=max_label)
        lines.append(l)
        labels.append(max_label)

    ax.set_ylabel(f"{resource} (absolute)")
    if lines:
        ax.legend(lines, labels, loc='upper left', fontsize=8)

    plt.title(f"{sanitize_filename(device_relpath)} - {resource} - {stage} (papers)")
    fig.tight_layout()

    img_name = f"device-{sanitize_filename(device_relpath)}__resource-{sanitize_filename(resource)}__stage-{sanitize_filename(stage)}.png"
    img_path = os.path.join(device_out, img_name)
    plt.savefig(img_path, bbox_inches='tight', dpi=200)
    plt.close(fig)
    print(f"Saved paper-wise graph: {img_path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default=ROOT)
    parser.add_argument('--devices', nargs='+', default=DEFAULT_DEVICES)
    parser.add_argument('--resources', nargs='+', default=['time', 'memory', 'disk', 'cpu'])
    parser.add_argument('--stages', nargs='+', default=DEFAULT_STAGES)
    parser.add_argument('--label-length', type=int, default=4)
    args = parser.parse_args()

    apk_order = read_class_order(CLASS_ORDER_PATH)
    papers_dirs = find_datasets(args.root)
    if not papers_dirs:
        print('No papers/datasets found under', args.root)
        return

    # ensure output root
    out_root = os.path.abspath(os.path.join(args.root, 'graphs'))
    os.makedirs(out_root, exist_ok=True)

    for device in args.devices:
        for resource in args.resources:
            for stage in args.stages:
                plot_papers_for_device(device, resource, stage, papers_dirs, apk_order, label_length=args.label_length, out_root=out_root)

if __name__ == '__main__':
    main()
