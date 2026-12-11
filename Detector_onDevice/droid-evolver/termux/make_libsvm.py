import pickle as pkl
import sys
import os

def load_feature_set(path='feature_set.pkl'):
    """Load the global feature vocabulary (list of feature strings)."""
    with open(path, 'rb') as f:
        features = pkl.load(f)
    return [feat.strip() for feat in features]

def convert_single_feature(filedir, apk_base, features):
    """
    Read filedir.feature, build one LIBSVM line:
      "<label> idx1:1 idx2:1 ... idxN:1"
    Only features present get a '1'. Indexing is 1-based.
    """

    feat_path = os.path.join(filedir, apk_base + '.feature')
    if not os.path.exists(feat_path):
        raise FileNotFoundError(f"{feat_path} not found.")
    
    app_feats = pkl.load(open(feat_path, 'rb'))
    pairs = []
    for i, feat in enumerate(features):
        if feat in app_feats:
            pairs.append(f"{i+1}:1")
    line = "0 " + " ".join(pairs)
    return line

def main():

    feature_folder = sys.argv[1]
    apk_base = sys.argv[2]
    

    features  = load_feature_set()

    libsvm_line = convert_single_feature(feature_folder,apk_base, features)
    out_file   = os.path.join(feature_folder, apk_base + '.libsvm')
    with open(out_file, 'w') as fo:
        fo.write(libsvm_line + '\n')
    
    print(f"Wrote {out_file}:")
    print("=================================================================================")

    # print(libsvm_line)

if __name__=='__main__':
    main()
