import ctypes


def _hide_module(base, prefix="python"):
    """Unlink every module whose base DLL name matches ``prefix`` from the
    process's three Ldr module lists (InLoadOrder / InMemoryOrder /
    InInitializationOrder) so it no longer appears in PEB-based enumeration
    (GetModuleHandle / EnumProcessModules / Task Manager / VAC walks).

    Shared by _radar_runner.py and _host_runner.py - both host the radar
    inside a foreign process and must hide the Python DLLs from module walks.
    """
    try:
        ntdll = ctypes.WinDLL('ntdll')
        ntdll.RtlGetCurrentPeb.restype = ctypes.c_void_p
        ntdll.RtlGetCurrentPeb.argtypes = []
        peb = ntdll.RtlGetCurrentPeb()
        if not peb:
            return False
        ldr = ctypes.c_void_p.from_address(peb + 0x18).value
        if not ldr:
            return False
        head = ctypes.c_void_p.from_address(ldr + 0x20).value
        cur = ctypes.c_void_p.from_address(head).value
        count = 0
        removed = 0
        while cur and cur != head and count < 4096:
            entry = cur - 0x10
            dll_base = ctypes.c_void_p.from_address(entry + 0x30).value
            want = bool(base and dll_base == base)
            if not want:
                try:
                    ln = ctypes.c_ushort.from_address(entry + 0x58).value
                    fn = ctypes.c_void_p.from_address(entry + 0x60).value
                    if fn and 0 < ln <= 2048:
                        name = ctypes.string_at(fn, ln).decode('utf-16-le', 'replace')
                        want = name.lower().startswith(prefix.lower())
                except Exception:
                    want = False
            if want:
                for link_off in (0x00, 0x10, 0x20):
                    e = entry + link_off
                    flink = ctypes.c_void_p.from_address(e + 0x00).value
                    blink = ctypes.c_void_p.from_address(e + 0x08).value
                    if flink and blink:
                        ctypes.c_void_p.from_address(blink + 0x00).value = flink
                        ctypes.c_void_p.from_address(flink + 0x08).value = blink
                removed += 1
            cur = ctypes.c_void_p.from_address(cur).value
            count += 1
        return removed > 0
    except Exception:
        return False
