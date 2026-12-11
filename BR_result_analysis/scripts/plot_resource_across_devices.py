#!/usr/bin/env python3
"""
Plot resource-stage charts across multiple devices per dataset.
For each dataset (child folder under `papers/`) this script will create,
for each resource and each stage, a PNG where each line is a device.

Devices to include are hard-coded in the `DEVICES` array and are easy to change.

Output files are saved under `<dataset_dir>/graphs/` and named
`resource-<resource>__stage-<stage>.png`.

Usage:
    python scripts/plot_resource_across_devices.py

Options:
    --root (default ../papers)
    --label-length (default 4)
    --resources (list, default time memory disk cpu)
    --stages (optional override)

Behavior:
  - Uses `class_based_sorted.csv` (ROOT/graphs/graphs/) for APK ordering when present.
  - For each device in DEVICES the script looks for `<dataset_dir>/<device>/output.csv`.
  - For a given (resource, stage) it tries to find a matching column in that CSV with both stage and resource substrings.
  - If found, series are aligned to the class order and plotted (NaN where missing).

"""

import os
import argparse
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'papers'))
CLASS_ORDER_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'graphs', 'graphs', 'class_based_sorted.csv'))

# Devices (change this array to include/exclude devices)
DEVICES = [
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

STAGES_DEFAULT = [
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
    # return immediate subdirectories of root
    out = []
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


def load_device_series(dataset_dir, device_relpath, stage, resource, apk_order, label_length=4):
    """Return (device_label, series_aligned, column_name) or None if not found"""
    device_dir = os.path.join(dataset_dir, device_relpath)
    csv_path = os.path.join(device_dir, 'output.csv')
    device_label = device_relpath.replace(os.sep, '-')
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

    # align to apk_order
    if apk_order:
        ordered = apk_order
    else:
        ordered = df[apk_col].tolist()

    # ensure all apks in ordered are present as rows; if not present, we'll insert NaNs
    # build a mapping from apk->row
    row_map = {str(v): i for i, v in enumerate(df[apk_col].astype(str).tolist())}

    # detect column
    cols = df.columns.tolist()
    col = detect_column(cols, stage, KEYWORDS.get(resource, []))
    if not col:
        # special fallback for disk & Feature Saving handled elsewhere by caller
        return None
    # build series aligned to ordered
    vals = []
    for apk in ordered:
        if apk in row_map:
            val = df.iloc[row_map[apk]][col]
            try:
                v = float(pd.to_numeric(val, errors='coerce'))
            except Exception:
                v = np.nan
            vals.append(v)
        else:
            vals.append(np.nan)
    return (device_label, vals, col)


def plot_resource_stage_across_devices(dataset_dir, resource, stage, devices, apk_order, label_length=4):
    base_name = os.path.basename(dataset_dir)
    graphs_dir = os.path.join(dataset_dir, 'graphs')
    os.makedirs(graphs_dir, exist_ok=True)

    series_list = []  # tuples (device_label, vals, colname)
    for dev in devices:
        s = load_device_series(dataset_dir, dev, stage, resource, apk_order, label_length=label_length)
        if s:
            series_list.append(s)

    # special fallback: for Feature Saving and resource 'disk', try generic 'disk usage' columns per device
    if resource == 'disk':
        # if any device missing Feature Saving series, attempt generic
        if not any((dev_label == 'Feature Saving' for dev_label, *_ in series_list)):
            # Actually, series_list stores device labels not stages; fallback applied per device in load_device_series isn't appropriate
            pass
    if not series_list:
        print(f"No device data found for resource '{resource}' stage '{stage}' in dataset {dataset_dir}")
        return

    # x-axis labels
    if apk_order:
        x_labels = [str(a)[:label_length] for a in apk_order]
        x = list(range(len(x_labels)))
    else:
        # derive from first series length
        x = list(range(len(series_list[0][1])))
        x_labels = [str(i) for i in x]

    # plot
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
    for i, (dev_label, vals, colname) in enumerate(series_list):
        color = color_cycle[i % len(color_cycle)]
        arr = np.array(vals, dtype=float)
        max_val = np.nanmax(arr) if np.isfinite(np.nanmax(arr)) else None
        max_label = f"{dev_label} (max={max_val:.2f})" if max_val is not None and np.isfinite(max_val) else f"{dev_label} (max=NA)"
        l, = ax.plot(x, vals, marker='o', linestyle='--', color=color, label=max_label)
        lines.append(l)
        labels.append(max_label)

    ax.set_ylabel(f"{resource} (absolute)")
    if lines:
        ax.legend(lines, labels, loc='upper left', fontsize=9)

    plt.title(f"{sanitize_filename(base_name)} - {resource} - {stage} across devices")
    fig.tight_layout()

    img_name = f"resource-{sanitize_filename(resource)}__stage-{sanitize_filename(stage)}.png"
    img_path = os.path.join(graphs_dir, img_name)
    plt.savefig(img_path, bbox_inches='tight', dpi=200)
    plt.close(fig)
    print(f"Saved: {img_path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default=ROOT)
    parser.add_argument('--resources', nargs='+', default=['time', 'memory', 'disk', 'cpu'])
    parser.add_argument('--stages', nargs='+', default=STAGES_DEFAULT)
    parser.add_argument('--label-length', type=int, default=4)
    args = parser.parse_args()

    apk_order = read_class_order(CLASS_ORDER_PATH)
    datasets = find_datasets(args.root)
    if not datasets:
        print('No datasets found under', args.root)
        return
    for ds in datasets:
        for resource in args.resources:
            for stage in args.stages:
                plot_resource_stage_across_devices(ds, resource, stage, DEVICES, apk_order, label_length=args.label_length)

if __name__ == '__main__':
    main()
