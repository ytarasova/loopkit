"""A stand-in for check-page.py: STUB_SLEEP seconds of waiting, then STUB_OUT on stdout and exit STUB_EXIT."""
import os
import sys
import time

time.sleep(float(os.environ.get("STUB_SLEEP", "0")))
print(os.environ.get("STUB_OUT", "ok"))
sys.exit(int(os.environ.get("STUB_EXIT", "0")))
