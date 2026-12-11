#!/usr/bin/env python3
"""
ICC Analysis with Smart Data Cleaning - treats zero values as missing data during calculations.

This script computes Intraclass Correlation Coefficient (ICC) for each metric 
across APK performance measurements, treating zero values as missing data rather 
than removing entire APKs. This preserves more data while avoiding artifacts from 
non-functioning sensors.

Key improvements over aggressive cleaning:
- Zero values are treated as NaN during statistical calculations
- APKs are retained even if some measurements are zero
- More data preserved for analysis
- Better handling of sensor failures

Usage:
    python compute_icc_per_metric_smart_clean.py --root papers_275 --out icc_smart_clean.csv --verbose
"""

import argparse
import warnings
import os
from pathlib import Path
import pandas as pd
import numpy as np
import pingouin as pg
from scipy import stats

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

def smart_clean_zeros(data: pd.DataFrame) -> pd.DataFrame:
    """
    Convert zero values to NaN (missing data) while preserving the DataFrame structure.
    This treats zeros as missing measurements rather than removing entire APKs.
    
    Args:
        data: DataFrame with rows=subjects (APKs), columns=raters (repeats)
    
    Returns:
        DataFrame with zeros converted to NaN
    """
    # Convert 0.0 values to NaN, keeping the same structure
    cleaned = data.replace(0.0, np.nan)
    return cleaned

def compute_icc_1_1(data: pd.DataFrame) -> tuple:
    """
    Compute ICC(1,1) using Pingouin with smart zero handling.
    Zero values are treated as missing data (NaN).
    
    Args:
        data: DataFrame with rows=subjects (APKs), columns=raters (repeats)
              Zero values are converted to NaN before analysis
    
    Returns:
        Tuple of (ICC value, t-statistic) for ICC(1,1) model
        Special t-statistic codes:
        - Positive number: normal t-statistic  
        - -888: PERFECT (ICC = 1.0)
        - -777: EXCELLENT (ICC > 0.99)
        - -666: Valid ICC but t-statistic unavailable
        - -999: Unusable data (insufficient variance)
    """
    # Smart clean: convert zeros to NaN
    clean_data = smart_clean_zeros(data)
    
    # Remove APKs that have no valid measurements (all NaN)
    clean_data = clean_data.dropna(how='all')
    
    # Need at least 2 APKs and each APK needs at least 2 measurements
    valid_apks = clean_data.dropna(thresh=2)  # At least 2 non-NaN values per APK
    
    if len(valid_apks) < 2:
        return np.nan, -999
    
    # Convert to long format for Pingouin (exclude NaN values)
    long_data = []
    for apk_idx, row in valid_apks.iterrows():
        for repeat_idx, value in enumerate(row):
            if not pd.isna(value):  # Only include non-NaN values
                long_data.append({
                    'targets': apk_idx,  # subject ID (APK)
                    'raters': repeat_idx + 1,  # repeat number (1, 2, 3, 4, 5)
                    'ratings': value  # measurement
                })
    
    if len(long_data) < 10:  # Need reasonable amount of data for ICC
        return np.nan, -999
    
    df_long = pd.DataFrame(long_data)
    
    try:
        # Compute ICC using Pingouin
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            icc_result = pg.intraclass_corr(data=df_long, targets='targets', raters='raters', ratings='ratings')
        
        # Extract ICC(1,1) - "Single raters absolute"
        icc_1_1_rows = icc_result[icc_result['Type'] == 'ICC1']
        
        if len(icc_1_1_rows) == 0:
            return np.nan, -999
            
        icc_value = icc_1_1_rows['ICC'].iloc[0]
        
        # Handle perfect or near-perfect ICC cases
        if icc_value >= 1.0:
            return 1.0, -888  # PERFECT
        elif icc_value > 0.99:
            return icc_value, -777  # EXCELLENT
        
        # Try to extract t-statistic from confidence interval
        ci_lower = icc_1_1_rows['CI95%'].iloc[0][0] if not pd.isna(icc_1_1_rows['CI95%'].iloc[0]).any() else np.nan
        ci_upper = icc_1_1_rows['CI95%'].iloc[0][1] if not pd.isna(icc_1_1_rows['CI95%'].iloc[0]).any() else np.nan
        
        # Approximate t-statistic from CI (assuming normal distribution)
        if not np.isnan(ci_lower) and not np.isnan(ci_upper):
            se = (ci_upper - ci_lower) / (2 * 1.96)  # 95% CI ≈ mean ± 1.96*SE
            if se > 0:
                t_stat = icc_value / se
                return float(icc_value), float(t_stat)
        
        # If t-statistic unavailable but ICC is valid
        if not np.isnan(icc_value):
            return float(icc_value), -666  # NO_TSTAT
            
        return np.nan, -999  # UNUSABLE
        
    except Exception as e:
        # Fallback to NaN if Pingouin fails
        return np.nan, -999

def compute_rm_anova_pvalue(data: pd.DataFrame) -> tuple:
    """
    Compute repeated measures ANOVA p-value and F-statistic with smart zero handling.
    Zero values are treated as missing data (NaN).
    
    Args:
        data: DataFrame with rows=subjects (APKs), columns=raters (repeats)
              Zero values are converted to NaN before analysis
    
    Returns:
        Tuple of (p-value, F-statistic) for the repeated measures ANOVA
    """
    # Smart clean: convert zeros to NaN
    clean_data = smart_clean_zeros(data)
    
    # Remove APKs that have no valid measurements
    clean_data = clean_data.dropna(how='all')
    
    # Need APKs with at least 2 measurements
    valid_apks = clean_data.dropna(thresh=2)
    
    if len(valid_apks) < 2:
        return np.nan, np.nan
    
    # Convert to long format for Pingouin RM-ANOVA (exclude NaN values)
    long_data = []
    for apk_idx, row in valid_apks.iterrows():
        for repeat_idx, value in enumerate(row):
            if not pd.isna(value):  # Only include non-NaN values
                long_data.append({
                    'apk': apk_idx,  # subject ID (numeric for Pingouin)
                    'repeat': repeat_idx + 1,  # repeat number (1, 2, 3, 4, 5)
                    'value': value  # measurement
                })
    
    if len(long_data) < 10:
        return np.nan, np.nan
    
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
    Compute Friedman test with smart zero handling.
    Zero values are treated as missing data (NaN).
    
    Args:
        data: DataFrame with rows=subjects (APKs), columns=raters (repeats)
              Zero values are converted to NaN before analysis
    
    Returns:
        Tuple of (p-value, chi2-statistic) for the Friedman test
    """
    # Smart clean: convert zeros to NaN
    clean_data = smart_clean_zeros(data)
    
    # For Friedman test, we need complete cases (no missing values)
    # Remove APKs with any missing measurements for this specific test
    complete_cases = clean_data.dropna()
    
    if len(complete_cases) < 2:
        return np.nan, np.nan
    
    n_subjects, n_raters = complete_cases.shape
    
    if n_raters < 3:  # Friedman test needs at least 3 groups
        return np.nan, np.nan
    
    try:
        # Prepare data for Friedman test - need groups as separate arrays
        groups = []
        for col in complete_cases.columns:
            groups.append(complete_cases[col].values)
        
        # Compute Friedman test using SciPy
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

def collect_apk_repeats_smart_clean(file_path: Path) -> tuple:
    """
    Load CSV and reshape from long format (275 rows) to wide format for ICC.
    Apply smart cleaning: keep all APKs but track data quality.
    
    Returns:
        Tuple of (metric_data_dict, min_max_stats_dict, data_quality_dict):
        - metric_data_dict: {metric_name: DataFrame(APKs x repeats)} - with zeros as NaN
        - min_max_stats_dict: {metric_name: {'min_value': float, 'max_value': float}} - from NON-ZERO data
        - data_quality_dict: {metric_name: {'total_apks': int, 'valid_measurements': int, 'zero_measurements': int}}
    """
    try:
        df = pd.read_csv(file_path)
        print(f"    Loaded {len(df)} rows from {file_path}")
    except Exception as e:
        print(f"    Error loading {file_path}: {e}")
        return {}, {}, {}
    
    # Check if we have the expected APK Name column
    if 'APK Name' not in df.columns:
        print(f"    Error: 'APK Name' column not found. Available columns: {list(df.columns)}")
        return {}, {}, {}
    
    # Add repeat number for each APK (1, 2, 3, 4, 5)
    df['repeat'] = df.groupby('APK Name').cumcount() + 1
    
    # Identify numeric columns (exclude 'APK Name' and 'repeat')
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    exclude_cols = ['repeat']
    metric_cols = [col for col in numeric_cols if col not in exclude_cols]
    
    if len(metric_cols) == 0:
        print(f"    No numeric metric columns found")
        return {}, {}, {}
    
    metric_data = {}
    min_max_stats = {}
    data_quality = {}
    
    for metric in metric_cols:
        try:
            # Pivot to wide format: rows=APK Name, columns=repeat, values=metric
            wide_df = df.pivot(index='APK Name', columns='repeat', values=metric)
            
            # Count zeros and valid measurements BEFORE cleaning
            total_measurements = wide_df.count().sum()  # Non-NaN measurements
            zero_measurements = (wide_df == 0.0).sum().sum()  # Zero measurements
            valid_measurements = total_measurements - zero_measurements  # Non-zero, non-NaN measurements
            
            # Compute min/max from NON-ZERO data only
            non_zero_values = df[df[metric] != 0.0][metric].dropna()
            if len(non_zero_values) > 0:
                min_max_stats[metric] = {
                    'min_value': float(non_zero_values.min()),
                    'max_value': float(non_zero_values.max())
                }
            else:
                min_max_stats[metric] = {'min_value': np.nan, 'max_value': np.nan}
            
            # Store data quality information
            data_quality[metric] = {
                'total_apks': len(wide_df),
                'valid_measurements': int(valid_measurements),
                'zero_measurements': int(zero_measurements),
                'zero_percentage': round(100 * zero_measurements / total_measurements, 1) if total_measurements > 0 else 0
            }
            
            print(f"    Metric '{metric}': {len(wide_df)} APKs, {valid_measurements} valid measurements, {zero_measurements} zeros ({data_quality[metric]['zero_percentage']}%)")
            
            # Always store the data (smart cleaning happens during statistical analysis)
            metric_data[metric] = wide_df
                
        except Exception as e:
            print(f"    Error processing metric '{metric}': {e}")
            continue
    
    return metric_data, min_max_stats, data_quality

def process_paper_device_smart_clean_file(file_path: Path, paper_name: str, device_name: str, args) -> list:
    """
    Process a single output_275.csv file with smart zero handling.
    """
    if not file_path.exists():
        print(f"Skip: {file_path} (not found)")
        return []
    
    print(f"Processing: {paper_name}/{device_name} (smart zero handling)")
    
    # Collect APK repeats data with smart cleaning
    metric_data, min_max_stats, data_quality = collect_apk_repeats_smart_clean(file_path)
    
    if not metric_data:
        print(f"  No valid metrics found")
        return []
    
    results = []
    
    for metric_name, repeats_df in metric_data.items():
        print(f"  Metric: {metric_name}, APKs: {len(repeats_df)}")
        
        # Compute ICC(1,1) and t-statistic (zeros treated as missing)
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
        
        # Get min/max values and data quality info
        min_val = min_max_stats.get(metric_name, {}).get('min_value', np.nan)
        max_val = min_max_stats.get(metric_name, {}).get('max_value', np.nan)
        quality_info = data_quality.get(metric_name, {})
        
        # Count effective sample size (APKs with at least 2 valid measurements)
        smart_cleaned = smart_clean_zeros(repeats_df)
        effective_apks = len(smart_cleaned.dropna(thresh=2))
        
        results.append({
            'paper': paper_name,
            'device': device_name, 
            'metric': metric_name,
            'icc': round(icc_value, 4) if not np.isnan(icc_value) else np.nan,
            'icc_t_stat': icc_t_stat if icc_t_stat > 0 else icc_t_stat,  # Keep special codes as-is
            'rm_anova_pval': round(rm_anova_pval, 4) if not np.isnan(rm_anova_pval) else np.nan,
            'rm_anova_f_stat': round(rm_anova_f_stat, 4) if not np.isnan(rm_anova_f_stat) else np.nan,
            'friedman_pval': round(friedman_pval, 4) if not np.isnan(friedman_pval) else np.nan,
            'friedman_stat': round(friedman_stat, 4) if not np.isnan(friedman_stat) else np.nan,
            'min_value': round(min_val, 4) if not np.isnan(min_val) else np.nan,
            'max_value': round(max_val, 4) if not np.isnan(max_val) else np.nan,
            'total_apks': quality_info.get('total_apks', 0),
            'effective_apks': effective_apks,
            'valid_measurements': quality_info.get('valid_measurements', 0),
            'zero_measurements': quality_info.get('zero_measurements', 0),
            'zero_percentage': quality_info.get('zero_percentage', 0)
        })
        
        if args.verbose:
            t_display = f"{icc_t_stat:.4f}" if icc_t_stat > 0 else {
                -888: "PERFECT", -777: "EXCELLENT", -666: "NO_TSTAT", -999: "UNUSABLE"
            }.get(icc_t_stat, "UNKNOWN")
            print(f"    ICC(1,1): {icc_value:.4f}, t-stat: {t_display}, RM-ANOVA p: {rm_anova_pval:.4f}, F-stat: {rm_anova_f_stat:.4f}")
            print(f"    Friedman p: {friedman_pval:.4f}, chi-sq: {friedman_stat:.4f}")
            print(f"    Range: [{min_val:.4f}, {max_val:.4f}] (non-zero), Effective APKs: {effective_apks}/{quality_info.get('total_apks', 0)}, Zeros: {quality_info.get('zero_percentage', 0)}%")
    
    return results

def main():
    parser = argparse.ArgumentParser(description="""
Compute ICC per metric with smart zero handling.

This script treats zero values as missing data during statistical calculations,
rather than removing entire APKs. This preserves more data while avoiding
artifacts from non-functioning sensors.

Smart cleaning approach:
- Zeros are converted to NaN (missing data) during calculations
- APKs are retained even if some measurements are zero
- Statistics computed using available (non-zero) measurements
- Data quality metrics track zero percentages

Output columns:
    paper: dataset name
    device: device type (apk/server/termux) 
    metric: numeric column name
    icc: ICC(1,1) value (0-1, higher = more reproducible)
    icc_t_stat: t-statistic for ICC significance test 
    rm_anova_pval: Repeated measures ANOVA p-value
    rm_anova_f_stat: F-statistic for RM-ANOVA
    friedman_pval: Friedman test p-value (non-parametric)
    friedman_stat: Friedman chi-squared statistic
    min_value: Minimum NON-ZERO value across measurements
    max_value: Maximum NON-ZERO value across measurements  
    total_apks: Total number of APKs in dataset
    effective_apks: Number of APKs with sufficient valid data for analysis
    valid_measurements: Count of non-zero measurements
    zero_measurements: Count of zero measurements
    zero_percentage: Percentage of measurements that are zero
    """, formatter_class=argparse.RawDescriptionHelpFormatter)
    
    parser.add_argument('--root', type=Path, required=True,
                        help='Root directory containing paper subdirectories')
    parser.add_argument('--out', type=str, default='icc_smart_clean.csv',
                        help='Output CSV filename (default: icc_smart_clean.csv)')
    parser.add_argument('--verbose', action='store_true',
                        help='Print detailed progress information')
    
    args = parser.parse_args()
    
    if not args.root.exists():
        print(f"Error: Root directory {args.root} does not exist")
        return 1
    
    print(f"Starting ICC analysis with smart zero handling...")
    print(f"Root directory: {args.root}")
    print(f"Output file: {args.out}")
    print(f"Smart cleaning: Convert zeros to missing data, preserve APKs")
    print()
    
    # Find all paper directories
    paper_dirs = [d for d in args.root.iterdir() if d.is_dir()]
    
    all_results = []
    
    # Process each paper directory recursively
    for paper_dir in sorted(paper_dirs):
        paper_name = paper_dir.name
        csvs = find_output_csvs_recursive(str(paper_dir))
        
        if not csvs:
            if args.verbose:
                print(f"No output_275.csv files found under {paper_name}")
            continue
            
        for csv_path, device_label in csvs:
            results = process_paper_device_smart_clean_file(Path(csv_path), paper_name, device_label, args)
            all_results.extend(results)
    
    if not all_results:
        print("No valid results found!")
        return 1
    
    # Convert to DataFrame and save
    results_df = pd.DataFrame(all_results)
    results_df.to_csv(args.out, index=False)
    
    # Print summary statistics
    print(f"\nICC per metric analysis complete (smart zero handling):")
    print(f"  Combinations processed: {len(results_df)}")
    print(f"  Unique papers: {results_df['paper'].nunique()}")
    print(f"  Unique devices: {results_df['device'].nunique()}")
    print(f"  Unique metrics: {results_df['metric'].nunique()}")
    print(f"  Mean ICC: {results_df['icc'].mean():.4f}")
    print(f"  Mean zero percentage: {results_df['zero_percentage'].mean():.1f}%")
    print(f"  Mean effective APKs: {results_df['effective_apks'].mean():.1f}/{results_df['total_apks'].mean():.1f}")
    print(f"  Results saved to: {args.out}")
    
    # Show metrics with highest zero percentages
    if len(results_df) > 0:
        print(f"\\nMetrics with highest zero percentages:")
        high_zeros = results_df.nlargest(5, 'zero_percentage')[['metric', 'paper', 'device', 'zero_percentage', 'effective_apks', 'icc']]
        for _, row in high_zeros.iterrows():
            print(f"  {row['metric']} ({row['paper']}/{row['device']}): {row['zero_percentage']:.1f}% zeros, {row['effective_apks']} effective APKs, ICC={row['icc']:.4f}")
        
        print(f"\\nMost reproducible metrics (highest ICC with <50% zeros):")
        good_metrics = results_df[results_df['zero_percentage'] < 50].nlargest(5, 'icc')[['metric', 'paper', 'device', 'icc', 'zero_percentage', 'effective_apks']]
        for _, row in good_metrics.iterrows():
            print(f"  {row['metric']} ({row['paper']}/{row['device']}): ICC={row['icc']:.4f}, {row['zero_percentage']:.1f}% zeros, {row['effective_apks']} APKs")
    
    return 0

if __name__ == "__main__":
    exit(main())