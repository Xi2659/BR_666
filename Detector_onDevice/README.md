# Detector_onDevice

This directory contains the implementations and supporting scripts used to evaluate the deployment feasibility and resource consumption of nine Android malware detectors across different deployment environments.

The implementations include detector-specific modifications and supporting components required to execute the detectors in the evaluated environments, collect execution measurements, and assess their on-device feasibility.

## Directory Structure

```text
Detector_onDevice/
├── andmaldetect/
├── dexray/
├── drebin/
├── droid-evolver/
├── malscan_latest/
├── mamadroid/
├── mapas/
├── revealdroid/
├── robust/
├── metrics_code/
└── Termux_Vs_Ubuntu/
```

## 1. Detector Implementations

The repository includes implementations of the following nine Android malware detectors:

| Detector | Directory |
|---|---|
| AndMalDetect | `andmaldetect/` |
| DexRay | `dexray/` |
| Drebin | `drebin/` |
| DroidEvolver | `droid-evolver/` |
| MalScan | `malscan_latest/` |
| MaMaDroid | `mamadroid/` |
| MAPAS | `mapas/` |
| RevealDroid | `revealdroid/` |
| Robust | `robust/` |

Each directory contains the corresponding detector implementation, supporting scripts, and associated model or dependency files, where applicable.

## 2. Termux and Ubuntu Comparison

The `Termux_Vs_Ubuntu/` directory contains scripts used in the Termux-versus-Ubuntu deployment comparison.

It includes utilities for processing and correcting experimental measurements, along with supporting testing and analysis scripts.

## 3. Dependencies and Execution

Detector-specific dependencies and execution requirements may differ across implementations and deployment environments.

Where available, individual detector directories include their own `requirements.txt` and README files describing additional setup information.

Before executing a detector:

1. Navigate to its corresponding directory.
2. Review the available README and dependency files.
3. Install the required dependencies for the target deployment environment.
4. Follow the detector-specific execution scripts.

The deployment-specific implementations are provided alongside the detector code to support reproduction of the experiments.

## APK Availability

The APKs required to reproduce the deployment experiments will be made available through Google Drive upon paper acceptance. Access details and instructions for obtaining the APKs will be provided at that stage.

## Notes

- Detector implementations include modifications required for the evaluated deployment environments.
- Pre-trained models and supporting files are included where applicable.
- Execution requirements may vary depending on the detector and deployment environment.
- The repository is provided for research reproducibility.