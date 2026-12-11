#!/usr/bin/env python3
"""
Download a folder from Google Drive using rclone and replace a local paper directory with it.

Behavior:
 - Download folder into a temporary location using rclone.
 - Move existing destination paper folder (e.g. papers/<name>) to papers/<name>_old_1 (incrementing the suffix to avoid collisions).
 - Move downloaded folder into place as the new papers/<name>.
"""

import os
import shutil
import subprocess
import sys


def try_rclone_download(out_dir, remote_path):
    """Attempt to download using rclone with hardcoded values. Returns path to downloaded folder or raises Exception."""
    remote_name = "malware_papers_folder"  # Your rclone remote name
    cmd = ["rclone", "copy", f"{remote_name}:{remote_path}", out_dir, "--progress", "--drive-shared-with-me"]
    print("Running:", " ".join(cmd))
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"rclone failed with exit code {res.returncode}")
    return out_dir


def rotate_existing(dest_path):
    """Rename dest_path to dest_path_old_N where N is the next available integer. Return new name."""
    base = dest_path
    n = 1
    while True:
        candidate = f"{base}_old_{n}"
        if not os.path.exists(candidate):
            try:
                shutil.move(dest_path, candidate)
                return candidate
            except Exception as e:
                raise RuntimeError(f'Failed to move {dest_path} to {candidate}: {e}')
        n += 1


def main():
    ROOT_PAPERS = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'papers'))
    ROOT_PAPERS_275 = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'papers_275'))

    try:
        # Rotate existing 'papers' folder
        if os.path.exists(ROOT_PAPERS):
            print(f"Destination exists: {ROOT_PAPERS}")
            rotated = rotate_existing(ROOT_PAPERS)
            print(f"Rotated 'papers' folder to {rotated}")
        else:
            print('Destination does not exist; no rotation necessary for papers')

        # Download 'papers' folder
        print(f"Downloading 'papers' folder directly into: {ROOT_PAPERS}")
        try_rclone_download(ROOT_PAPERS, "onDevice_results/papers")
        print(f"Downloaded 'papers' folder located at: {ROOT_PAPERS}")

        # Rotate existing 'papers_275' folder
        if os.path.exists(ROOT_PAPERS_275):
            print(f"Destination exists: {ROOT_PAPERS_275}")
            rotated = rotate_existing(ROOT_PAPERS_275)
            print(f"Rotated 'papers_275' folder to {rotated}")
        else:
            print('Destination does not exist; no rotation necessary for papers_275')

        # Download 'papers_275' folder
        print(f"Downloading 'papers_275' folder directly into: {ROOT_PAPERS_275}")
        try_rclone_download(ROOT_PAPERS_275, "onDevice_results/papers_275")
        print(f"Downloaded 'papers_275' folder located at: {ROOT_PAPERS_275}")

    except Exception as e:
        print(f"Error during download: {e}")
        sys.exit(1)

    print('Update complete.')


if __name__ == '__main__':
    main()
