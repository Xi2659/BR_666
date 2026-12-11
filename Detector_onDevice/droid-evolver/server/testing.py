import sys
import os
import numpy as np
import joblib
from sklearn.datasets import load_svmlight_file
from sklearn.metrics import accuracy_score

def load_data(file_path, n_features):
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Data file {file_path} not found.")
    return load_svmlight_file(file_path, n_features=n_features)

def main():
    if len(sys.argv) < 4:
        print("Usage: python testing.py <feature_folder> <apk_name> <model1> [<model2> ...]")
        sys.exit(1)

    feature_folder = sys.argv[1]
    apk_name = sys.argv[2]
    model_paths = sys.argv[3:]

    test_data_path = os.path.join(feature_folder, f"{apk_name}.libsvm")
    print("Testing Started !!")
    print(f"Loading test data from: {test_data_path}")
    X_test, y_test = load_data(test_data_path, n_features=311999)

    print(f"Test data loaded: {X_test.shape[0]} samples")

    predictions = np.zeros((len(model_paths), X_test.shape[0]))

    for i, model_file in enumerate(model_paths):
        if not os.path.exists(model_file):
            print(f"Model file {model_file} not found. Skipping.")
            continue
        model = joblib.load(model_file)
        predictions[i] = model.predict(X_test)

    final_predictions = np.sign(np.sum(predictions, axis=0))
    accuracy = accuracy_score(y_test, final_predictions)
    print(f"Final accuracy: {accuracy * 100:.2f}%")

if __name__ == "__main__":
    main()
