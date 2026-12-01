import ctypes
from ctypes import wintypes

kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
ntdll = ctypes.WinDLL('ntdll', use_last_error=True)

MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
PAGE_READWRITE = 0x04

TASKMGR_PATH = "C:\\Windows\\System32\\Taskmgr.exe"
WINDOW_TITLE = "Task Manager"


class UNICODE_STRING(ctypes.Structure):
    _fields_ = [
        ("Length", wintypes.USHORT),
        ("MaximumLength", wintypes.USHORT),
        ("Buffer", ctypes.POINTER(wintypes.WCHAR)),
    ]


def _is_x64() -> bool:
    return ctypes.sizeof(ctypes.c_void_p) == 8


def _read_ptr(address: int) -> int:
    buf = ctypes.c_void_p()
    try:
        ctypes.memmove(ctypes.byref(buf), ctypes.c_void_p(address), ctypes.sizeof(ctypes.c_void_p))
        return buf.value or 0
    except Exception:
        return 0


def _query_process_basic_info() -> bytes:
    ntdll.NtQueryInformationProcess.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p,
        ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
    ]
    ntdll.NtQueryInformationProcess.restype = ctypes.c_long
    info = (ctypes.c_ubyte * 48)()
    status = ntdll.NtQueryInformationProcess(
        ctypes.c_void_p(-1), 0, info, ctypes.sizeof(info), None
    )
    return bytes(info) if status == 0 else b""


def _find_peb() -> int:
    """Locate the PEB pointer inside PROCESS_BASIC_INFORMATION across the
    different Windows layouts (classic +0x08, modern +0x10)."""
    raw = _query_process_basic_info()
    if not raw:
        return 0
    for off in (8, 16, 24):
        peb = int.from_bytes(raw[off:off + 8], 'little')
        if peb < 0x10000:
            continue
        pp = _read_ptr(peb + 0x20)
        if not pp or pp < 0x10000:
            continue
        # Validate: ImagePathName (UNICODE_STRING at pp+0x60) must be a real path
        length = ctypes.c_ushort()
        try:
            ctypes.memmove(ctypes.byref(length), ctypes.c_void_p(pp + 0x60), 2)
            buf = _read_ptr(pp + 0x68)
            if not buf or not (2 <= length.value <= 4096):
                continue
            text = ctypes.string_at(buf, length.value).decode('utf-16-le', errors='replace')
            if text and ('\\' in text or ':' in text):
                return peb
        except Exception:
            continue
    return 0


def _get_process_parameters() -> int:
    peb = _find_peb()
    if not peb:
        return 0
    pp_off = 0x20 if _is_x64() else 0x10
    return _read_ptr(peb + pp_off)


def _write_unicode_string(base: int, offset: int, text: str) -> bool:
    """Replace a UNICODE_STRING in place: alloc fresh buffer, repoint it."""
    n = len(text) or 1
    src = ctypes.create_unicode_buffer(text)
    size = (n + 1) * 2

    VirtualAlloc = kernel32.VirtualAlloc
    VirtualAlloc.restype = ctypes.c_void_p
    VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]

    buf = VirtualAlloc(None, size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
    if not buf:
        return False
    ctypes.memmove(buf, src, size)

    us = UNICODE_STRING()
    us.Length = n * 2
    us.MaximumLength = size
    us.Buffer = ctypes.cast(buf, ctypes.POINTER(wintypes.WCHAR))
    ctypes.memmove(base + offset, ctypes.byref(us), ctypes.sizeof(UNICODE_STRING))
    return True


def spoof_as_task_manager() -> bool:
    """Masquerade the current process as C:\\Windows\\System32\\Taskmgr.exe
    in the PEB (image path, command line, window title) + console title."""
    try:
        pp = _get_process_parameters()
        if not pp:
            return False
        if _is_x64():
            img_off, cmd_off, title_off = 0x60, 0x70, 0xB0
        else:
            img_off, cmd_off, title_off = 0x38, 0x40, 0x74

        ok = _write_unicode_string(pp, img_off, TASKMGR_PATH)
        ok &= _write_unicode_string(pp, cmd_off, TASKMGR_PATH)
        ok &= _write_unicode_string(pp, title_off, WINDOW_TITLE)

        SetConsoleTitleW = kernel32.SetConsoleTitleW
        SetConsoleTitleW.argtypes = [wintypes.LPCWSTR]
        SetConsoleTitleW(WINDOW_TITLE)
        return ok
    except Exception:
        return False
