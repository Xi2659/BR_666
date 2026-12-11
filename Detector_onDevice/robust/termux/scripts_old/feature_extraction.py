# feature_extraction.py

import os
import os.path as osp
import numpy as np
import pandas as pd
import torch
import json
from pathlib import Path
from copy import deepcopy
from torch_geometric.data import Data, DataLoader
from pydgn.experiment.cgmm_embedding_task import EmbeddingCGMMTask
from paths import *

# ================= CONSTANT PATHS =================
# # APK_BASEPATH = GRAPH_ROOT
# # FEATURE_BASEPATH =                       # Output features (.npy + embeddings)

# EMBEDDING_CHECKPOINT_BASE = '/root/robust/robustpaper/codes/CIML_CNR_RESULTS/CGMM_CG_EmbeddingCGMMTask/MODEL_ASSESSMENT/OUTER_FOLD_1/MODEL_SELECTION/config_4/INNER_FOLD_1/'
# EMBEDDING_WINNER_CONFIG = '/root/robust/robustpaper/codes/CIML_CNR_RESULTS/CGMM_CG_EmbeddingCGMMTask/MODEL_ASSESSMENT/OUTER_FOLD_1/MODEL_SELECTION/winner_config.json'

# EXP_FOLDER_EMBED = '/root/robust/robustpaper/codes/INFERENCE_TEST/'

# ================= LOAD CONFIG =================
with open(FEATURE_EXTRACTION_WINNER_CONFIG, 'r') as f:
    EMBED_MODEL_CONFIG = json.load(f)['config']


# ================= UTILS =================
def convert_txt_to_npy(nodes_txt_path, edges_txt_path, output_dir):
    Path(output_dir).mkdir(exist_ok=True, parents=True)

    # Validate: both files must exist and must NOT be empty
    for file_path, label in [(nodes_txt_path, "nodes"), (edges_txt_path, "edges")]:
        if not osp.exists(file_path):
            raise FileNotFoundError(f"{label}.txt not found at {file_path}")

        if os.path.getsize(file_path) == 0:
            raise ValueError(f"{label}.txt is empty: {file_path}")

    nodes_path = Path(output_dir) / 'nodes.npy'
    edges_path = Path(output_dir) / 'edges.npy'

    # If already converted earlier
    if osp.exists(nodes_path) and osp.exists(edges_path):
        return str(nodes_path), str(edges_path)

    # Safe read (if file exists but has malformed content, let pandas raise)
    nodes_df = pd.read_csv(nodes_txt_path, header=None, sep=',')
    if nodes_df.empty:
        raise ValueError(f"nodes.txt has no valid rows: {nodes_txt_path}")
    np.save(nodes_path, nodes_df.values.astype(float))

    edges_df = pd.read_csv(edges_txt_path, header=None, sep=',')
    if edges_df.empty:
        raise ValueError(f"edges.txt has no valid rows: {edges_txt_path}")
    np.save(edges_path, edges_df.values.astype(np.int64))

    return str(nodes_path), str(edges_path)



def load_single_graph(nodes_path, edges_path):
    d_edges = np.load(edges_path)
    df = pd.DataFrame(d_edges).sort_values([0, 1])
    edge_index = torch.tensor(df.values, dtype=torch.int64).t()
    edge_index = edge_index - 1  # zero-based indexing
    return Data(edge_index=edge_index, y=torch.ones(1))
def generate_embeddings_using_input_data(data, experiment,output_path, max_layers=None, device='cpu'):
    """
    Run the exact original pipeline on ONE graph (the `data` object you pass).
    - Uses per-layer checkpoints in EMBEDDING_CHECKPOINT_BASE
    - Stores per-layer outputs and attaches them to the Data for later layers
    - Returns final concatenated graph embeddings (squeezed batch dim)
    """
    # config shortcuts (from your loaded EMBED_MODEL_CONFIG)
    cfg = EMBED_MODEL_CONFIG
    layer_cfg = cfg['layer_config']
    l_prec = layer_cfg['previous_layers_to_use'].split(',')
    concatenate_axis = layer_cfg['concatenate_on_axis']
    unibigram = layer_cfg['unibigram']
    C = layer_cfg['C']
    CA = layer_cfg.get('CA')
    unigram_dim = C + (CA if CA is not None else 0)
    max_layers = max_layers or layer_cfg.get('max_layers', 10)

    # Copy input so we don't mutate caller's object
    base_data = deepcopy(data).to(device)

    # Ensure num_nodes
    if not hasattr(base_data, "num_nodes") or base_data.num_nodes is None:
        if hasattr(base_data, "x") and base_data.x is not None:
            base_data.num_nodes = int(base_data.x.shape[0])
        elif hasattr(base_data, "edge_index") and base_data.edge_index is not None:
            base_data.num_nodes = int(base_data.edge_index.max().item()) + 1
        else:
            raise ValueError("Cannot infer number of nodes: set data.num_nodes or provide x/edge_index.")

    n_nodes = int(base_data.num_nodes)

    # Ensure graph label y exists
    if not hasattr(base_data, "y") or base_data.y is None:
        base_data.y = torch.tensor([0], dtype=torch.long, device=device)

    # Ensure x_labels present (emission uses x_labels). If x absent, create small zeros.
    if not hasattr(base_data, "x_labels") or base_data.x_labels is None:
        if hasattr(base_data, "x") and base_data.x is not None:
            base_data.x = base_data.x.clone().float()
        else:
            base_data.x = torch.zeros((n_nodes, 1), dtype=torch.float, device=device)



    # dictionary to store outputs by layer index
    outputs_by_layer = {}  # layer -> (v_out, e_out, g_out, vo_out, eo_out, go_out)

    g_outs_for_final = []

    for depth in range(1, max_layers + 1):
        print(f"\n--- Running layer {depth} ---")
        experiment.exp_path = osp.join(experiment.root_exp_path, f'layer_{depth}')

        # Which previous layers to provide, computed exactly like original script
        prev_outputs_to_consider = [(depth - int(x)) for x in l_prec if (depth - int(x)) > 0]
        #print("prev_outputs_to_consider:", prev_outputs_to_consider)
        prev_extra_set = experiment._create_extra_dataset(prev_outputs_to_consider, mode='infer', depth=depth)

        # Build new_layer and load checkpoint (same as original)
        dim_node = 1 if not layer_cfg.get('use_node_features', False) else (base_data.x.shape[1] if getattr(base_data, 'x', None) is not None else 1)
        dim_edge = 0
        dim_target = 8

        new_layer = experiment.create_incremental_model(dim_node, dim_edge, dim_target, depth, prev_outputs_to_consider)

        ckpt_path = osp.join(FEATURE_EXTRACTION_CHECKPOINT, f'layer_{depth}', 'last_checkpoint.pth')
        if not osp.exists(ckpt_path):
            raise FileNotFoundError(f"Checkpoint not found: {ckpt_path}")
        state = torch.load(ckpt_path, map_location=device)['model_state']

        new_layer.load_state_dict(state)

        incremental_wrapper = experiment.create_incremental_wrapper(new_layer)
        #print("doen")

        # Prepare a Data object for the loader for this depth:
        data_for_loader = deepcopy(base_data)


        # # Remove attributes that PyG collate will create (do not pass batch/ptr into collate)
        # for key in ("batch", "ptr"):
        #     if hasattr(data_for_loader, key):
        #         try:
        #             delattr(data_for_loader, key)
        #         except Exception:
        #             try:
        #                 delattr(data_for_loader, key)
        #             except Exception:
        #                 setattr(data_for_loader, key, None)

        # Create loader for this single-graph (same collate behaviour as original)
       # print(data_for_loader)
        #print(prev_extra_set)
        if isinstance(prev_extra_set, list) and len(prev_extra_set) > 0:
            data_for_loader= ([data_for_loader, prev_extra_set[0]])
           # print(data_for_loader)
        loader = DataLoader([data_for_loader], batch_size=1, shuffle=False, num_workers=0, pin_memory=False)
        #print(loader.dataset)
        # for batch in loader:
        #     print(batch)        # whole Data/Batch object
        #     break               # stop after first batch

        # Run inference on this loader, with same set used in original script ("TRAINING")
        print("hrere")
        # with torch.no_grad():
        train_loss, _, out = incremental_wrapper.infer(loader=loader, set="infer", return_node_embeddings=True)

        # Unpack out — original returns (v_out, e_out, g_out, vo_out, eo_out, go_out)
        # It might be wrapped in a list; handle common cases.
        if isinstance(out, (list, tuple)) and len(out) == 6:
            v_out, e_out, g_out, vo_out, eo_out, go_out = out
        elif isinstance(out, (list, tuple)) and len(out) == 1 and isinstance(out[0], (list,tuple)) and len(out[0])==6:
            v_out, e_out, g_out, vo_out, eo_out, go_out = out[0]
        else:
            # If different structure, print and raise for debugging
            print("Unexpected 'out' structure:", type(out))
            raise RuntimeError("Unexpected 'out' structure from wrapper.infer(); please print `out` for debugging.")
        v_out, e_out, g_out, vo_out, eo_out, go_out = experiment._reorder_shuffled_objects(v_out, e_out, g_out, vo_out, eo_out, go_out, loader)
        # store outputs for this layer (so deeper layers can use them)
        outputs_by_layer[depth] = (v_out, e_out, g_out, vo_out, eo_out, go_out)
        # print(outputs_by_layer)

        # Append graph-level output for final embedding assembly
        g_outs_for_final.append(g_out)
        # print(g_outs_for_final)
        experiment._store_outputs('infer', depth, v_out, e_out, g_out, vo_out, eo_out, go_out)

        # debug prints
        print(f" layer {depth} g_out shape: {tuple(g_out.shape) if hasattr(g_out, 'shape') else type(g_out)}")



    prev_outputs_to_consider = [l for l in range(1, max_layers+1)]
    prev_outputs_to_consider.reverse()  # load output will concatenate in reverse order (WHY?? TODOR REFACTOR)
   # print(prev_outputs_to_consider)

# Retrieve only the graph embeddings to save memory.
# In CGMM classfication task (see other experiment file), I will ignore the outer val and reuse the inner val as validation, as I cannot use the splitter.
    train_out = experiment._create_extra_dataset(prev_outputs_to_consider, mode='infer', depth=depth, only_g=True)


    print(train_out[0].g_outs)
    print('Loaded all previous outputs')
   # print(g_outs_for_final)


    train_out_emb = torch.cat([d.g_outs for d in train_out], dim=0)
    #torch.save(train_out_emb, output_path)
    return train_out_emb
    


    # embeddings = torch.cat(g_outs_for_final, dim=concatenate_axis)

    # # Handle unigram slicing as original
    # if not unibigram:
    #     embeddings = embeddings[:, :, :unigram_dim]

    # # Squeeze batch dim if present and return
    # return embeddings.squeeze(0)

def generate_embeddings(data, experiment, output_path, max_layers=None, device='cpu'):
    cfg = EMBED_MODEL_CONFIG
    layer_cfg = cfg['layer_config']
    l_prec = layer_cfg['previous_layers_to_use'].split(',')
    max_layers = max_layers or layer_cfg.get('max_layers', 10)

    base_data = deepcopy(data).to(device)
    if not hasattr(base_data, "num_nodes") or base_data.num_nodes is None:
        base_data.num_nodes = int(base_data.edge_index.max().item()) + 1

    if not hasattr(base_data, "y") or base_data.y is None:
        base_data.y = torch.tensor([0], dtype=torch.long, device=device)

    if not hasattr(base_data, "x") or base_data.x is None:
        base_data.x = torch.zeros((base_data.num_nodes, 1), dtype=torch.float, device=device)

    g_outs_for_final = []
    for depth in range(1, max_layers + 1):
        experiment.exp_path = osp.join(experiment.root_exp_path, f'layer_{depth}')
        prev_outputs_to_consider = [(depth - int(x)) for x in l_prec if (depth - int(x)) > 0]
        prev_extra_set = experiment._create_extra_dataset(prev_outputs_to_consider, mode='infer', depth=depth)

        dim_node = base_data.x.shape[1]
        new_layer = experiment.create_incremental_model(dim_node, 0, 8, depth, prev_outputs_to_consider)
        ckpt_path = osp.join(FEATURE_EXTRACTION_CHECKPOINT, f'layer_{depth}', 'last_checkpoint.pth')
        state = torch.load(ckpt_path, map_location=device)['model_state']
        new_layer.load_state_dict(state)
        wrapper = experiment.create_incremental_wrapper(new_layer)

        data_for_loader = deepcopy(base_data)
        if isinstance(prev_extra_set, list) and len(prev_extra_set) > 0:
            data_for_loader = [data_for_loader, prev_extra_set[0]]

        loader = DataLoader([data_for_loader], batch_size=1, shuffle=False)
        _, _, out = wrapper.infer(loader=loader, set="infer", return_node_embeddings=True)

        if isinstance(out, (list, tuple)) and len(out) == 6:
            _, _, g_out, *_ = out
        else:
            g_out = out[0][2]

        g_outs_for_final.append(g_out)

    embeddings = torch.cat(g_outs_for_final, dim=1)
    torch.save(embeddings, output_path)
    return embeddings


# ================= MAIN =======d=========
def feature_extraction(apk_name:str):
    apk_graph_dir= osp.join(GRAPH_ROOT, apk_name)
    output_dir = osp.join(FEATURE_SAVING_RESULT_EMBEDDINGS_ROOT, apk_name)
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    nodes_txt = osp.join(apk_graph_dir, 'nodes.txt')
    edges_txt = osp.join(apk_graph_dir, 'edges.txt')

    nodes_path, edges_path = convert_txt_to_npy(nodes_txt, edges_txt, output_dir)
    data = load_single_graph(nodes_path, edges_path)

    embed_experiment = EmbeddingCGMMTask(EMBED_MODEL_CONFIG, FEATURE_EXTRACTION_INTERMEDIATE_RESULTS, 42)
    embedding_path = osp.join(output_dir, 'embedding.torch')
    embeddings = generate_embeddings_using_input_data(data, embed_experiment, embedding_path)
    return embeddings



def cli_main():
    """
    Command-line interface wrapper.
    Only used if you run this file from terminal or subprocess.
    It calls feature_extraction() and prints a simple success message.
    """
    import sys

    if len(sys.argv) < 2:
        print("Usage: python feature_extraction.py <apk_hash>")
        sys.exit(1)

    apk_name = sys.argv[1]
    _ = feature_extraction(apk_name)

    # Print something simple so subprocess can capture it
    print(f"OK:{apk_name}")


# If run as script: use CLI
# If imported: only the function is visible
if __name__ == "__main__":
    cli_main()