import os
import sys
import struct
import ctypes
from ctypes import wintypes

# Runs INSIDE the host process (Taskmgr / Steam) with no console. Redirect stdio
# to devnull, then find every socket handle owned by THIS process that is
# bound to local port 22000 and close just those. The host keeps running.
if sys.stdout is None or sys.stderr is None:
    _devnull = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = _devnull
    if sys.stderr is None:
        sys.stderr = _devnull

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cleanup_port.log")

def _log(msg):
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except Exception:
        pass

TARGET_PORT = 22000
WSADESCRIPTION_LEN = 256
WSASYS_STATUS_LEN = 128


class WSADATA(ctypes.Structure):
    _fields_ = [("wVersion", wintypes.WORD), ("wHighVersion", wintypes.WORD),
                ("iMaxSockets", wintypes.WORD), ("iMaxUdpDg", wintypes.WORD),
                ("lpVendorInfo", ctypes.c_char_p),
                ("szDescription", ctypes.c_char * (WSADESCRIPTION_LEN + 1)),
                ("szSystemStatus", ctypes.c_char * (WSASYS_STATUS_LEN + 1))]


class SOCKADDR_IN(ctypes.Structure):
    _fields_ = [("sin_family", wintypes.USHORT), ("sin_port", wintypes.USHORT),
                ("sin_addr", ctypes.c_byte * 4), ("sin_zero", ctypes.c_byte * 8)]


class SYSTEM_HANDLE_ENTRY_EX(ctypes.Structure):
    _fields_ = [("Object", ctypes.c_void_p), ("UniqueProcessId", ctypes.c_size_t),
                ("HandleValue", ctypes.c_size_t), ("GrantedAccess", wintypes.DWORD),
                ("CreatorBackTraceIndex", wintypes.WORD), ("ObjectTypeIndex", wintypes.WORD),
                ("HandleAttributes", wintypes.DWORD), ("Reserved", wintypes.DWORD)]


class SYSTEM_HANDLE_INFORMATION_EX(ctypes.Structure):
    _fields_ = [("NumberOfHandles", ctypes.c_size_t), ("Reserved", ctypes.c_size_t),
                ("Handles", SYSTEM_HANDLE_ENTRY_EX * 1)]


def main() -> int:
    ws = ctypes.WinDLL('ws2_32', use_last_error=True)
    nt = ctypes.WinDLL('ntdll', use_last_error=True)

    wsa = WSADATA()
    rc = ws.WSAStartup(0x0202, ctypes.byref(wsa))
    if rc != 0:
        _log(f"WSAStartup failed: {rc}")
        return 1

    ws.getsockname.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
    ws.getsockname.restype = ctypes.c_int
    ws.getpeername.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
    ws.getpeername.restype = ctypes.c_int
    ws.closesocket.argtypes = [ctypes.c_void_p]
    ws.closesocket.restype = ctypes.c_int

    # Enumerate all handles system-wide once, buffer big enough.
    buf_size = 4 * 1024 * 1024
    buf = ctypes.create_string_buffer(buf_size)
    needed = ctypes.c_ulong(0)
    status = nt.NtQuerySystemInformation(64, buf, buf_size, ctypes.byref(needed))
    if status != 0:
        _log(f"NtQuerySystemInformation failed: 0x{status & 0xFFFFFFFF:08x}")
        return 1

    info = ctypes.cast(buf, ctypes.POINTER(SYSTEM_HANDLE_INFORMATION_EX)).contents
    n = int(info.NumberOfHandles)
    entries = ctypes.cast(info.Handles, ctypes.POINTER(SYSTEM_HANDLE_ENTRY_EX))
    pid = os.getpid()

    closed = 0
    listening_closed = 0
    checked = 0
    for i in range(n):
        e = entries[i]
        if int(e.UniqueProcessId) != pid:
            continue
        hv = int(e.HandleValue)
        if hv == 0:
            continue
        sa = SOCKADDR_IN()
        ln = ctypes.c_int(ctypes.sizeof(sa))
        r = ws.getsockname(ctypes.c_void_p(hv), ctypes.byref(sa), ctypes.byref(ln))
        if r != 0:
            continue
        checked += 1
        family = int(sa.sin_family)
        port_net = int(sa.sin_port)
        port = ((port_net & 0xFF) << 8) | ((port_net >> 8) & 0xFF)  # ntohs
        if family != 2 or port != TARGET_PORT:
            continue
        # listening socket: getpeername fails with WSAENOTCONN; connected: ok
        sa2 = SOCKADDR_IN()
        ln2 = ctypes.c_int(ctypes.sizeof(sa2))
        pr = ws.getpeername(ctypes.c_void_p(hv), ctypes.byref(sa2), ctypes.byref(ln2))
        is_listen = pr != 0
        ws.closesocket(ctypes.c_void_p(hv))
        closed += 1
        if is_listen:
            listening_closed += 1
        _log(f"closed handle 0x{hv:x} family={family} port={port} listen={is_listen}")

    _log(f"done: pid={pid} checked_sockets={checked} closed={closed} listening_closed={listening_closed}")
    ws.WSACleanup()
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except Exception as e:
        _log(f"cleanup error: {e!r}")
        rc = 1
    sys.exit(rc)
