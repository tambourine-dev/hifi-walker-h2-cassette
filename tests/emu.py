"""Minimal Unicorn harness for the patched hiby_player.

Native and addon MIPS code runs for real. Framework/libc functions are replaced
at their entry points by Python models (`Emu.stub`). Any call into a native
function that is neither allowed to run (`Emu.allow`) nor stubbed fails the
test, so unexpected control flow is caught instead of silently emulated.
"""
import json, struct
from pathlib import Path
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UcError, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_MODE_LITTLE_ENDIAN, UC_HOOK_CODE, UC_HOOK_INTR
from unicorn.mips_const import *

ROOT = Path(__file__).resolve().parents[1]
STOP = 0x0ff00000           # return address that ends a call
HEAP = 0x02000000
STUBS = 0x04000000          # fake function addresses for object vtables
STACK = 0x03000000
A = [UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3]


class Emu:
    def __init__(self, player=None, addon=None):
        player = Path(player or ROOT / 'build/hiby_player')
        addon = Path(addon or ROOT / 'build/cassette.elf')
        self.u = u = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 + UC_MODE_LITTLE_ENDIAN)
        elf = ELFFile(open(player, 'rb'))
        for s in elf.iter_segments():
            if s['p_type'] != 'PT_LOAD':
                continue
            lo = s['p_vaddr'] & ~0xfff
            hi = (s['p_vaddr'] + s['p_memsz'] + 0xfff) & ~0xfff
            u.mem_map(lo, hi - lo)
            u.mem_write(s['p_vaddr'], s.data())
        for base, size in [(HEAP, 0x400000), (STACK - 0x100000, 0x100000), (STUBS, 0x10000), (STOP, 0x1000)]:
            u.mem_map(base, size)
        self.sym = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols() if s.name and s['st_value']}
        ae = ELFFile(open(addon, 'rb'))
        self.addon = {s.name: s['st_value'] for s in ae.get_section_by_name('.symtab').iter_symbols() if s.name}
        # PLT entry i (16 bytes each after a 32-byte header) <-> .rel.plt[i].
        plt = elf.get_section_by_name('.plt')['sh_addr']
        rel = elf.get_section_by_name('.rel.plt'); dyn = elf.get_section_by_name('.dynsym')
        for i, r in enumerate(rel.iter_relocations()):
            self.sym.setdefault(dyn.get_symbol(r['r_info_sym']).name.split('@')[0], plt + 32 + 16 * i)
        self.stubs = {}
        self.allowed = []
        self.heap = HEAP
        self.next_stub = STUBS
        self.calls = []
        self.error = None
        u.hook_add(UC_HOOK_CODE, self._hook)
        # R15: Linux system calls (MIPS o32: v0 = number, a0-a2 args; result in v0, a3 = 1 on error).
        # Defaults: time() returns self.time; any other call must be modeled by the test.
        self.time = 1765700000
        self.syscalls = {4013: lambda e: e.time}
        self.syscall_log = []
        u.hook_add(UC_HOOK_INTR, self._intr)

    # memory helpers
    def r32(self, a): return struct.unpack('<I', self.u.mem_read(a, 4))[0]
    def w32(self, a, v): self.u.mem_write(a, struct.pack('<I', v & 0xffffffff))
    def cstr(self, a):
        b = bytearray()
        while (c := self.u.mem_read(a + len(b), 1)[0]): b.append(c)
        return b.decode('latin1')
    def wstr(self, a, cap=512):
        out = []
        for i in range(cap):
            c = struct.unpack('<H', self.u.mem_read(a + 2 * i, 2))[0]
            if not c: break
            out.append(c)
        return struct.pack(f'<{len(out)}H', *out).decode('utf-16le', 'surrogatepass')
    def put_wstr(self, a, s): self.u.mem_write(a, s.encode('utf-16le') + b'\0\0')
    def alloc(self, n):
        p = self.heap; self.heap += (n + 15) & ~15
        self.u.mem_write(p, b'\0' * n); return p
    def arg(self, i):
        if i < 4: return self.u.reg_read(A[i])
        return self.r32(self.u.reg_read(UC_MIPS_REG_SP) + 4 * i)

    # call routing
    def stub(self, where, fn):
        a = self.sym[where] if isinstance(where, str) else where
        self.stubs[a] = fn; return a
    def fake(self, fn):
        """Allocate a fake function address (for vtables) handled by fn."""
        a = self.next_stub; self.next_stub += 4; self.stubs[a] = fn; return a
    def allow(self, lo, hi): self.allowed.append((lo, hi))

    def _intr(self, u, intno, _):
        n = u.reg_read(UC_MIPS_REG_V0)
        if intno != 17 or n not in self.syscalls:
            self.error = AssertionError(f'unmodeled syscall {n} (exception {intno}) at {u.reg_read(UC_MIPS_REG_PC):#x}')
            u.emu_stop(); return
        self.syscall_log.append(n)
        try:
            v = self.syscalls[n](self)
        except Exception as e:
            self.error = e; u.emu_stop(); return
        err = v is not None and v < 0
        u.reg_write(UC_MIPS_REG_V0, (-v if err else (v or 0)) & 0xffffffff)
        u.reg_write(UC_MIPS_REG_A3, 1 if err else 0)

    def _hook(self, u, addr, size, _):
        if addr in self.stubs:
            try:
                v = self.stubs[addr](self)
            except Exception as e:  # surface model failures as test failures
                self.error = e; u.emu_stop(); return
            u.reg_write(UC_MIPS_REG_V0, (v or 0) & 0xffffffff)
            u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA))
            return
        if addr >= 0x900000 or addr == STOP:
            return
        if any(lo <= addr < hi for lo, hi in self.allowed):
            return
        self.error = AssertionError(f'unmodeled native code at {addr:#x}')
        u.emu_stop()

    def call(self, fn, *args):
        a = self.addon[fn] if isinstance(fn, str) and fn in self.addon else (self.sym[fn] if isinstance(fn, str) else fn)
        u = self.u
        sp = STACK - 0x1000
        for i, v in enumerate(args):
            if i < 4: u.reg_write(A[i], v & 0xffffffff)
            else: self.w32(sp + 4 * i, v)
        for r, v in [(UC_MIPS_REG_SP, sp), (UC_MIPS_REG_RA, STOP), (UC_MIPS_REG_T9, a)]:
            u.reg_write(r, v)
        self.error = None
        try:
            u.emu_start(a, STOP, count=5_000_000)
        except UcError as e:
            raise AssertionError(f'emulation fault {e} at {u.reg_read(UC_MIPS_REG_PC):#x}')
        if self.error: raise self.error
        assert u.reg_read(UC_MIPS_REG_PC) == STOP, f'did not return: pc={u.reg_read(UC_MIPS_REG_PC):#x}'
        return u.reg_read(UC_MIPS_REG_V0)
