#!/usr/bin/env python3
"""
Compute ICC(1,1) per metric across all APKs for reproducibility analysis.

For each numeric metric in each paper/device combination:
- Collect 5 repeats per APK across all APKs
- Compute ICC(1,1) showing how reproducible the metric is across repeats
- Output: icc_per_metric.csv with columns [paper, device, metric, icc, n_apks_used]

ICC(1,1) measures absolute agreement between single measurements,
perfect for assessing metric reproducibility across repeated runs.
"""

import pandas as pd
import numpy as np
import argparse
import sys
import os
from pathlib import Path
from typing import Tuple, Dict, Any
import warnings
try:
    import pingouin as pg
except ImportError:
    print("Error: pingouin library not found. Install with: pip install pingouin")
    sys.exit(1)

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

def compute_icc_1_1(data: pd.DataFrame) -> tuple:
    """
    Compute ICC(1,1) and associated t-statistic using Pingouin.
    
    Args:
        data: DataFrame with rows=subjects (APKs), columns=raters (repeats)
              All values must be numeric, NaN rows are dropped
    
    Returns:
        Tuple of (ICC(1,1) value, t-statistic) both between 0 and 1 (higher = more reproducible)
    """
    # Drop rows with any NaN values
    clean_data = data.dropna()
    
    if len(clean_data) < 2:
        return np.nan, np.nan
    
    n_subjects, n_raters = clean_data.shape
    
    if n_raters < 2:
        return np.nan, np.nan
    
    # Reshape to long format for Pingouin
    # Convert wide format (rows=APKs, cols=repeats) to long format
    long_data = []
    
    for apk_idx, (apk_id, row) in enumerate(clean_data.iterrows()):
        for repeat_idx, value in enumerate(row):
            long_data.append({
                'apk': apk_idx,  # subject ID (numeric for Pingouin)
                'repeat': repeat_idx,  # rater ID 
                'value': value  # measurement
            })
    
    df_long = pd.DataFrame(long_data)
    
    try:
        # Compute ICC using Pingouin
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            icc_result = pg.intraclass_corr(data=df_long, targets='apk', raters='repeat', ratings='value')
        
        # Extract ICC(1,1) - Type 'ICC1' for single measurement, absolute agreement
        icc1_rows = icc_result[icc_result['Type'] == 'ICC1']
        
        if len(icc1_rows) == 0:
            return np.nan, np.nan
            
        icc_value = icc1_rows['ICC'].iloc[0]
        
        # Extract confidence interval to calculate t-statistic
        ci_low = icc1_rows['CI95%'].iloc[0][0] if 'CI95%' in icc1_rows.columns else np.nan
        ci_high = icc1_rows['CI95%'].iloc[0][1] if 'CI95%' in icc1_rows.columns else np.nan
        
        # Handle potential NaN or inf values first
        if pd.isna(icc_value) or np.isinf(icc_value):
            return np.nan, -999  # -999 = UNUSABLE (no valid ICC)
        
        # Special cases for perfect or near-perfect reliability
        if icc_value >= 1.0:
            return float(icc_value), -888  # -888 = PERFECT (ICC = 1.0)
        elif icc_value >= 0.99:
            # Try to calculate t-stat, but mark as excellent if fails
            if not (pd.isna(ci_low) or pd.isna(ci_high)):
                se_icc = (ci_high - ci_low) / (2 * 1.96)  # Standard error
                if se_icc > 1e-10:  # Avoid division by very small numbers
                    t_stat = abs(icc_value) / se_icc
                    if not (pd.isna(t_stat) or np.isinf(t_stat)):
                        return float(icc_value), float(t_stat)
            return float(icc_value), -777  # -777 = EXCELLENT (ICC > 0.99, but t-stat unstable)
        
        # Calculate t-statistic for normal cases
        if not (pd.isna(ci_low) or pd.isna(ci_high)):
            se_icc = (ci_high - ci_low) / (2 * 1.96)  # Standard error
            if se_icc > 1e-10:  # Avoid division by very small numbers
                t_stat = abs(icc_value) / se_icc  # t-statistic for testing ICC ≠ 0
                if not (pd.isna(t_stat) or np.isinf(t_stat)):
                    return float(icc_value), float(t_stat)
        
        # Fallback: valid ICC but no reliable t-statistic
        return float(icc_value), -666  # -666 = VALID ICC but t-stat unavailable
        
    except Exception as e:
        # Fallback to NaN if Pingouin fails
        return np.nan, np.nan

def compute_rm_anova_pvalue(data: pd.DataFrame) -> tuple:
    """
    Compute repeated measures ANOVA p-value and F-statistic using Pingouin.
    Tests if the mean metric value is the same across all 5 repeated runs.
    
    Args:
        data: DataFrame with rows=subjects (APKs), columns=raters (repeats)
              All values must be numeric, NaN rows are dropped
    
    Returns:
        Tuple of (p-value, F-statistic) for the 'repeat' factor
    """
    # Drop rows with any NaN values
    clean_data = data.dropna()
    
    if len(clean_data) < 2:
        return np.nan, np.nan
    
    n_subjects, n_raters = clean_data.shape
    
    if n_raters < 2:
        return np.nan, np.nan
    
    # Reshape to long format for Pingouin RM-ANOVA
    long_data = []
    
    for apk_idx, (apk_id, row) in enumerate(clean_data.iterrows()):
        for repeat_idx, value in enumerate(row):
            long_data.append({
                'apk': apk_idx,  # subject ID (numeric for Pingouin)
                'repeat': repeat_idx + 1,  # repeat number (1, 2, 3, 4, 5)
                'value': value  # measurement
            })
    
    df_long = pd.DataFrame(long_data)
    
    try:
        # Compute repeated measures ANOVA using Pingouin
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            aov_result = pg.rm_anova(data=df_long, dv='value', within='repeat', subject='apk')
        
        # Extract p-value and F-statistic for the 'repeat' factor
        repeat_rows = aov_result[aov_result['Source'] == 'repeat']
        
        if len(repeat_rows) == 0:
            return np.nan, np.nan
            
        p_value = repeat_rows['p-unc'].iloc[0]  # uncorrected p-value
        f_stat = repeat_rows['F'].iloc[0]  # F-statistic
        
        # Handle potential NaN or inf values
        if pd.isna(p_value) or np.isinf(p_value):
            p_value = np.nan
        if pd.isna(f_stat) or np.isinf(f_stat):
            f_stat = np.nan
            
        return float(p_value), float(f_stat)
        
    except Exception as e:
        # Fallback to NaN if Pingouin fails
        return np.nan, np.nan

def compute_friedman_test(data: pd.DataFrame) -> tuple:
    """
    Compute Friedman test statistic and p-value using SciPy.
    Non-parametric alternative to RM-ANOVA for testing systematic differences across runs.
    
    Args:
        data: DataFrame with rows=subjects (APKs), columns=raters (repeats)
              All values must be numeric, NaN rows are dropped
    
    Returns:
        Tuple of (p-value, chi2-statistic) for the Friedman test
    """
    # Drop rows with any NaN values
    clean_data = data.dropna()
    
    if len(clean_data) < 2:
        return np.nan, np.nan
    
    n_subjects, n_raters = clean_data.shape
    
    if n_raters < 3:  # Friedman test needs at least 3 groups
        return np.nan, np.nan
    
    try:
        # Prepare data for Friedman test - need groups as separate arrays
        groups = []
        for col in clean_data.columns:
            groups.append(clean_data[col].values)
        
        # Compute Friedman test using SciPy
        from scipy import stats
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            friedman_stat, p_value = stats.friedmanchisquare(*groups)
        
        # Handle potential NaN or inf values
        if pd.isna(p_value) or np.isinf(p_value):
            p_value = np.nan
        if pd.isna(friedman_stat) or np.isinf(friedman_stat):
            friedman_stat = np.nan
            
        return float(p_value), float(friedman_stat)
        
    except Exception as e:
        # Fallback to NaN if test fails
        return np.nan, np.nan

def collect_apk_repeats(file_path: Path) -> tuple:
    """
    Load CSV and reshape from long format (275 rows) to wide format for ICC.
    
    Returns:
        Tuple of (metric_data_dict, min_max_stats_dict) where:
        - metric_data_dict: DataFrame with rows=APKs, columns=repeat_1 through repeat_5
        - min_max_stats_dict: Dict with 'min' and 'max' values across all repeats for each metric
        Only numeric columns are included
    """
    try:
        df = pd.read_csv(file_path)
    except Exception as e:
        print(f"Error reading {file_path}: {e}")
        return pd.DataFrame()
    
    if df.empty:
        return {}, {}
    
    # Identify APK ID column (first non-numeric or 'id' if exists)
    id_col = None
    for col in df.columns:
        if col.lower() in ['id', 'apk_id', 'apk', 'hash', 'md5']:
            id_col = col
            break
        elif df[col].dtype == 'object':
            id_col = col
            break
    
    if id_col is None:
        print(f"Warning: No APK ID column found in {file_path}")
        return {}, {}
    
    # Get numeric columns only
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    
    if not numeric_cols:
        print(f"Warning: No numeric columns found in {file_path}")
        return {}, {}
    
    # Normalize APK IDs (remove .apk suffix, lowercase)
    df[id_col] = df[id_col].astype(str).str.lower().str.replace(r'\.apk$', '', regex=True)
    
    # Group by APK and create repeat columns
    result_data = {}
    
    for apk_id, group in df.groupby(id_col):
        # Sort by index to ensure consistent repeat numbering
        group_sorted = group.sort_index()
        
        # Expected: exactly 5 repeats per APK
        if len(group_sorted) != 5:
            print(f"Warning: APK {apk_id} has {len(group_sorted)} repeats, expected 5")
            continue
        
        # Store each repeat as a column
        for repeat_idx, (_, row) in enumerate(group_sorted.iterrows(), 1):
            col_name = f"repeat_{repeat_idx}"
            if apk_id not in result_data:
                result_data[apk_id] = {}
            
            # Store all numeric values for this repeat
            for metric in numeric_cols:
                metric_col = f"{metric}_{col_name}"
                result_data[apk_id][metric_col] = row[metric]
    
    if not result_data:
        return {}, {}
    
    # Convert to DataFrame
    wide_df = pd.DataFrame.from_dict(result_data, orient='index')
    
    # Reorganize by metric (each metric gets its own repeat_1...repeat_5 columns)
    final_data = {}
    min_max_stats = {}
    
    for metric in numeric_cols:
        metric_repeats = {}
        
        for repeat_num in range(1, 6):
            repeat_col = f"{metric}_repeat_{repeat_num}"
            if repeat_col in wide_df.columns:
                metric_repeats[f"repeat_{repeat_num}"] = wide_df[repeat_col]
        
        if metric_repeats:
            metric_df = pd.DataFrame(metric_repeats)
            final_data[metric] = metric_df
            
            # Calculate min/max across all repeats for this metric
            all_values = metric_df.values.flatten()
            valid_values = all_values[~pd.isna(all_values)]
            
            if len(valid_values) > 0:
                min_max_stats[metric] = {
                    'min_value': float(np.min(valid_values)),
                    'max_value': float(np.max(valid_values))
                }
            else:
                min_max_stats[metric] = {
                    'min_value': np.nan,
                    'max_value': np.nan
                }
    
    return final_data, min_max_stats

def main():
    parser = argparse.ArgumentParser(
        description="Compute ICC(1,1) per metric across APKs for reproducibility analysis",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Requirements:
    pip install pingouin

Example:
    python compute_icc_per_metric.py --root papers_275 --out icc_per_metric.csv --verbose

Output columns:
    paper: dataset name
    device: device type (apk/server/termux) 
    metric: numeric column name
    icc: ICC(1,1) value (0-1, higher = more reproducible)
    icc_t_stat: t-statistic for ICC significance test 
                (positive = normal t-stat, -888 = PERFECT ICC=1.0, -777 = EXCELLENT ICC>0.99, 
                 -666 = valid ICC but t-stat unavailable, -999 = unusable data)
    rm_anova_pval: Repeated measures ANOVA p-value (0-1, higher = less systematic bias)
    rm_anova_f_stat: F-statistic for RM-ANOVA (higher = more systematic difference)
    friedman_pval: Friedman test p-value (0-1, non-parametric alternative to RM-ANOVA)
    friedman_stat: Friedman chi-squared statistic (higher = more systematic difference)
    min_value: Minimum value across all 5 repeats and 55 APKs
    max_value: Maximum value across all 5 repeats and 55 APKs
    n_apks_used: number of APKs with complete data used in calculation
        """)
    
    parser.add_argument('--root', type=str, required=True,
                        help='Root directory containing papers_275/<paper>/<device>/output_275.csv')
    parser.add_argument('--filename', type=str, default='output_275.csv',
                        help='CSV filename to look for in each device folder')
    parser.add_argument('--out', type=str, default='icc_per_metric.csv',
                        help='Output CSV filename')
    parser.add_argument('--verbose', action='store_true',
                        help='Print detailed progress information')
    
    args = parser.parse_args()
    
    root_path = Path(args.root)
    if not root_path.exists():
        print(f"Error: Root path {root_path} does not exist")
        sys.exit(1)
    
    results = []
    
    # Find all paper directories
    paper_dirs = [d for d in root_path.iterdir() if d.is_dir()]
    
    # Process each paper directory recursively
    for paper_dir in sorted(paper_dirs):
        paper_name = paper_dir.name
        csvs = find_output_csvs_recursive(str(paper_dir), filename=args.filename)
        
        if not csvs:
            if args.verbose:
                print(f"No {args.filename} files found under {paper_name}")
            continue
            
        for csv_path, device_label in csvs:
            file_path = Path(csv_path)
            
            if args.verbose:
                print(f"Processing: {paper_name}/{device_label}")
            
            # Load and reshape data for ICC calculation
            metric_data, min_max_stats = collect_apk_repeats(file_path)
            
            if not metric_data:
                if args.verbose:
                    print(f"  No data collected from {file_path}")
                continue
            
            # Compute ICC for each metric
            for metric_name, repeats_df in metric_data.items():
                if args.verbose:
                    print(f"  Metric: {metric_name}, APKs: {len(repeats_df)}")
                
                # Compute ICC(1,1) and its t-statistic
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    icc_value, icc_t_stat = compute_icc_1_1(repeats_df)
                
                # Compute repeated measures ANOVA p-value and F-statistic
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    rm_anova_pval, rm_anova_f_stat = compute_rm_anova_pvalue(repeats_df)
                
                # Compute Friedman test (non-parametric alternative)
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    friedman_pval, friedman_stat = compute_friedman_test(repeats_df)
                
                # Get min/max values for this metric
                min_val = min_max_stats.get(metric_name, {}).get('min_value', np.nan)
                max_val = min_max_stats.get(metric_name, {}).get('max_value', np.nan)
                
                results.append({
                    'paper': paper_name,
                    'device': device_label, 
                    'metric': metric_name,
                    'icc': round(icc_value, 4) if not np.isnan(icc_value) else np.nan,
                    'icc_t_stat': icc_t_stat if icc_t_stat > 0 else icc_t_stat,  # Keep special codes as-is
                    'rm_anova_pval': round(rm_anova_pval, 4) if not np.isnan(rm_anova_pval) else np.nan,
                    'rm_anova_f_stat': round(rm_anova_f_stat, 4) if not np.isnan(rm_anova_f_stat) else np.nan,
                    'friedman_pval': round(friedman_pval, 4) if not np.isnan(friedman_pval) else np.nan,
                    'friedman_stat': round(friedman_stat, 4) if not np.isnan(friedman_stat) else np.nan,
                    'min_value': round(min_val, 4) if not np.isnan(min_val) else np.nan,
                    'max_value': round(max_val, 4) if not np.isnan(max_val) else np.nan,
                    'n_apks_used': len(repeats_df.dropna())
                })
                
                if args.verbose:
                    t_display = f"{icc_t_stat:.4f}" if icc_t_stat > 0 else {
                        -888: "PERFECT", -777: "EXCELLENT", -666: "NO_TSTAT", -999: "UNUSABLE"
                    }.get(icc_t_stat, "UNKNOWN")
                    print(f"    ICC(1,1): {icc_value:.4f}, t-stat: {t_display}, RM-ANOVA p: {rm_anova_pval:.4f}, F-stat: {rm_anova_f_stat:.4f}")
                    print(f"    Friedman p: {friedman_pval:.4f}, chi-sq: {friedman_stat:.4f}")
                    print(f"    Range: [{min_val:.4f}, {max_val:.4f}], APKs used: {len(repeats_df.dropna())}")
    
    if not results:
        print("Error: No ICC values computed")
        sys.exit(1)
    
    # Save results
    results_df = pd.DataFrame(results)
    results_df.to_csv(args.out, index=False)
    
    print(f"\nICC per metric analysis complete:")
    print(f"  Combinations processed: {len(results_df)}")
    print(f"  Unique papers: {results_df['paper'].nunique()}")
    print(f"  Unique devices: {results_df['device'].nunique()}")
    print(f"  Unique metrics: {results_df['metric'].nunique()}")
    print(f"  Mean ICC: {results_df['icc'].mean():.4f}")
    print(f"  Mean ICC t-statistic: {results_df['icc_t_stat'].mean():.4f}")
    print(f"  Mean RM-ANOVA p-value: {results_df['rm_anova_pval'].mean():.4f}")
    print(f"  Mean RM-ANOVA F-statistic: {results_df['rm_anova_f_stat'].mean():.4f}")
    print(f"  Mean Friedman p-value: {results_df['friedman_pval'].mean():.4f}")
    print(f"  Mean Friedman chi-squared: {results_df['friedman_stat'].mean():.4f}")
    print(f"  Results saved to: {args.out}")
    
    # Show top/bottom metrics by ICC
    if len(results_df) > 0:
        print(f"\nMost reproducible metrics (highest ICC):")
        top_icc = results_df.nlargest(5, 'icc')[['metric', 'paper', 'device', 'icc', 'friedman_pval', 'min_value', 'max_value']]
        for _, row in top_icc.iterrows():
            print(f"  {row['metric']} ({row['paper']}/{row['device']}): ICC={row['icc']:.4f}, Friedman p={row['friedman_pval']:.4f}, range=[{row['min_value']:.2f}, {row['max_value']:.2f}]")
        
        print(f"\nLeast reproducible metrics (lowest ICC):")
        bottom_icc = results_df.nsmallest(5, 'icc')[['metric', 'paper', 'device', 'icc', 'friedman_pval', 'min_value', 'max_value']]
        for _, row in bottom_icc.iterrows():
            print(f"  {row['metric']} ({row['paper']}/{row['device']}): ICC={row['icc']:.4f}, Friedman p={row['friedman_pval']:.4f}, range=[{row['min_value']:.2f}, {row['max_value']:.2f}]")

if __name__ == "__main__":
    main()