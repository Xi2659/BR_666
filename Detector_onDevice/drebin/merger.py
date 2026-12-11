import pandas as pd
import os

df1 = pd.read_csv('apk_results.csv')
df2 = pd.read_csv('apk_results_testing.csv')

df1['APK Name'] = df1['APK Name'].str.strip()
df2['APK Name'] = df2['APK Name'].str.strip()

df2['APK Name'] = df2['APK Name'].str.replace('.apk', '', regex=False)
df1['APK Name'] = df1['APK Name'].str.replace('.apk', '', regex=False)


df1_grouped = df1.groupby('APK Name').mean().reset_index()
df2_grouped = df2.groupby('APK Name').mean().reset_index()

merged_df = pd.merge(df1_grouped, df2_grouped, on='APK Name', how='left')


merged_df = merged_df.drop(columns=[col for col in merged_df.columns if 'disk usage' in col])

def get_datafile_size(apk_name):
    filepath = os.path.join('datafiles', f'{apk_name.split(".apk")[0]}.data')
    return round(os.path.getsize(filepath) / (1024 * 1024), 4) if os.path.exists(filepath) else None

merged_df['Disk Usage (MB)'] = merged_df['APK Name'].apply(get_datafile_size)


merged_df.to_csv('final_merged_output.csv', index=False)
