import ctypes
from ctypes import wintypes
import os
import sys
import time

import _shellcode

# =====================================================================
# Run the radar inside a REAL C:\Windows\System32\Taskmgr.exe process.
#
# A genuine Task Manager runs ELEVATED, so the whole launcher must be
# elevated (UAC once). From the elevated context we:
#
#   1. terminate any existing Task Manager (so a fresh one spawns)
#   2. ShellExecuteW System32\Taskmgr.exe  (proper AppX activation ->
#      the real packaged Task Manager window process stays alive)
#   3. wait for the single surviving Taskmgr.exe process
#   4. CreateRemoteThread position-independent shellcode that:
#        PEB walk -> GetProcAddress -> LoadLibraryW(python312.dll)
#        -> Py_Main(_radar_runner.py) -> main.py (web radar, runs forever)
#
# The genuine Taskmgr image stays mapped and the process keeps its real PE
# identity, so the kernel sees a real Task Manager. Python runs as an extra
# thread inside it.
#
# Why elevated: the packaged Task Manager runs at high integrity. A medium
# integrity python cannot open it (error 5) nor kill it; and the System32
# stub (which a non-elevated launcher CAN touch) self-terminates with
# E_ABORT within ~1s. Elevated is the only viable path.
# =====================================================================

kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
shell32 = ctypes.WinDLL('shell32', use_last_error=True)

TASKMGR = r"C:\Windows\System32\Taskmgr.exe"

PROCESS_ALL_ACCESS = 0x1F0FFF
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
PAGE_EXECUTE_READWRITE = 0x40
TH32CS_SNAPPROCESS = 0x2
STILL_ACTIVE = 259

DWORD = wintypes.DWORD
SIZE_T = ctypes.c_size_t
HANDLE = ctypes.c_void_p


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", DWORD), ("cntUsage", DWORD),
        ("th32ProcessID", DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
        ("th32ModuleID", DWORD), ("cntThreads", DWORD),
        ("th32ParentProcessID", DWORD), ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", DWORD), ("szExeFile", wintypes.WCHAR * 260),
    ]


def _setup_api():
    kernel32.OpenProcess.argtypes = [DWORD, wintypes.BOOL, DWORD]
    kernel32.OpenProcess.restype = HANDLE
    kernel32.CloseHandle.argtypes = [HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.TerminateProcess.argtypes = [HANDLE, wintypes.UINT]
    kernel32.TerminateProcess.restype = wintypes.BOOL
    kernel32.GetExitCodeProcess.argtypes = [HANDLE, ctypes.POINTER(DWORD)]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.VirtualAllocEx.argtypes = [HANDLE, ctypes.c_void_p, ctypes.c_size_t, DWORD, DWORD]
    kernel32.VirtualAllocEx.restype = ctypes.c_void_p
    kernel32.WriteProcessMemory.argtypes = [HANDLE, ctypes.c_void_p, ctypes.c_void_p, SIZE_T, ctypes.POINTER(SIZE_T)]
    kernel32.WriteProcessMemory.restype = wintypes.BOOL
    kernel32.CreateRemoteThread.argtypes = [
        HANDLE, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p,
        ctypes.c_void_p, DWORD, ctypes.POINTER(DWORD),
    ]
    kernel32.CreateRemoteThread.restype = HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = [DWORD, DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = HANDLE
    kernel32.Process32FirstW.argtypes = [HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    shell32.IsUserAnAdmin.argtypes = []
    shell32.IsUserAnAdmin.restype = wintypes.BOOL
    shell32.ShellExecuteW.argtypes = [
        HANDLE, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
        wintypes.LPCWSTR, ctypes.c_int,
    ]
    shell32.ShellExecuteW.restype = ctypes.c_void_p


_setup_api()


def _is_elevated() -> bool:
    return bool(shell32.IsUserAnAdmin())


def _find_python_dll(python_exe: str) -> str:
    py_dir = os.path.dirname(os.path.abspath(python_exe))
    dll = os.path.join(py_dir, f"python{sys.version_info.major}{sys.version_info.minor}.dll")
    if os.path.exists(dll):
        return dll
    for name in os.listdir(py_dir):
        if name.startswith("python3") and name.endswith(".dll"):
            return os.path.join(py_dir, name)
    raise FileNotFoundError(f"could not locate python DLL next to {python_exe}")


def _list_taskmgr_pids() -> list:
    snaps = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snaps or snaps == HANDLE(-1):
        return []
    pe = PROCESSENTRY32W()
    pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
    out = []
    try:
        if kernel32.Process32FirstW(snaps, ctypes.byref(pe)):
            while True:
                if pe.szExeFile.lower() == "taskmgr.exe":
                    out.append(pe.th32ProcessID)
                if not kernel32.Process32NextW(snaps, ctypes.byref(pe)):
                    break
    finally:
        kernel32.CloseHandle(snaps)
    return out


def _is_alive(pid: int) -> bool:
    h = kernel32.OpenProcess(0x1000, False, pid)
    if not h:
        return False
    try:
        code = DWORD(0)
        kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        return code.value == STILL_ACTIVE
    finally:
        kernel32.CloseHandle(h)


def _terminate_all_taskmgr():
    for pid in _list_taskmgr_pids():
        h = kernel32.OpenProcess(PROCESS_ALL_ACCESS, False, pid)
        if h:
            try:
                kernel32.TerminateProcess(h, 1)
            finally:
                kernel32.CloseHandle(h)


def _launch_taskmgr():
    r = shell32.ShellExecuteW(None, "open", TASKMGR, None, None, 1)
    if not r or r <= 32:
        raise ctypes.WinError(ctypes.get_last_error())


def _wait_for_host(timeout: float = 20.0) -> int:
    deadline = time.time() + timeout
    while time.time() < deadline:
        alive_pids = [p for p in _list_taskmgr_pids() if _is_alive(p)]
        if len(alive_pids) == 1:
            pid = alive_pids[0]
            h = kernel32.OpenProcess(PROCESS_ALL_ACCESS, False, pid)
            if h:
                kernel32.CloseHandle(h)
                return pid
        time.sleep(0.25)
    raise RuntimeError("no surviving Taskmgr process to host the radar")


def _inject(pid: int, shellcode: bytes):
    h = kernel32.OpenProcess(PROCESS_ALL_ACCESS, False, pid)
    if not h:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        remote = kernel32.VirtualAllocEx(
            h, None, len(shellcode), MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE
        )
        if not remote:
            raise ctypes.WinError(ctypes.get_last_error())
        written = SIZE_T(0)
        if not kernel32.WriteProcessMemory(h, remote, shellcode, len(shellcode), ctypes.byref(written)):
            raise ctypes.WinError(ctypes.get_last_error())
        thread_id = DWORD(0)
        hthread = kernel32.CreateRemoteThread(h, None, 0, remote, None, 0, ctypes.byref(thread_id))
        if not hthread:
            raise ctypes.WinError(ctypes.get_last_error())
        kernel32.CloseHandle(hthread)
    finally:
        kernel32.CloseHandle(h)


def hollow(python_exe: str, script_path: str, cwd: str) -> int:
    dll_path = _find_python_dll(python_exe)
    runner = os.path.join(cwd, "_radar_runner.py")
    if not os.path.exists(runner):
        raise FileNotFoundError(f"runner not found: {runner}")
    shellcode = _shellcode._build(dll_path, runner, dll_path)

    _terminate_all_taskmgr()
    time.sleep(0.3)
    _launch_taskmgr()
    pid = _wait_for_host()
    _inject(pid, shellcode)
    return pid


def _elevated_launch(args: list) -> bool:
    py_dir = os.path.dirname(os.path.abspath(sys.executable))
    launcher = os.path.join(py_dir, "pythonw.exe")
    if not os.path.exists(launcher):
        launcher = sys.executable
    cmdline = " ".join(f'"{a}"' for a in args)
    r = shell32.ShellExecuteW(None, "runas", launcher, cmdline, None, 1)
    if not r or r <= 32:
        return False
    return True


def main() -> int:
    project = os.path.dirname(os.path.abspath(__file__))

    argv = sys.argv[1:]
    if not _is_elevated():
        if not _elevated_launch([os.path.abspath(__file__)] + argv):
            print("[-] UAC elevation was declined or failed.")
            return 1
        print("[+] Elevating to administer a genuine Task Manager... (accept the UAC prompt)")
        return 0

    if argv and argv[0] == "stop":
        _terminate_all_taskmgr()
        print("[+] All Task Manager processes terminated.")
        return 0

    script = argv[1] if argv else os.path.join(project, "main.py")
    if len(argv) > 1 and argv[0] == "run":
        script = argv[1]

    if not os.path.exists(TASKMGR):
        print(f"[-] {TASKMGR} not found")
        return 1
    if not os.path.exists(script):
        print(f"[-] radar script not found: {script}")
        return 1

    try:
        pid = hollow(sys.executable, script, project)
    except Exception as e:
        print(f"[-] Failed to host radar in Task Manager: {e}")
        return 1

    print("[+] Hosted radar inside real Taskmgr.exe (PID %d)" % pid)
    print("[+] Radar URL: http://localhost:22000")
    print("[+] Stop: run `python hollow.py stop` (elevated)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
