"""Elevated launcher: UAC-once -> spawn real Task Manager -> inject the
radar (python3XX.dll + _radar_runner.py) via PEB-walking shellcode.

Usage:
  python launch.py          # normal run (UAC prompt once)
  python launch.py --test   # no elevation: inject radar into a hidden cmd.exe
                            # (sanity-check that injection + radar work here)
"""

import ctypes
import os
import socket
import subprocess
import sys
import time
import traceback
import webbrowser
from ctypes import wintypes

import _shellcode

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
DLL_NAME = "python{major}{minor}.dll".format(major=sys.version_info.major, minor=sys.version_info.minor)
DLL_PATH = os.path.join(os.path.dirname(sys.executable), DLL_NAME)
SCRIPT_PATH = os.path.join(PROJECT_DIR, "_radar_runner.py")
HOST_SCRIPT_PATH = os.path.join(PROJECT_DIR, "_host_runner.py")
TASKMGR_PATH = r"C:\Windows\System32\Taskmgr.exe"
STEAM_EXE = "steam.exe"
RADAR_PORT = 22000
CREATE_NO_WINDOW = 0x08000000

kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
shell32 = ctypes.WinDLL('shell32')

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = ctypes.c_void_p
kernel32.VirtualAllocEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]
kernel32.VirtualAllocEx.restype = ctypes.c_void_p
kernel32.WriteProcessMemory.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
kernel32.WriteProcessMemory.restype = wintypes.BOOL
kernel32.CreateRemoteThread.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
kernel32.CreateRemoteThread.restype = ctypes.c_void_p
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
                                    wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
                                    ctypes.c_void_p, ctypes.c_void_p]
kernel32.CreateProcessW.restype = wintypes.BOOL
kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
kernel32.GetExitCodeProcess.restype = wintypes.BOOL

STILL_ACTIVE = 259


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPCWSTR), ("lpDesktop", wintypes.LPCWSTR),
                ("lpTitle", wintypes.LPCWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
                ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
                ("lpReserved2", ctypes.c_void_p), ("hStdInput", ctypes.c_void_p),
                ("hStdOutput", ctypes.c_void_p), ("hStdError", ctypes.c_void_p)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", ctypes.c_void_p), ("hThread", ctypes.c_void_p),
                ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD)]


def log(msg: str) -> None:
    print(msg)
    try:
        with open(os.path.join(PROJECT_DIR, "launcher.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + msg + "\n")
    except Exception:
        pass


def is_elevated() -> bool:
    return bool(shell32.IsUserAnAdmin())


def _port_open(port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def relaunch_elevated() -> None:
    params = '"%s" --elevated' % os.path.abspath(__file__)
    result = shell32.ShellExecuteW(None, "runas", sys.executable, params, PROJECT_DIR, 1)
    if result <= 32:
        log(f"[!] UAC elevation failed or declined (ShellExecute returned {result}).")
        sys.exit(1)
    sys.exit(0)


def spawn_process(path: str, flags: int = 0) -> int:
    si = STARTUPINFOW(); si.cb = ctypes.sizeof(STARTUPINFOW)
    pi = PROCESS_INFORMATION()
    cmd = ctypes.create_unicode_buffer(path)
    ok = kernel32.CreateProcessW(None, cmd, None, None, False, flags, None, None, ctypes.byref(si), ctypes.byref(pi))
    if not ok:
        log(f"[!] CreateProcessW({path}) failed: {ctypes.get_last_error()}")
        return 0
    pid = pi.dwProcessId
    kernel32.CloseHandle(pi.hThread)
    log(f"[+] Spawned {path} (pid {pid})")
    return pid


def inject(pid: int, script_path: str = SCRIPT_PATH, exit_process: bool = True) -> bool:
    sc = _shellcode._build(DLL_PATH, script_path, DLL_PATH, exit_process=exit_process)
    h = kernel32.OpenProcess(0x1F0FFF, False, pid)
    if not h:
        log(f"[!] OpenProcess({pid}) failed: {ctypes.get_last_error()}")
        return False
    remote = kernel32.VirtualAllocEx(h, None, len(sc), 0x3000, 0x40)
    if not remote:
        err = ctypes.get_last_error()
        kernel32.CloseHandle(h)
        log(f"[!] VirtualAllocEx failed: {err}")
        return False
    written = ctypes.c_size_t(0)
    if not kernel32.WriteProcessMemory(h, remote, sc, len(sc), ctypes.byref(written)):
        log(f"[!] WriteProcessMemory failed: {ctypes.get_last_error()}")
        kernel32.CloseHandle(h)
        return False
    tid = wintypes.DWORD(0)
    ht = kernel32.CreateRemoteThread(h, None, 0, remote, None, 0, ctypes.byref(tid))
    if not ht:
        log(f"[!] CreateRemoteThread failed: {ctypes.get_last_error()}")
        kernel32.CloseHandle(h)
        return False
    kernel32.CloseHandle(ht)
    kernel32.CloseHandle(h)
    log(f"[+] Injected {len(sc)} bytes -> pid {pid} (tid {tid.value})")
    return True


def find_newest_task_manager() -> int:
    """Fallback: locate the most recently spawned Taskmgr.exe process in case
    the direct CreateProcessW pid turned out to be a self-exiting stub."""
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    kernel32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel32.Process32NextW.restype = wintypes.BOOL

    class PENTRY(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", wintypes.WCHAR * 260)]

    snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == ctypes.c_void_p(-1).value:
        return 0
    pe = PENTRY(); pe.dwSize = ctypes.sizeof(PENTRY)
    found = []
    if kernel32.Process32FirstW(snap, ctypes.byref(pe)):
        while True:
            if pe.szExeFile.lower() == "taskmgr.exe":
                found.append(pe.th32ProcessID)
            if not kernel32.Process32NextW(snap, ctypes.byref(pe)):
                break
    kernel32.CloseHandle(snap)
    return found[-1] if found else 0


def is_alive(pid: int) -> bool:
    """True while the process is still running (query-only access, no inject
    rights needed). Guards the inject step against a host that has already
    exited - e.g. the Taskmgr.exe activation stub that hands off and dies."""
    h = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        code = wintypes.DWORD(0)
        if not kernel32.GetExitCodeProcess(h, ctypes.byref(code)):
            return False
        return code.value == STILL_ACTIVE
    finally:
        kernel32.CloseHandle(h)


def wait_for_process_ready(pid: int, timeout: float = 5.0, settle: float = 0.4) -> bool:
    """Wait until `pid` is alive AND has stayed alive for `settle` seconds, so
    we inject into a settled process rather than a mid-teardown activation stub
    (which is what makes VirtualAllocEx fail with ERROR_ACCESS_DENIED / 5).

    Returns True as soon as the process is both alive and stable; False if it
    exits while we wait or nothing is ready before `timeout`."""
    deadline = time.time() + timeout
    alive_since = None
    while time.time() < deadline:
        if is_alive(pid):
            if alive_since is None:
                alive_since = time.time()
            if time.time() - alive_since >= settle:
                return True
        else:
            # It exited (e.g. the stub handed off). Nothing to settle on.
            return False
        time.sleep(0.05)
    # Ran out of time: accept it only if it is alive right now.
    return is_alive(pid)


def wait_for_radar(timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _port_open(RADAR_PORT):
            return True
        time.sleep(0.5)
    return False


def _port_owner(port: int):
    try:
        out = subprocess.check_output(
            ["netstat", "-ano", "-p", "TCP"], creationflags=0x08000000
        ).decode("utf-8", "replace")
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[1] == f"127.0.0.1:{port}" and parts[3] == "LISTENING":
                return int(parts[4])
    except Exception:
        pass
    return None


def find_main_process(exe_name: str) -> int:
    """Find the MAIN (root) process for a multi-process app like a browser.
    Returns the pid whose parent is NOT also <exe_name> (the launcher / browser
    root), preferring the oldest. NEVER spawns or restarts anything."""
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    kernel32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel32.Process32NextW.restype = wintypes.BOOL

    class PENTRY(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", wintypes.WCHAR * 260)]

    snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == ctypes.c_void_p(-1).value:
        return 0
    pe = PENTRY(); pe.dwSize = ctypes.sizeof(PENTRY)
    exe = exe_name.lower()
    entries = []
    pids = set()
    if kernel32.Process32FirstW(snap, ctypes.byref(pe)):
        while True:
            if pe.szExeFile.lower() == exe:
                entries.append((pe.th32ProcessID, pe.th32ParentProcessID))
                pids.add(pe.th32ProcessID)
            if not kernel32.Process32NextW(snap, ctypes.byref(pe)):
                break
    kernel32.CloseHandle(snap)
    if not entries:
        return 0
    roots = [pid for pid, ppid in entries if ppid not in pids]
    if not roots:
        roots = [pid for pid, _ in entries]
    return roots[0]


def find_steam_pid() -> int:
    """Find the running Steam client's main process. NEVER spawns or restarts it."""
    return find_main_process(STEAM_EXE)


def run_host_flow(exe_name: str, host_label: str) -> bool:
    if _port_open(RADAR_PORT):
        owner = _port_owner(RADAR_PORT)
        extra = f" (pid {owner})" if owner else ""
        log(f"[!] Port {RADAR_PORT} is already in use{extra}. Close the old radar before running.")
        return False

    pid = find_main_process(exe_name)
    if not pid:
        log(f"[!] {host_label} is not running. Start it first, then retry.")
        return False
    log(f"[+] Found running {host_label} (pid {pid})")

    if not inject(pid, script_path=HOST_SCRIPT_PATH, exit_process=False):
        log("[!] Injection failed; host left untouched.")
        return False

    if wait_for_radar():
        log(f"[+] Radar live: http://localhost:{RADAR_PORT}")
        webbrowser.open(f"http://localhost:{RADAR_PORT}")
        return True
    else:
        log("[!] Radar did not come up in time. The host was not restarted.")
        return False


def stop_radar() -> bool:
    """Gracefully stop an injected radar: POST /api/shutdown. The injected
    thread exits; the host (Task Manager / Steam) keeps running untouched."""
    if not _port_open(RADAR_PORT):
        log(f"[!] No radar is listening on port {RADAR_PORT}.")
        return False
    try:
        import urllib.request
        req = urllib.request.Request(
            f"http://127.0.0.1:{RADAR_PORT}/api/shutdown",
            data=b"", method="POST",
        )
        with urllib.request.urlopen(req, timeout=3):
            log("[+] Radar shutdown requested. The host was not touched.")
            return True
    except Exception as e:
        log(f"[!] Shutdown request failed: {e}")
        return False


def run_flow(target_path: str, create_flags: int, use_fallback: bool) -> bool:
    if _port_open(RADAR_PORT):
        owner = _port_owner(RADAR_PORT)
        extra = f" (pid {owner})" if owner else ""
        log(f"[!] Port {RADAR_PORT} is already in use{extra}. Close the old radar before running.")
        return False

    log(f"[*] Spawning {target_path} ...")
    pid = spawn_process(target_path, create_flags)
    if not pid:
        return False

    # Wait for the host to settle before injecting. Packaged apps (Taskmgr.exe
    # in particular) start via a short-lived activation stub that exits and
    # hands off to the real process; injecting into the dying stub is what
    # produced 'VirtualAllocEx failed: 5'. If the direct pid exits on us, fall
    # straight through to the fallback rather than burning a failed inject.
    if not wait_for_process_ready(pid):
        log(f"[*] Spawned host pid {pid} exited during startup (activation stub).")
        if use_fallback:
            fallback = find_newest_task_manager()
            if fallback and fallback != pid and wait_for_process_ready(fallback):
                log(f"[*] Using newest Task Manager process (pid {fallback}).")
                pid = fallback
            else:
                log("[!] No stable host process to inject into; radar not started.")
                return False
        else:
            log("[!] Host process did not stay up; radar not started.")
            return False

    log("[*] Injecting shellcode ...")
    if not inject(pid):
        if use_fallback:
            fallback = find_newest_task_manager()
            if fallback and fallback != pid:
                log(f"[*] Retrying with newest Task Manager process (pid {fallback})...")
                if wait_for_process_ready(fallback) and inject(fallback):
                    pid = fallback
                else:
                    log("[!] Injection failed; radar not started.")
                    return False
        else:
            log("[!] Injection failed; radar not started.")
            return False

    if wait_for_radar():
        log(f"[+] Radar live: http://localhost:{RADAR_PORT}")
        webbrowser.open(f"http://localhost:{RADAR_PORT}")
        return True
    else:
        log("[!] Radar did not come up in time.")
        return False


def main() -> int:
    if "--stop" in sys.argv:
        log("[*] Stopping the injected radar (host stays running).")
        return 0 if stop_radar() else 1

    if "--steam" in sys.argv:
        log("[*] STEAM MODE: injecting into the running Steam client (no restart, no elevation).")
        return 0 if run_host_flow(STEAM_EXE, "Steam") else 1

    if "--test" in sys.argv:
        log("[*] TEST MODE: injecting into a hidden cmd.exe (no elevation needed).")
        return 0 if run_flow("cmd.exe", CREATE_NO_WINDOW, use_fallback=False) else 1

    if "--elevated" in sys.argv:
        if not is_elevated():
            log("[!] Elevation was declined. Run again and click Yes on the UAC prompt.")
            return 1
        log("[+] Elevated process active.")
        return 0 if run_flow(TASKMGR_PATH, 0, use_fallback=True) else 1

    if is_elevated():
        log("[+] Already running as administrator.")
        return 0 if run_flow(TASKMGR_PATH, 0, use_fallback=True) else 1

    log("[*] Requesting administrator privileges (one-time UAC prompt)...")
    relaunch_elevated()
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except Exception:
        tb = traceback.format_exc()
        log("[!] Crash:\n" + tb)
        rc = 1
    if rc != 0:
        input("Press Enter to exit...")
    sys.exit(rc)
