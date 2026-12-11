# classification.py
import sys
import os
import os.path as osp
import torch
import json
import csv
from pathlib import Path
from torch_geometric.data import Data, DataLoader
from pydgn.experiment.cgmm_classifier_task import ClassifierCGMMTask
from pydgn.experiment.util import s2c
from paths import *
# ================= CONSTANT PATHS =================
FEATURE_BASEPATH = '/root/robust/robustpaper/codes/test/features/'   # Where feature_extraction.py saved embeddings
CLASSIFIER_CHECKPOINT_BASE = '/root/robust/robustpaper/codes/CIML_CNR_RESULTS/CGMM_CG_ClassifierCGMMTask/MODEL_ASSESSMENT/OUTER_FOLD_1/MODEL_SELECTION/config_32/INNER_FOLD_1/'
CLASSIFIER_WINNER_CONFIG = '/root/robust/robustpaper/codes/CIML_CNR_RESULTS/CGMM_CG_ClassifierCGMMTask/MODEL_ASSESSMENT/OUTER_FOLD_1/MODEL_SELECTION/winner_config.json'
EXP_FOLDER_CLASS = '/root/robust/robustpaper/codes/CIML_CNR_RESULTS/CGMM_CG_ClassifierCGMMTask/MODEL_ASSESSMENT/OUTER_FOLD_1/final_run1'

RESULTS_CSV = '/root/robust/robustpaper/codes/test/benchmarking/classification_results.csv'

# MALWARE_CLASSES = ['Airpush', 'Dowgin', 'FakeInst', 'Kuguo', 'Youmi', 'Fusob', 'Mecor', 'Trusted']
MALWARE_CLASSES=  [
            'SINGLETON', 'anydown', 'apptrack', 'baiduprotect', 'dowgin',
            'gappusin', 'gexin', 'kuguo', 'nqshield', 'paccy', 'ramnit',
            'smskey', 'smspay', 'smsreg', 'smssend', 'smsspy', 'swizzor', 'wooboo','trusted'
        ]

# ================= LOAD CONFIG =================
with open(TESTING_WINNER_CONFIG, 'r') as f:
    CLASS_MODEL_CONFIG = json.load(f)['config']


# ================= UTILS =================
def classify_embedding(embedding_path, apk_name, experiment_class,orig_class, device='cpu'):
    embedding = torch.load(embedding_path).to(device)
    embedding = embedding.reshape(1, -1)

    dummy_data = Data(x=embedding, y=torch.tensor([9]))
    data_loader = DataLoader([dummy_data], batch_size=1, shuffle=False)

    dim_features = embedding.shape[1]
    config = CLASS_MODEL_CONFIG['layer_config']['arbitrary_function_config']
    predictor_class = s2c(config['predictor'])
    model = predictor_class(dim_node_features=dim_features, dim_edge_features=0, dim_target=len(MALWARE_CLASSES), config=config)

    ckpt_path = osp.join(TESTING_CHECKPOINT, 'last_checkpoint.pth')
    best_path = osp.join(TESTING_CHECKPOINT, 'best_checkpoint.pth')

    wrapper = experiment_class._create_wrapper(config, model, device, log_every=experiment_class.model_config['log_every'])
    wrapper._restore_last(ckpt_path, best_path, zero_epoch=True)

    model = model.to(device).eval()
    with torch.no_grad():
        for d in data_loader:
            output, _ = model(d)
            pred_id = output.argmax(dim=1).item()

    return {
        'apk': apk_name,
        'predicted_class_id': pred_id,
        'predicted_class': MALWARE_CLASSES[pred_id],
	'real_class' : orig_class
    }


def save_results_to_csv_old(results, output_file=TESTING_RESULT_BENCH_RESULT):
    file_exists = osp.exists(output_file)
    keys = results.keys()

    with open(output_file, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        if not file_exists:
            writer.writeheader()
        writer.writerow(results)

def save_results_to_csv(results, output_file=TESTING_RESULT_BENCH_RESULT):
    # Convert to Path object if it is a string
    output_file = Path(output_file)

    # Create parent directory if missing
    output_file.parent.mkdir(parents=True, exist_ok=True)

    # Check if CSV already exists
    file_exists = output_file.exists()

    keys = results.keys()

    # Open CSV in append mode
    with output_file.open("a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=keys)

        # Write header only if file is newly created
        if not file_exists:
            writer.writeheader()

        writer.writerow(results)
# ================= MAIN =================
def classification(apk_name,orig_class):
    embedding_path = osp.join(FEATURE_SAVING_RESULT_EMBEDDINGS_ROOT, apk_name, 'embedding.pt')
    print(embedding_path)
    if not osp.exists(embedding_path):
        raise FileNotFoundError(f"Embedding not found for {apk_name}, run feature_extraction first.")

    class_experiment = ClassifierCGMMTask(CLASS_MODEL_CONFIG, TESTING_INTERMEDIATE_RESULTS, 42)
    result = classify_embedding(embedding_path, apk_name, class_experiment,orig_class)

    save_results_to_csv(result)
    print(f"✅ Classified {apk_name}: {result}")
    return result


def cli_main():
    import sys
    if len(sys.argv) < 3:
        print("Usage: python classification.py <apk_hash> <family_class_label> ")
        sys.exit(1)

    classification(sys.argv[1], sys.argv[2])


if __name__ == "__main__":
    cli_main()

