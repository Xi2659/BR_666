# main.py

from feature_extraction import feature_extraction
from classification import classification
from paths import FEATURE_SAVING_RESULT_EMBEDDINGS_ROOT
import os.path as osp
import torch
import os


if __name__ == "__main__":

    apk_name = "a8ed8b8fe370b3ee4d5b940eb62479e99af43c33d9229bc3d665b053f66f3f51"

    print("\n==================== STEP 1: FEATURE EXTRACTION ====================\n")

    # 1️⃣ Run feature extraction → returns embeddings tensor
    embeddings = feature_extraction(apk_name=apk_name)

    print("\n######################################################################")
    print("Feature extraction output:", embeddings)
    print("Output type:", type(embeddings))

    # 2️⃣ Save the embeddings (your classifier depends on the .torch file)
    output_file = osp.join(
        FEATURE_SAVING_RESULT_EMBEDDINGS_ROOT,
        apk_name,
        "embedding.torch"
    )

    # make directory and save
    os.makedirs(osp.dirname(output_file), exist_ok=True)
    torch.save(embeddings, output_file)

    print(f"\nEmbeddings saved to: {output_file}")

    # verify saved file
    loaded_embeddings = torch.load(output_file)
    print("\nLoaded embeddings type:", type(loaded_embeddings))
    print("Loaded embeddings shape:", loaded_embeddings.shape)


    print("\n==================== STEP 2: CLASSIFICATION ====================\n")

    # 3️⃣ run classification AFTER extraction
    class_out = classification(
        apk_name=apk_name,
        orig_class="kuguo"
    )

    print("######################################################################")
    print("Classification output:", class_out)
    print("Output type:", type(class_out))
