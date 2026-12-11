## Prerequisites
- Python 3.12.3
- Java 8
- Virtual environment (recommended)


## Installation & Usage
`python3 -m venv venv`

`source venv/bin/activate`

`pip install -r requirements.txt`

Inside proot-distro (in termux):

`apt install libmagic1 file clang llvm`

(In case this doesn't work, try this outside proot-distro (in termux): `apt install clang llvm file`)

Copy full folder from nsl402 using:

`scp -r nsl402@192.168.224.26:/home/nsl402/Desktop/malware_stuff/revealdroid_server .`

Then run:

`python phone_runner_rd.py`

`python phone_runner_rd_testing.py`
