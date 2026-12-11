from pathlib import Path

# Base directories
ROOT = Path("/root/paras_robust/termux") # pwd


MODELS_ROOT = ROOT / "models" ## all models
APK_PATH_ROOT= ROOT /"55apks"  ## all apks root file
OUTPUT_ROOT= ROOT / "outputs"  ## all outputs root file
INPUT_CSV= ROOT /"csvs" / "class_based_sorted.csv"
#INPUT_CSV= ROOT /"csvs" / "5middle.csv"  ## input csv file
SCRIPTS_ROOT= ROOT / "scripts"  ## scripts root file





#DECOMPILATION paths
DECOMP_TOOL_ROOT = ROOT / "graph4apk"  ## decomptool root
GRAPH_ROOT = DECOMP_TOOL_ROOT / "results/graphs/CG/null/" ## graph decompiled root




# Feature extraction paths

FEATURE_EXTRACTION_SCRIPT= SCRIPTS_ROOT / "feature_extraction.py"  ## feature extraction script path

FEATURE_EXTRACTION_CHECKPOINT= MODELS_ROOT / "CGMM_CG_EmbeddingCGMMTask/MODEL_ASSESSMENT/OUTER_FOLD_1/MODEL_SELECTION/config_4/INNER_FOLD_1/"
FEATURE_EXTRACTION_WINNER_CONFIG=MODELS_ROOT / "CGMM_CG_EmbeddingCGMMTask/MODEL_ASSESSMENT/OUTER_FOLD_1/MODEL_SELECTION/winner_config.json"
FEATURE_EXTRACTION_INTERMEDIATE_RESULTS= OUTPUT_ROOT / "interim_embeddings"  ## feature extraction layer wise intermediate



# Feature saving paths

FEATURE_SAVING_SCRIPT= SCRIPTS_ROOT / "feature_saving.py"  ## feature saving script path
FEATURE_SAVING_RESULT_EMBEDDINGS_ROOT=OUTPUT_ROOT /"features" ## embeddings from feature saving 



# Classification paths
TESTING_SCRIPT= SCRIPTS_ROOT / "classification.py"  ## classification script path
TESTING_CHECKPOINT = MODELS_ROOT / 'CGMM_CG_ClassifierCGMMTask/MODEL_ASSESSMENT/OUTER_FOLD_1/MODEL_SELECTION/config_124/INNER_FOLD_1/'
TESTING_WINNER_CONFIG = MODELS_ROOT / 'CGMM_CG_ClassifierCGMMTask/MODEL_ASSESSMENT/OUTER_FOLD_1/MODEL_SELECTION/winner_config.json' 
TESTING_INTERMEDIATE_RESULTS= MODELS_ROOT / "CGMM_CG_ClassifierCGMMTask/MODEL_ASSESSMENT/OUTER_FOLD_1/final_run1"  ## classification intermediate



# Benchmarking paths
BENCHMARKING_SCRIPT_1= SCRIPTS_ROOT / "run1.py"  ## benchmarking script path
BENCHMARKING_SCRIPT_2= SCRIPTS_ROOT / "run2.py"  ## benchmarking script path
BENCHMARKING_SCRIPT_3= SCRIPTS_ROOT / "run3.py"  ## benchmarking script path

BENCHMARKING_RESULTS_ROOT= OUTPUT_ROOT /"benchmarking_results"
MASTER_CSV_BENCH_RESULTS= BENCHMARKING_RESULTS_ROOT / "master_result.csv" ## master csv all 4 steps
POST_MASTER_CSV_BENCH_RESULTS= BENCHMARKING_RESULTS_ROOT / "master_result_processed.csv" ## master csv all 4 steps
CPU_POST_MASTER_CSV_BENCH_RESULTS= BENCHMARKING_RESULTS_ROOT / "cpu_post_master_result.csv" ## master csv all 4 steps
CHECKPOINT_CSV_BENCH_RESULT= BENCHMARKING_RESULTS_ROOT /"checkpoint_log.csv"   ## progress csv
LOG_FILE_BENCH_RESULT= BENCHMARKING_RESULTS_ROOT / "logs.txt"  ## logsd file
CPU_LOG_DIR_BENCH_RESULT= BENCHMARKING_RESULTS_ROOT / "cpu_logs"  ## cpu logs directory
ARCHIVE_DIR_CPU_LOG_BENCH_RESULT= CPU_LOG_DIR_BENCH_RESULT / "archive"  ## archived cpu logs


TESTING_RESULTS=  BENCHMARKING_RESULTS_ROOT / "class_res"  ## final classification results
TESTING_RESULT_BENCH_RESULT= TESTING_RESULTS / "classification_results.csv" #  class results
