#!/bin/bash

# Base outputs directory
BASE_DIR="outputs"

# Directory structure to create
DIRS=(
    "$BASE_DIR/benchmarking_results"
    "$BASE_DIR/benchmarking_results/class_res"
    "$BASE_DIR/benchmarking_results/cpu_logs"
    "$BASE_DIR/features"
    "$BASE_DIR/interim_embeddings"
)

# Create directories
for d in "${DIRS[@]}"; do
    mkdir -p "$d"
done



echo "Directory structure ensured under: $BASE_DIR/"