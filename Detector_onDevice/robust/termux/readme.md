#  Robust Termux  – Setup Guide

## 1. Requirements

* **Python 3.8**

## 2. Install Dependencies

```bash
pip install pydgn==0.5.0 --no-deps
pip install -r requirements.txt
```

## 3. Configure `scriptbash.config`

Edit the following in `graph4apk/scriptbash.config`:

```
WHICH_PC=<only for multithreading>
PROJECT_PATH=<absolute path to Graph4APK>
JAVAPATH=<path to Java, e.g. /usr/lib/jvm/java-8-openjdk-amd64>
CLASSTORUN=createSDG
APK_FOLDER=<folder containing APKs>
```

## 4. Setup Build

```bash
./setup.sh
```

## 5. Add APKs

Put all APKs in:

```
55apks/
```

## 6. Verify Output Structure

```bash
./makestuct.sh
```

## 7. Update Paths

In `scripts/paths.py` set:

```python
ROOT = Path("")   # set to project folder path
```

## 8. Test

```bash
python scripts/test.py
```

## 9. Clean Before Final Run

```bash
./clean.sh
```

## 10. Run Main Script

```bash
python scripts/run1.py
```

## 11. Post-Processing

```bash
python scripts/postproc.py
```

