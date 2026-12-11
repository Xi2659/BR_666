#!/usr/bin/env python3
"""
ICC Analysis with Data Cleaning - removes zero values before statistical analysis.

This script computes Intraclass Correlation Coefficient (ICC) for each metric 
across APK performance measurements, but first removes all zero values to focus 
on metrics that actually vary. Includes comprehensive statistical analysis:
- ICC(1,1) for reliability assessment  
- t-statistics for significance testing
- Repeated measures ANOVA for systematic bias detection
- Friedman test (non-parametric alternative)
- Min/max ranges for data quality assessment

The cleaning process removes any measurement rows where the value is exactly 0.0,
which helps eliminate:
- Non-functioning sensors (temperature = 0)
- Initialization artifacts 
- Missing measurements coded as zero
- Constant baseline values

Usage:
    python compute_icc_per_metric_cleaned.py --root papers_275 --out icc_cleaned.csv --verbose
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

def compute_icc_1_1(data: pd.DataFrame) -> tuple:
    """
    Compute ICC(1,1) using Pingouin and extract t-statistic.
    
    Args:
        data: DataFrame with rows=subjects (APKs), columns=raters (repeats)
              All values must be numeric, NaN rows are dropped
    
    Returns:
        Tuple of (ICC value, t-statistic) for ICC(1,1) model
        Special t-statistic codes:
        - Positive number: normal t-statistic  
        - -888: PERFECT (ICC = 1.0)
        - -777: EXCELLENT (ICC > 0.99)
        - -666: Valid ICC but t-statistic unavailable
        - -999: Unusable data (insufficient variance)
    """
    # Drop rows with any NaN values
    clean_data = data.dropna()
    
    if len(clean_data) < 2:
        return np.nan, -999
    
    # Convert to long format for Pingouin
    long_data = []
    for apk_idx, row in clean_data.iterrows():
        for repeat_idx, value in enumerate(row):
            long_data.append({
                'targets': apk_idx,  # subject ID (APK)
                'raters': repeat_idx + 1,  # repeat number (1, 2, 3, 4, 5)
                'ratings': value  # measurement
            })
    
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
    Compute repeated measures ANOVA p-value and F-statistic using Pingouin.
    Tests for systematic differences across the 5 repeat measurements.
    
    Args:
        data: DataFrame with rows=subjects (APKs), columns=raters (repeats)
              All values must be numeric, NaN rows are dropped
    
    Returns:
        Tuple of (p-value, F-statistic) for the repeated measures ANOVA
    """
    # Drop rows with any NaN values
    clean_data = data.dropna()
    
    if len(clean_data) < 2:
        return np.nan, np.nan
    
    # Convert to long format for Pingouin RM-ANOVA
    long_data = []
    for apk_idx, row in clean_data.iterrows():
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

def clean_zero_values(data: pd.DataFrame) -> pd.DataFrame:
    """
    Remove all rows where any measurement is exactly 0.0.
    This helps focus analysis on metrics that actually vary.
    
    Args:
        data: DataFrame with rows=subjects (APKs), columns=raters (repeats)
    
    Returns:
        Cleaned DataFrame with zero-containing rows removed
    """
    # Remove rows where any column has exactly 0.0
    cleaned = data[(data != 0.0).all(axis=1)]
    return cleaned

def collect_apk_repeats_cleaned(file_path: Path) -> tuple:
    """
    Load CSV and reshape from long format (275 rows) to wide format for ICC.
    Apply zero-value cleaning to focus on meaningful measurements.
    
    The CSV format is: APK Name, metric1, metric2, ...
    With 55 unique APKs × 5 repeats = 275 rows total.
    
    Returns:
        Tuple of (metric_data_dict, min_max_stats_dict):
        - metric_data_dict: {metric_name: DataFrame(APKs x repeats)} - CLEANED
        - min_max_stats_dict: {metric_name: {'min_value': float, 'max_value': float}} - from ORIGINAL data
    """
    try:
        df = pd.read_csv(file_path)
        print(f"    Loaded {len(df)} rows from {file_path}")
    except Exception as e:
        print(f"    Error loading {file_path}: {e}")
        return {}, {}
    
    # Check if we have the expected APK Name column
    if 'APK Name' not in df.columns:
        print(f"    Error: 'APK Name' column not found. Available columns: {list(df.columns)}")
        return {}, {}
    
    # Add repeat number for each APK (1, 2, 3, 4, 5)
    df['repeat'] = df.groupby('APK Name').cumcount() + 1
    
    # Identify numeric columns (exclude 'APK Name' and 'repeat')
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    exclude_cols = ['repeat']  # Don't exclude 'APK Name' since it's string
    metric_cols = [col for col in numeric_cols if col not in exclude_cols]
    
    if len(metric_cols) == 0:
        print(f"    No numeric metric columns found")
        return {}, {}
    
    metric_data = {}
    min_max_stats = {}
    
    for metric in metric_cols:
        # First, compute min/max from ORIGINAL (uncleaned) data
        orig_values = df[metric].dropna()
        if len(orig_values) > 0:
            min_max_stats[metric] = {
                'min_value': float(orig_values.min()),
                'max_value': float(orig_values.max())
            }
        else:
            min_max_stats[metric] = {'min_value': np.nan, 'max_value': np.nan}
        
        # Now pivot to wide format and clean zeros
        try:
            # Pivot: rows=APK Name, columns=repeat, values=metric
            wide_df = df.pivot(index='APK Name', columns='repeat', values=metric)
            
            # Clean zero values - remove any row (APK) that has zero in any repeat
            cleaned_df = clean_zero_values(wide_df)
            
            print(f"    Metric '{metric}': {len(wide_df)} total APKs -> {len(cleaned_df)} after zero removal")
            
            if len(cleaned_df) >= 2:  # Need at least 2 APKs for ICC
                metric_data[metric] = cleaned_df
            else:
                print(f"    Skipping '{metric}': insufficient data after cleaning ({len(cleaned_df)} APKs)")
                
        except Exception as e:
            print(f"    Error processing metric '{metric}': {e}")
            continue
    
    return metric_data, min_max_stats

def process_paper_device_cleaned_file(file_path: Path, paper_name: str, device_name: str, args) -> list:
    """
    Process a single output_275.csv file with zero-value cleaning.
    """
    if not file_path.exists():
        print(f"Skip: {file_path} (not found)")
        return []
    
    print(f"Processing: {paper_name}/{device_name} (with zero cleaning)")
    
    # Collect and clean APK repeats data
    metric_data, min_max_stats = collect_apk_repeats_cleaned(file_path)
    
    if not metric_data:
        print(f"  No valid metrics found after cleaning")
        return []
    
    results = []
    
    for metric_name, repeats_df in metric_data.items():
        if len(repeats_df) < 2:
            continue
            
        print(f"  Metric: {metric_name}, APKs: {len(repeats_df)} (after zero cleaning)")
        
        # Compute ICC(1,1) and t-statistic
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
        
        # Get min/max values for this metric (from ORIGINAL data before cleaning)
        min_val = min_max_stats.get(metric_name, {}).get('min_value', np.nan)
        max_val = min_max_stats.get(metric_name, {}).get('max_value', np.nan)
        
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
            'n_apks_used': len(repeats_df.dropna())  # APKs with complete data after cleaning
        })
        
        if args.verbose:
            t_display = f"{icc_t_stat:.4f}" if icc_t_stat > 0 else {
                -888: "PERFECT", -777: "EXCELLENT", -666: "NO_TSTAT", -999: "UNUSABLE"
            }.get(icc_t_stat, "UNKNOWN")
            print(f"    ICC(1,1): {icc_value:.4f}, t-stat: {t_display}, RM-ANOVA p: {rm_anova_pval:.4f}, F-stat: {rm_anova_f_stat:.4f}")
            print(f"    Friedman p: {friedman_pval:.4f}, chi-sq: {friedman_stat:.4f}")
            print(f"    Range: [{min_val:.4f}, {max_val:.4f}], APKs used: {len(repeats_df.dropna())} (after cleaning)")
    
    return results

def main():
    parser = argparse.ArgumentParser(description="""
Compute ICC per metric with zero-value cleaning.

This script removes all measurements that contain zero values before computing
ICC and related statistics. This helps focus analysis on metrics that actually
vary and eliminates artifacts from non-functioning sensors.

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
    min_value: Minimum value across all 5 repeats and all APKs (BEFORE cleaning)
    max_value: Maximum value across all 5 repeats and all APKs (BEFORE cleaning)
    n_apks_used: number of APKs with complete data used in calculation (AFTER cleaning)
    """, formatter_class=argparse.RawDescriptionHelpFormatter)
    
    parser.add_argument('--root', type=Path, required=True,
                        help='Root directory containing paper subdirectories')
    parser.add_argument('--out', type=str, default='icc_cleaned.csv',
                        help='Output CSV filename (default: icc_cleaned.csv)')
    parser.add_argument('--verbose', action='store_true',
                        help='Print detailed progress information')
    
    args = parser.parse_args()
    
    if not args.root.exists():
        print(f"Error: Root directory {args.root} does not exist")
        return 1
    
    print(f"Starting ICC analysis with zero-value cleaning...")
    print(f"Root directory: {args.root}")
    print(f"Output file: {args.out}")
    print(f"Cleaning process: Remove APKs with ANY zero values in their 5 measurements")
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
            results = process_paper_device_cleaned_file(Path(csv_path), paper_name, device_label, args)
            all_results.extend(results)
    
    if not all_results:
        print("No valid results found!")
        return 1
    
    # Convert to DataFrame and save
    results_df = pd.DataFrame(all_results)
    results_df.to_csv(args.out, index=False)
    
    # Print summary statistics
    print(f"\nICC per metric analysis complete (with zero cleaning):")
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
        print(f"\nMost reproducible metrics after zero cleaning (highest ICC):")
        top_icc = results_df.nlargest(5, 'icc')[['metric', 'paper', 'device', 'icc', 'friedman_pval', 'n_apks_used']]
        for _, row in top_icc.iterrows():
            print(f"  {row['metric']} ({row['paper']}/{row['device']}): ICC={row['icc']:.4f}, Friedman p={row['friedman_pval']:.4f}, APKs={row['n_apks_used']}")
        
        print(f"\nLeast reproducible metrics after zero cleaning (lowest ICC):")
        bottom_icc = results_df.nsmallest(5, 'icc')[['metric', 'paper', 'device', 'icc', 'friedman_pval', 'n_apks_used']]
        for _, row in bottom_icc.iterrows():
            print(f"  {row['metric']} ({row['paper']}/{row['device']}): ICC={row['icc']:.4f}, Friedman p={row['friedman_pval']:.4f}, APKs={row['n_apks_used']}")
    
    return 0

if __name__ == "__main__":
    exit(main())