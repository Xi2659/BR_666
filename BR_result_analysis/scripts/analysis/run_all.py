import os
import subprocess

def run_script(script_name):
    """Run a Python script located in the current directory."""
    try:
        print(f"Running {script_name}...")
        subprocess.run(["python", script_name], check=True)
        print(f"Finished running {script_name}.\n")
    except subprocess.CalledProcessError as e:
        print(f"Error while running {script_name}: {e}\n")

if __name__ == "__main__":
    # List of scripts to run
    scripts = [
        "scripts/analysis/generate_max_values_summary.py",
        "scripts/analysis/generate_min_values_summary.py",
        "scripts/analysis/generate_stage_ranking_table.py",
        "scripts/analysis/generate_stage_ranking_table_with_all_ranks.py",
        "scripts/analysis/generate_resource_csvs.py",
        "scripts/analysis/generate_resource_csvs_max.py",
        "scripts/analysis/generate_resource_csvs_min.py",
        "scripts/analysis/plot_stacked_resources.py",
        "scripts/analysis/plot_stacked_resources_noFS.py",
        "scripts/analysis/plot_stacked_resources_grid_flip.py",
        "scripts/analysis/plot_stacked_resources_grid_flip_noFS.py",
        "scripts/analysis/check_apk_presence.py",
        "scripts/analysis/disk_analysis/disk_usage_across_papers.py",
        "scripts/analysis/disk_analysis/disk_usage_across_papers_logscale.py",
        "scripts/analysis/memory_analysis/memory_usage_across_papers_testing.py",
        "scripts/analysis/memory_analysis/memory_usage_across_papers_testing_logscale.py",
        "scripts/analysis/time_analysis/total_time_across_papers.py",
        "scripts/analysis/time_analysis/total_time_across_papers_logscale.py",
        "scripts/analysis/combined_resources/all_resources.py",
        "scripts/analysis/combined_resources/combined_resource_subplots.py",
        "scripts/analysis/cpu_analysis/cpu_usage_max_per_apk.py",
        "scripts/analysis/generate_boxplots.py_refactored.py",
        "scripts/analysis/generate_boxplots_flipped_refactored.py",      
    ]

    # Change to the scripts/analysis directory
    # os.chdir(os.path.dirname(os.path.abspath(__file__)))

    # Run each script
    for script in scripts:
        run_script(script)