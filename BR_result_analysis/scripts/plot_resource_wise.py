#!/usr/bin/env python3
"""
Plot resource-wise charts per CSV: for each resource (time, memory, disk, cpu)
create a plot where each line is a stage and x-axis is APKs ordered by
`class_based_sorted.csv` (first 4 chars shown).

Usage:
    python scripts/plot_resource_wise.py --resources time memory cpu disk

Defaults:
  - root: ../papers
  - resources: time memory disk cpu
  - stages: hard-coded stages used elsewhere

Output:
  - For each `output.csv`, saves PNGs under `<csv_dir>/graphs/` named
    `resource-<resource>.png` showing lines for each stage that has data.
"""

import os
import argparse
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'papers'))
CLASS_ORDER_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'graphs', 'graphs', 'class_based_sorted.csv'))

KEYWORDS = {
    'time': ['time'],
    'memory': ['memory', 'mem'],
    'disk': ['disk', 'storage'],
    'cpu': ['cpu', 'processor']
}

# Hard-coded stages (same as before)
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
    stage_lower = stage.lower()
    for col in df_cols:
        low = col.lower()
        if stage_lower in low and any(k in low for k in keyword_list):
            return col
    return None


def sanitize_filename(s):
    return s.replace('/', '_').replace('\\', '_').replace(':', '_')


def plot_resource_for_csv(csv_path, resource, stages, apk_order, label_length=4):
    base_dir = os.path.dirname(csv_path)
    try:
        df = pd.read_csv(csv_path)
    except Exception as e:
        print(f"Failed to read {csv_path}: {e}")
        return
    if df.shape[0] == 0:
        print(f"Empty CSV: {csv_path}")
        return

    # find apk identifier column
    apk_col = None
    for c in df.columns:
        lowc = c.strip().lower()
        if lowc in ('apk name', 'apk_name', 'md5_hash'):
            apk_col = c
            break
    if apk_col is None:
        apk_col = df.columns[0]
    df[apk_col] = df[apk_col].astype(str)

    # Determine x order using class order if possible
    if apk_order:
        ordered = [a for a in apk_order if a in df[apk_col].values]
        if not ordered:
            ordered = df[apk_col].tolist()
    else:
        ordered = df[apk_col].tolist()

    df = df[df[apk_col].isin(ordered)].copy()
    df[apk_col] = pd.Categorical(df[apk_col], categories=ordered, ordered=True)
    df = df.sort_values(apk_col)

    x_labels = [str(a)[:label_length] for a in df[apk_col].astype(str).tolist()]
    x = list(range(len(x_labels)))

    cols = df.columns.tolist()

    # For each stage, detect column for this resource
    stage_series = {}
    for stage in stages:
        col = detect_column(cols, stage, KEYWORDS.get(resource, []))
        if col:
            ser = pd.to_numeric(df[col], errors='coerce').astype(float)
            stage_series[stage] = (col, ser.tolist())

    # Special fallback for feature saving disk column: try generic 'disk usage'
    if resource == 'disk' and 'Feature Saving' not in stage_series:
        # if any generic disk usage column exists, use it for Feature Saving
        for col in cols:
            low = col.lower()
            if 'disk usage' in low or 'diskusage' in low or ('disk' in low and 'usage' in low):
                ser = pd.to_numeric(df[col], errors='coerce').astype(float)
                stage_series['Feature Saving'] = (col, ser.tolist())
                break

    if not stage_series:
        print(f"No stage columns found for resource '{resource}' in {csv_path}")
        return

    # create graphs dir
    graphs_dir = os.path.join(base_dir, 'graphs')
    os.makedirs(graphs_dir, exist_ok=True)

    # Plot: one y-axis, multiple lines (one per stage)
    fig_w = max(10, len(x_labels) * 0.35)
    fig, ax = plt.subplots(figsize=(fig_w, 5), dpi=200)
    ax.set_xlabel(f"APK (first {label_length} chars)")
    ax.set_xticks(x)
    ax.set_xticklabels(x_labels, rotation=60, ha='right', fontsize=7)

    lines = []
    labels = []
    color_cycle = plt.rcParams['axes.prop_cycle'].by_key().get('color', None)
    if not color_cycle:
        color_cycle = ['tab:blue', 'tab:orange', 'tab:green', 'tab:red', 'tab:purple']

    for i, (stage, (colname, series)) in enumerate(stage_series.items()):
        color = color_cycle[i % len(color_cycle)]
        arr = np.array(series, dtype=float)
        max_val = np.nanmax(arr) if np.isfinite(np.nanmax(arr)) else None
        max_label = f"{colname} (max={max_val:.2f})" if max_val is not None and np.isfinite(max_val) else f"{colname} (max=NA)"
        l, = ax.plot(x, series, marker='o', linestyle='--', color=color, label=max_label)
        lines.append(l)
        labels.append(f"{stage} - {max_label}")

    ax.set_ylabel(resource)
    if lines:
        ax.legend(lines, labels, loc='upper left', fontsize=9)

    plt.title(f"{sanitize_filename(os.path.basename(base_dir))} - {resource} by Stage")
    fig.tight_layout()

    img_name = f"resource-{sanitize_filename(resource)}.png"
    img_path = os.path.join(graphs_dir, img_name)
    plt.savefig(img_path, bbox_inches='tight', dpi=200)
    plt.close(fig)
    print(f"Saved resource-wise graph: {img_path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default=ROOT)
    parser.add_argument('--resources', nargs='+', default=['time', 'memory', 'disk', 'cpu'])
    parser.add_argument('--label-length', type=int, default=4)
    parser.add_argument('--stages', nargs='+', default=STAGES, help='optional override stages list')
    args = parser.parse_args()

    apk_order = read_class_order(CLASS_ORDER_PATH)
    csvs = find_output_csvs(args.root)
    if not csvs:
        print('No output.csv files found under', args.root)
        return
    for csv in csvs:
        for resource in args.resources:
            plot_resource_for_csv(csv, resource, args.stages, apk_order, label_length=args.label_length)

if __name__ == '__main__':
    main()
