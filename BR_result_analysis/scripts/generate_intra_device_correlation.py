import os
import pandas as pd
import numpy as np
import warnings
from pandas.errors import ParserError
from openpyxl import load_workbook
from openpyxl.styles import PatternFill
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

# Root directory for papers
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'papers'))

"""
Intra-device Pearson correlation generator
- Finds every output.csv under papers/** (apk, termux, and server, including direct server/output.csv)
- For each file, computes Pearson correlations across numeric columns (excluding the first identifier column)
- Saves next to the CSV:
    - correlation_matrix.xlsx with a gentle blue-white-red heatmap (matching inter-device visuals)
"""

# Recursively find all output.csv files
def find_output_csvs(root):
    output_files = []
    for dirpath, _, filenames in os.walk(root):
        for f in filenames:
            if f.lower() == 'output.csv':
                output_files.append(os.path.join(dirpath, f))
    return output_files

# Suppress noisy RuntimeWarnings from numpy when columns are constant or all-NaN
warnings.filterwarnings("ignore", message="invalid value encountered in divide", category=RuntimeWarning)

# Robust CSV reader with encoding fallbacks and delimiter detection (reused approach from inter-device)
def _detect_delimiter(sample_text: str) -> str:
    candidates = [",", ";", "\t", "|"]
    counts = {c: sample_text.count(c) for c in candidates}
    delim = max(counts, key=counts.get)
    return delim if counts[delim] > 0 else ","

def read_csv_robust(path: str) -> pd.DataFrame:
    encodings = ["utf-8", "utf-8-sig", "cp1252", "latin1"]
    last_err = None
    for enc in encodings:
        try:
            return pd.read_csv(path, encoding=enc)
        except (UnicodeDecodeError, ParserError) as e1:
            last_err = e1
            try:
                return pd.read_csv(path, encoding=enc, engine="python", sep=None, on_bad_lines="skip")
            except (UnicodeDecodeError, ParserError) as e2:
                last_err = e2
                try:
                    with open(path, "r", encoding=enc, errors="replace") as f:
                        head = f.read(8192)
                    delim = _detect_delimiter(head)
                    return pd.read_csv(path, encoding=enc, engine="python", sep=delim, on_bad_lines="skip")
                except Exception as e3:
                    last_err = e3
                    continue
        except Exception as e:
            last_err = e
            continue
    try:
        return pd.read_csv(path, encoding="latin1", engine="python", sep=None, on_bad_lines="skip")
    except Exception as e:
        raise last_err or e

def save_correlation_heatmap(df_corr, excel_path):
    # Save correlation matrix to Excel with heatmap coloring (gentle blue-white-red)
    # If a file already exists at the target path, remove it first so we start fresh.
    if os.path.exists(excel_path):
        try:
            os.remove(excel_path)
            print(f"Removed existing file before saving: {excel_path}")
        except Exception as e:
            print(f"Warning: could not remove existing file {excel_path}: {e}")
    df_corr.to_excel(excel_path)
    wb = load_workbook(excel_path)
    ws = wb.active
    min_val = -1.0
    max_val = 1.0
    def interpolate_color(val):
        # Gentle blue-white-red: blue for -1, white for 0, red for +1
        # Colors: blue = (173, 216, 230), white = (255,255,255), red = (255, 160, 160)
        if val < 0:
            # interpolate blue to white
            ratio = (val - min_val) / (0 - min_val)
            r = int(173 + (255 - 173) * ratio)
            g = int(216 + (255 - 216) * ratio)
            b = int(230 + (255 - 230) * ratio)
        else:
            # interpolate white to red
            ratio = val / (max_val)
            r = int(255)
            g = int(255 - (255 - 160) * ratio)
            b = int(255 - (255 - 160) * ratio)
        return f'{r:02X}{g:02X}{b:02X}'
    for i, row in enumerate(ws.iter_rows(min_row=2, min_col=2, max_row=ws.max_row, max_col=ws.max_column), 0):
        for j, cell in enumerate(row, 0):
            val = df_corr.iloc[i, j]
            if np.isnan(val):
                continue
            color = interpolate_color(val)
            fill = PatternFill(start_color=color, end_color=color, fill_type='solid')
            cell.fill = fill
    wb.save(excel_path)

def process_csv(csv_path):
    try:
        df = read_csv_robust(csv_path)
    except Exception as e:
        print(f"Failed to read {csv_path}: {e}")
        return
    if df.shape[1] < 2:
        print(f"Skipping {csv_path}: fewer than 2 columns.")
        return
    # Treat first column as identifier (APK id), exclude from correlation
    df = df.set_index(df.columns[0])
    # Coerce all remaining columns to numeric; drop columns that are entirely NaN
    df_numeric = df.apply(pd.to_numeric, errors='coerce').dropna(axis=1, how='all')
    if df_numeric.shape[1] < 2:
        print(f"Not enough numeric columns in {csv_path}")
        return
    corr = df_numeric.corr(method='pearson')
    # Sanitize for Excel illegal characters
    def _sanitize_text(x):
        if isinstance(x, str):
            return ILLEGAL_CHARACTERS_RE.sub('', x)
        return x
    corr.index = corr.index.map(_sanitize_text)
    corr.columns = [ _sanitize_text(c) for c in corr.columns ]
    # Save as Excel with heatmap (no charts), next to the original file
    base_dir = os.path.dirname(csv_path)
    corr_xlsx_path = os.path.join(base_dir, 'correlation_matrix.xlsx')
    try:
        save_correlation_heatmap(corr, corr_xlsx_path)
    except Exception as e:
        print(f"Warning: failed to write Excel for {csv_path}: {e}")
    print(f"Saved intra-device correlation heatmap: {corr_xlsx_path}")

def main():
    csvs = find_output_csvs(ROOT)
    for csv_path in csvs:
        process_csv(csv_path)

if __name__ == '__main__':
    main()
