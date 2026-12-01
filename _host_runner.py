import os
import sys

os.environ["RADAR_HOST_MODE"] = "host"

# The injected script runs inside a GUI process (Taskmgr / Steam / ...) with no
# console, so sys.stdout/sys.stderr may be None -> redirect to devnull before
# anything tries to print.
if sys.stdout is None or sys.stderr is None:
    _devnull = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = _devnull
    if sys.stderr is None:
        sys.stderr = _devnull

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ctypes

from _inject_common import _hide_module


# Import the radar FIRST so every extension module (.pyd) it uses is already
# loaded and can still resolve python312.dll by name. Then hide the python DLLs
# from the module list so they don't show up inside the host.
import main as _radar

_hide_module(ctypes.pythonapi._handle)

_radar.main()
