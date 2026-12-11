#!/usr/bin/env python3
"""
Build a master CSV of CV values from a `papers_275` folder layout.

Expected layout:
  papers_275/
    <paper1>/
      <deviceA>/output_275.csv
      <deviceB>/output_275.csv
    <paper2>/
      <deviceA>/output_275.csv

Each `output_275.csv` contains 275 rows (55 APKs x 5 repeats). The script will
compute, for each APK and each numeric metric column, the Coefficient of Variation (CV)
across the 5 repeats, producing a master table with rows=APK and columns named
`{paper}_{device}_{metric}` (CV rounded to 2 decimals).

Usage:
  python scripts/build_master_cv.py --root ../papers_275 --out master_cv.csv

Options:
  --root   Path to papers_275 root (default ../papers_275)
  --out    Output CSV path (default master_cv.csv)
  --apk-id-column  Column name for APK id if not auto-detected
  --round  Number of decimals for CV (default 2)
  --verbose

"""

import os
import argparse
import pandas as pd
import numpy as np

APK_ID_CANDIDATES = ('apk name', 'apk_name', 'md5_hash')


def find_papers(root):
    out = []
    if not os.path.isdir(root):
        return out
    for name in os.listdir(root):
        p = os.path.join(root, name)
        if os.path.isdir(p):
            out.append(p)
    return sorted(out)


def find_output_csvs_recursive(paper_dir, filename='output_275.csv'):
    """Recursively find all files named `filename` under paper_dir.

    Return list of tuples (csv_path, device_label) where device_label is the
    relative path from paper_dir to the file's parent directory, sanitized.
    Example: paper_dir/.../apk/4gb/output_275.csv -> device label 'apk_4gb'
    """
    out = []
    for root, dirs, files in os.walk(paper_dir):
        if filename in files:
            csv_path = os.path.join(root, filename)
            rel = os.path.relpath(root, paper_dir)
            # sanitize rel into a device-like label
            device_label = rel.replace(os.path.sep, '_')
            if device_label == '.':
                device_label = 'root'
            out.append((csv_path, device_label))
    return sorted(out)


def detect_apk_col(df, provided=None):
    if provided and provided in df.columns:
        return provided
    for c in df.columns:
        if c.strip().lower() in APK_ID_CANDIDATES:
            return c
    return df.columns[0]


def build_metric_tables(csv_path, apk_col):
    df = pd.read_csv(csv_path)
    apk_col_name = detect_apk_col(df, apk_col)
    df[apk_col_name] = df[apk_col_name].astype(str)
    df[apk_col_name] = df[apk_col_name].str.lower().str.rstrip('.apk')
    # Group by APK id and keep the raw list per group. We assume repeats are contiguous but grouping is robust.
    groups = df.groupby(apk_col_name)
    # collect numeric columns
    numeric_cols = [c for c in df.columns if c != apk_col_name]
    # keep only numeric-like columns
    numeric_cols = [c for c in numeric_cols if pd.to_numeric(df[c], errors='coerce').notna().any()]
    tables = {}
    for m in numeric_cols:
        # build a DataFrame rows=apk, cols=repeats (we'll keep original order by group.cumcount)
        rows = []
        idxs = []
        for apk, g in groups:
            # coerce to numeric and ensure float dtype so np.nan can be padded into the array
            vals = pd.to_numeric(g[m], errors='coerce').astype(float).values
            rows.append(vals)
            idxs.append(apk)
        # find max length among groups (should be 5)
        if not rows:
            # no data for this metric
            continue
        maxlen = max(len(r) for r in rows)
        # pad with nan to rectangularize; arrays are float so NaN is allowed
        recs = [np.pad(r, (0, maxlen - len(r)), constant_values=np.nan) for r in rows]
        table = pd.DataFrame(recs, index=idxs)
        tables[m] = table
    return tables


def compute_cv_from_table(table):
    # table rows=apk, cols=repeats
    # compute mean and sample std (ddof=1) across axis=1 ignoring NaNs
    mean = table.mean(axis=1, skipna=True)
    std = table.std(axis=1, ddof=1, skipna=True)
    cv = std / mean
    return cv


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default=os.path.abspath(os.path.join(os.path.dirname(__file__), '../..', 'papers_275')))
    parser.add_argument('--out', default='scripts/stability_scripts/master_cv.csv')
    parser.add_argument('--apk-id-column', default=None)
    parser.add_argument('--filename', default='output_275.csv', help='Name of the per-device CSV file to search for')
    parser.add_argument('--order-file', default=None, help='CSV file whose column provides desired APK ordering (e.g., graphs/class_based_sorted.csv)')
    parser.add_argument('--order-column', default='md5_hash', help='Column name in order-file to use for APK ids; falls back to first column if missing')
    parser.add_argument('--round', type=int, default=2)
    parser.add_argument('--verbose', action='store_true')
    args = parser.parse_args()

    papers = find_papers(args.root)
    if not papers:
        print('No papers found under', args.root)
        return 1

    master = None
    # iterate papers and find any matching CSVs under each paper directory
    for paper_dir in papers:
        paper_name = os.path.basename(paper_dir)
        csvs = find_output_csvs_recursive(paper_dir, filename=args.filename)
        if not csvs:
            if args.verbose:
                print('No', args.filename, 'found under', paper_name)
            continue
        for csv_path, device_label in csvs:
            if args.verbose:
                print('Processing', csv_path)
            tables = build_metric_tables(csv_path, args.apk_id_column)
            # for each metric compute CV series and add to master with column name paper_device_metric
            for metric, table in tables.items():
                cv = compute_cv_from_table(table)
                colname = f"{paper_name}_{device_label}_{metric}"
                colname = colname.replace(' ', '_')
                # round
                cv = cv.round(args.round)
                cv.name = colname
                if master is None:
                    master = cv.to_frame()
                else:
                    master = master.join(cv, how='outer')

    if master is None:
        print('No numeric metrics found to compute CV')
        return 1
    # reorder master rows if requested
    if args.order_file:
        if os.path.exists(args.order_file):
            # try to read the order file and pick the desired column (or fall back to first)
            order_df = pd.read_csv(args.order_file)
            if args.order_column in order_df.columns:
                desired_raw = order_df[args.order_column].astype(str).tolist()
            else:
                # fall back to first column
                desired_raw = order_df.iloc[:, 0].astype(str).tolist()

            # normalize function to match apk ids robustly
            def norm(s):
                if pd.isna(s):
                    return ''
                s = str(s).strip()
                # remove trailing .apk if present
                if s.lower().endswith('.apk'):
                    s = s[:-4]
                # normalize to lower-case for robust matching
                return s.lower()

            desired_norm = [norm(x) for x in desired_raw]

            # build mapping of normalized master index to original index
            master_index_raw = [str(x) for x in master.index]
            master_norm_map = {}
            # avoid overwriting in case of duplicates; keep first seen
            for x in master_index_raw:
                k = norm(x)
                if k and k not in master_norm_map:
                    master_norm_map[k] = x

            # keep matched desired entries in order
            present = [master_norm_map[d] for d in desired_norm if d in master_norm_map]
            # append remaining master entries not in desired
            missing = [x for x in master_index_raw if norm(x) not in desired_norm]
            new_index = present + missing
            # diagnostics
            if args.verbose:
                matched_count = len(present)
                total_desired = len(desired_norm)
                total_master = len(master_index_raw)
                print(f'Order-file entries: {total_desired}; master APKs: {total_master}; matched: {matched_count}')
                if matched_count < total_desired:
                    # show some samples for debugging
                    missing_from_master = [d for d in desired_norm if d not in master_norm_map]
                    print('Some order-file ids were not found in master (sample up to 20):')
                    print('\n'.join(missing_from_master[:20]))
                if matched_count == 0:
                    print('Warning: no APK ids from order file matched master CV index; check --order-column and id formats')
            master = master.reindex(new_index)
        else:
            print('Order file not found:', args.order_file)
    # Calculate summary statistics for each column (metric) separately
    if master is not None:
        from scipy import stats
        
        # Calculate column-wise statistics
        cv_means = master.mean(skipna=True)
        cv_medians = master.median(skipna=True)
        cv_95th_percentiles = master.quantile(0.95, numeric_only=True)
        
        # Calculate 95% confidence intervals for the mean of each metric
        cv_ci_lower = pd.Series(index=master.columns, dtype=float)
        cv_ci_upper = pd.Series(index=master.columns, dtype=float)
        
        for col in master.columns:
            valid_data = master[col].dropna()
            if len(valid_data) > 1:
                # Calculate 95% confidence interval for the mean
                ci = stats.t.interval(0.95, len(valid_data)-1, 
                                    loc=valid_data.mean(), 
                                    scale=stats.sem(valid_data))
                cv_ci_lower[col] = ci[0]
                cv_ci_upper[col] = ci[1]
            else:
                cv_ci_lower[col] = cv_means[col]
                cv_ci_upper[col] = cv_means[col]
        
        if args.verbose:
            print(f'Added summary statistics for {len(master.columns)} metrics')
            print(f'  Mean CV range: {cv_means.min():.4f} to {cv_means.max():.4f}')
            print(f'  Median CV range: {cv_medians.min():.4f} to {cv_medians.max():.4f}')
            print(f'  95th percentile CV range: {cv_95th_percentiles.min():.4f} to {cv_95th_percentiles.max():.4f}')
            print(f'  95% CI lower bound range: {cv_ci_lower.min():.4f} to {cv_ci_lower.max():.4f}')
            print(f'  95% CI upper bound range: {cv_ci_upper.min():.4f} to {cv_ci_upper.max():.4f}')
        
        # Round to same precision as CV values
        cv_means = cv_means.round(args.round)
        cv_medians = cv_medians.round(args.round)
        cv_95th_percentiles = cv_95th_percentiles.round(args.round)
        cv_ci_lower = cv_ci_lower.round(args.round)
        cv_ci_upper = cv_ci_upper.round(args.round)
        
        # Add summary rows to the master DataFrame
        summary_rows = pd.DataFrame({
            col: [cv_means[col], cv_medians[col], cv_95th_percentiles[col], 
                  cv_ci_lower[col], cv_ci_upper[col]]
            for col in master.columns
        }, index=['CV_MEAN', 'CV_MEDIAN', 'CV_95TH_PERCENTILE', 'CV_95CI_LOWER', 'CV_95CI_UPPER'])
        
        # Append summary rows to master
        master = pd.concat([master, summary_rows])
    
    # write master
    master.index.name = 'apk'
    master.to_csv(args.out)
    print('Wrote master CV to', args.out)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
