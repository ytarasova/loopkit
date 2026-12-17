"""A stand-in for check-page.py. Env: STUB_ARGV (a file: appended with this script's path, cwd and args, one line), STUB_PIDFILE
(a file: the pid of a `sleep 60` child it starts), STUB_SLEEP seconds of waiting, then STUB_OUT on stdout and exit STUB_EXIT."""
import os
import subprocess
import sys
import time

if os.environ.get("STUB_ARGV"):
    with open(os.environ["STUB_ARGV"], "a") as f:
        f.write(" ".join([os.path.realpath(__file__), os.path.realpath(os.getcwd()), *sys.argv[1:]]) + "\n")
if os.environ.get("STUB_PIDFILE"):
    with open(os.environ["STUB_PIDFILE"], "w") as f:
        f.write(str(subprocess.Popen(["sleep", "60"]).pid))
time.sleep(float(os.environ.get("STUB_SLEEP", "0")))
if os.environ.get("STUB_RAISE"):
    raise RuntimeError("stub crash")  # a traceback on stderr, exit 1, nothing on stdout
print(os.environ.get("STUB_OUT", "ok"))
sys.exit(int(os.environ.get("STUB_EXIT", "0")))
