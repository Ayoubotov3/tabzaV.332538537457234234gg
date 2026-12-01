import struct

# x64 shellcode that boots a Python DLL directly:
#   PEB walk -> kernel32 base -> export-scan GetProcAddress
#   -> LoadLibraryW(python3XX.dll) -> GetProcAddress("Py_Main")
#   -> Py_Main(2, argv=[program, script]) -> ExitProcess(0)
#
# Position-independent; meant to be written to a RWX region and entered via
# the suspended thread's RDX (same contract as RtlUserThreadStart->entry).

class Builder:
    def __init__(self):
        self.buf = bytearray()
        self.labels = {}
        self.fixups = []

    def label(self, name):
        self.labels[name] = len(self.buf)

    def emit(self, b):
        self.buf += b

    def lea_rip(self, reg, name):
        # reg: 0=rax,1=rcx,2=rdx,6=rsi,7=rdi  ->  modrm reg byte for rm=101(rip+disp32)
        modrm = {0: 0x05, 1: 0x0D, 2: 0x15, 6: 0x35, 7: 0x3D}[reg]
        off = len(self.buf)
        self.buf += bytes([0x48, 0x8D, modrm]) + b"\x00\x00\x00\x00"
        self.fixups.append((off + 3, "d32", name))

    def j8(self, opcode, name):
        off = len(self.buf)
        self.buf += bytes([opcode, 0x00])
        self.fixups.append((off + 1, "r8", name))

    def align(self, n):
        while len(self.buf) % n:
            self.buf += b"\x00"

    def data_label(self, name, raw):
        self.align(8)
        self.label(name)
        self.buf += raw

    def finish(self):
        for off, kind, name in self.fixups:
            target = self.labels[name]
            if kind == "d32":
                disp = target - (off + 4)
                struct.pack_into("<i", self.buf, off, disp)
            else:
                disp = target - (off + 1)
                if not (-128 <= disp <= 127):
                    raise ValueError(f"rel8 overflow at {name}")
                self.buf[off] = disp & 0xFF
        return bytes(self.buf)


def _build(dll_path: str, script_path: str, program: str, exit_process: bool = True) -> bytes:
    b = Builder()

    b.emit(bytes.fromhex("48 83 E4 F0"))                 # and rsp, -16  (align entry stack)

    # --- PEB walk to kernel32 base ---
    b.emit(bytes.fromhex("65 48 8B 04 25 60 00 00 00"))  # mov rax, gs:[0x60]   PEB
    b.emit(bytes.fromhex("48 8B 40 18"))                 # mov rax, [rax+0x18]  Ldr
    b.emit(bytes.fromhex("48 8B 40 20"))                 # mov rax, [rax+0x20]  InMemoryOrderModuleList.Flink = entry1
    b.emit(bytes.fromhex("48 8B 00"))                    # entry2 (ntdll)
    b.emit(bytes.fromhex("48 8B 00"))                    # entry3 (kernel32)
    b.emit(bytes.fromhex("48 8B 58 20"))                 # mov rbx, [rax+0x20]  kernel32 base

    # --- locate export directory ---
    b.emit(bytes.fromhex("8B 43 3C"))                    # mov eax, [rbx+0x3C]   e_lfanew
    b.emit(bytes.fromhex("48 8D 3C 03"))                 # lea rdi, [rbx+rax]    PE
    b.emit(bytes.fromhex("48 8D 77 18"))                 # lea rsi, [rdi+0x18]   optional header
    b.emit(bytes.fromhex("8B 46 70"))                    # mov eax, [rsi+0x70]   export dir RVA
    b.emit(bytes.fromhex("4C 8D 24 03"))                 # lea r12, [rbx+rax]    export dir
    b.emit(bytes.fromhex("45 8B 6C 24 18"))              # mov r13d, [r12+0x18]  NumberOfNames
    b.emit(bytes.fromhex("45 8B 44 24 1C"))              # mov r8d,  [r12+0x1C]  AddressOfFunctions
    b.emit(bytes.fromhex("45 8B 4C 24 20"))              # mov r9d,  [r12+0x20]  AddressOfNames
    b.emit(bytes.fromhex("45 8B 54 24 24"))              # mov r10d, [r12+0x24]  AddressOfNameOrdinals
    b.emit(bytes.fromhex("49 01 D8"))                    # add r8,  rbx
    b.emit(bytes.fromhex("49 01 D9"))                    # add r9,  rbx
    b.emit(bytes.fromhex("49 01 DA"))                    # add r10, rbx

    # --- scan names for "GetProcAddress" ---
    b.emit(bytes.fromhex("45 31 DB"))                    # xor r11d, r11d
    b.label("loop")
    b.emit(bytes.fromhex("43 8B 34 99"))                 # mov esi, [r9+r11*4]     name RVA
    b.emit(bytes.fromhex("48 8D 34 33"))                 # lea rsi, [rbx+rsi]      name ptr
    b.emit(bytes.fromhex("49 89 F7"))                    # mov r15, rsi            save
    b.lea_rip(7, "gpa_name")                             # lea rdi, [rip+gpa_name] (reloaded each iter)
    b.emit(bytes.fromhex("B9 0E 00 00 00"))              # mov ecx, 14
    b.emit(bytes.fromhex("F3 A6"))                       # repe cmpsb
    b.emit(bytes.fromhex("4C 89 FE"))                    # mov rsi, r15
    b.j8(0x74, "found")                                  # je found
    b.emit(bytes.fromhex("41 FF C3"))                    # inc r11d
    b.emit(bytes.fromhex("45 3B DD"))                    # cmp r11d, r13d
    b.j8(0x72, "loop")                                   # jb loop
    b.emit(bytes.fromhex("F4"))                          # hlt (should never reach)
    b.label("found")
    b.emit(bytes.fromhex("43 0F B7 04 5A"))              # movzx eax, word [r10+r11*2]  ordinal
    b.emit(bytes.fromhex("41 8B 04 80"))                 # mov eax, [r8+rax*4]          func RVA
    b.emit(bytes.fromhex("48 01 D8"))                    # add rax, rbx
    b.emit(bytes.fromhex("49 89 C6"))                    # mov r14, rax                 GetProcAddress

    # --- GetProcAddress(kernel32, "LoadLibraryW") ---
    b.lea_rip(2, "llw_name")                             # lea rdx, [rip+llw_name]
    b.emit(bytes.fromhex("48 89 D9"))                    # mov rcx, rbx
    b.emit(bytes.fromhex("48 83 EC 20"))                 # sub rsp, 0x20
    b.emit(bytes.fromhex("41 FF D6"))                    # call r14
    b.emit(bytes.fromhex("48 83 C4 20"))                 # add rsp, 0x20
    # rax = LoadLibraryW

    # --- LoadLibraryW(dll_path) ---
    b.lea_rip(1, "dll_path")                             # lea rcx, [rip+dll_path]
    b.emit(bytes.fromhex("48 83 EC 20"))
    b.emit(bytes.fromhex("FF D0"))                       # call rax
    b.emit(bytes.fromhex("48 83 C4 20"))
    b.emit(bytes.fromhex("49 89 C5"))                    # mov r13, rax     hPython

    # --- GetProcAddress(hPython, "Py_Main") ---
    b.lea_rip(2, "py_main_name")                         # lea rdx, [rip+py_main_name]
    b.emit(bytes.fromhex("4C 89 E9"))                    # mov rcx, r13
    b.emit(bytes.fromhex("48 83 EC 20"))
    b.emit(bytes.fromhex("41 FF D6"))                    # call r14
    b.emit(bytes.fromhex("48 83 C4 20"))
    b.emit(bytes.fromhex("49 89 C7"))                    # mov r15, rax     Py_Main

    # --- build argv array {program, script, NULL} in the buffer ---
    b.lea_rip(0, "program")                              # lea rax, [rip+program]
    b.lea_rip(1, "script")                               # lea rcx, [rip+script]
    b.lea_rip(2, "argv")                                 # lea rdx, [rip+argv]
    b.emit(bytes.fromhex("48 89 02"))                    # mov [rdx], rax
    b.emit(bytes.fromhex("48 89 4A 08"))                 # mov [rdx+8], rcx
    b.emit(bytes.fromhex("48 C7 42 10 00 00 00 00"))     # mov qword [rdx+0x10], 0

    # --- Py_Main(2, argv) ---
    b.emit(bytes.fromhex("B9 02 00 00 00"))              # mov ecx, 2
    b.emit(bytes.fromhex("48 83 EC 20"))
    b.emit(bytes.fromhex("41 FF D7"))                    # call r15  Py_Main
    b.emit(bytes.fromhex("48 83 C4 20"))

    # --- ExitProcess(0) / ExitThread(0) ---
    b.lea_rip(2, "exit_name")                            # lea rdx, [rip+exit_name]
    b.emit(bytes.fromhex("48 89 D9"))                    # mov rcx, rbx
    b.emit(bytes.fromhex("48 83 EC 20"))
    b.emit(bytes.fromhex("41 FF D6"))                    # call r14
    b.emit(bytes.fromhex("48 83 C4 20"))
    b.emit(bytes.fromhex("33 C9"))                       # xor ecx, ecx
    b.emit(bytes.fromhex("48 83 EC 20"))
    b.emit(bytes.fromhex("FF D0"))                       # call rax
    b.emit(bytes.fromhex("F4"))                          # hlt

    # --- data ---
    b.data_label("gpa_name", b"GetProcAddress\x00")
    b.data_label("llw_name", b"LoadLibraryW\x00")
    b.data_label("py_main_name", b"Py_Main\x00")
    b.data_label("exit_name", b"ExitProcess\x00" if exit_process else b"ExitThread\x00")
    b.data_label("program", (program + "\x00").encode("utf-16-le"))
    b.data_label("script", (script_path + "\x00").encode("utf-16-le"))
    b.data_label("dll_path", (dll_path + "\x00").encode("utf-16-le"))
    b.align(8)
    b.label("argv")
    b.emit(b"\x00" * 24)

    return b.finish()


def build_minimal_exit() -> bytes:
    b = Builder()
    b.emit(bytes.fromhex("48 83 E4 F0"))                 # and rsp, -16
    b.emit(bytes.fromhex("65 48 8B 04 25 60 00 00 00"))
    b.emit(bytes.fromhex("48 8B 40 18"))
    b.emit(bytes.fromhex("48 8B 40 20"))
    b.emit(bytes.fromhex("48 8B 00"))
    b.emit(bytes.fromhex("48 8B 00"))
    b.emit(bytes.fromhex("48 8B 58 20"))
    b.emit(bytes.fromhex("8B 43 3C"))
    b.emit(bytes.fromhex("48 8D 3C 03"))
    b.emit(bytes.fromhex("48 8D 77 18"))
    b.emit(bytes.fromhex("8B 46 70"))
    b.emit(bytes.fromhex("4C 8D 24 03"))
    b.emit(bytes.fromhex("45 8B 6C 24 18"))
    b.emit(bytes.fromhex("45 8B 44 24 1C"))
    b.emit(bytes.fromhex("45 8B 4C 24 20"))
    b.emit(bytes.fromhex("45 8B 54 24 24"))
    b.emit(bytes.fromhex("49 01 D8"))
    b.emit(bytes.fromhex("49 01 D9"))
    b.emit(bytes.fromhex("49 01 DA"))
    b.emit(bytes.fromhex("45 31 DB"))
    b.label("loop")
    b.emit(bytes.fromhex("43 8B 34 99"))
    b.emit(bytes.fromhex("48 8D 34 33"))
    b.emit(bytes.fromhex("49 89 F7"))
    b.lea_rip(7, "gpa_name")
    b.emit(bytes.fromhex("B9 0E 00 00 00"))
    b.emit(bytes.fromhex("F3 A6"))
    b.emit(bytes.fromhex("4C 89 FE"))
    b.j8(0x74, "found")
    b.emit(bytes.fromhex("41 FF C3"))
    b.emit(bytes.fromhex("45 3B DD"))
    b.j8(0x72, "loop")
    b.emit(bytes.fromhex("F4"))
    b.label("found")
    b.emit(bytes.fromhex("43 0F B7 04 5A"))
    b.emit(bytes.fromhex("41 8B 04 80"))
    b.emit(bytes.fromhex("48 01 D8"))
    b.emit(bytes.fromhex("49 89 C6"))
    b.lea_rip(2, "exit_name")
    b.emit(bytes.fromhex("48 89 D9"))
    b.emit(bytes.fromhex("48 83 EC 20"))
    b.emit(bytes.fromhex("41 FF D6"))
    b.emit(bytes.fromhex("48 83 C4 20"))
    b.emit(bytes.fromhex("33 C9"))
    b.emit(bytes.fromhex("48 83 EC 20"))
    b.emit(bytes.fromhex("FF D0"))
    b.emit(bytes.fromhex("F4"))
    b.data_label("gpa_name", b"GetProcAddress\x00")
    b.data_label("exit_name", b"ExitProcess\x00")
    return b.finish()


if __name__ == "__main__":
    # Self-test only: build shellcode against this interpreter's paths so the
    # encoder can be sanity-checked without touching a real process.
    import os
    import sys
    _bindir = os.path.dirname(sys.executable)
    _dll = os.path.join(_bindir, f"python{sys.version_info.major}{sys.version_info.minor}.dll")
    if not os.path.exists(_dll):
        # Fall back to any python3*.dll next to the interpreter.
        _cands = sorted(
            f for f in os.listdir(_bindir)
            if f.lower().startswith("python3") and f.lower().endswith(".dll")
        )
        if _cands:
            _dll = os.path.join(_bindir, _cands[0])
    _script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
    sc = _build(_dll, _script, _dll)
    print("shellcode len:", len(sc))
    print("minimal len:", len(build_minimal_exit()))
