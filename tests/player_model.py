"""The emulator player model shared by test_r15.py and test_r16.py: the compiled addon runs for real;
the player's playback state, files, system calls and SQLite are Python models (moved out of test_r15.py in R16)."""
import calendar, sqlite3, struct, sys
from pathlib import Path
from emu import Emu, ROOT
sys.path.insert(0, str(ROOT / 'tools'))
from gen_library_sql import expand
from player_db import SCHEMA, COLS

T = lambda y, m, d, h=12, mi=0: calendar.timegm((y, m, d, h, mi, 0))
LOG, RESUME = '/data/cassette-listens.log', '/data/cassette-resume.cfg'


def cbytes(e, a):
    out = bytearray()
    while True:
        c = e.u.mem_read(a + len(out), 1)[0]
        if not c: return bytes(out)
        out.append(c)


Z = '\0'   # the hidden terminator the player stores at the end of every text value (R15.1)


class Player:
    def __init__(self):
        e = self.e = Emu()
        self.files = {}; self.handles = {}; self.next_h = 0x7100
        self.path = ''; self.pos = 0; self.total = 0; self.state = 1
        self.calls = []; self.mtimes = {}; self.rtc = []; self.clock_sets = []
        self.db = sqlite3.connect(':memory:', isolation_level=None)
        for s in SCHEMA: self.db.execute(s)
        self.st = {}; self.next_st = 0x7800
        s = e.stub
        # playback
        s(0x430080, self.get_param); s(0x430cc0, lambda e: self.state); s(0x48a100, lambda e: 0)
        s(0x42fac0, lambda e: self.calls.append(('set_param', e.arg(0), e.arg(1), e.arg(2))))
        s(0x431640, self.seek); s(0x430de0, lambda e: self.calls.append(('play',)))
        # files
        s(0x491000, self.open); s(0x4910a0, self.read); s(0x4910e0, self.write); s(0x491080, self.close)
        s(0x491160, self.fseek); s(0x491140, lambda e: self.handles[e.arg(0)][1])
        s(0x4916a0, lambda e: 0 if e.wstr(e.arg(0)) in self.files else -1)
        s(0x491180, lambda e: self.files.pop(e.wstr(e.arg(0)), None) and 0)
        s(0x491300, self.rename); s(0x490c20, self.transform)
        # playlists (lg_m3ufile_create3_v2)
        s(0x43a100, self.create_playlist)
        # SQLite
        s('sqlite3_prepare_v2', self.prepare); s('sqlite3_step', self.step); s('sqlite3_finalize', lambda e: self.st.pop(e.arg(0)) and 0)
        s('sqlite3_reset', self.reset); s('sqlite3_column_text', self.col_text); s('sqlite3_column_int', self.col_int)
        s('sqlite3_bind_text', self.bind_text); s('sqlite3_bind_int', self.bind_int); s('sqlite3_exec', self.exec)
        s('sqlite3_free', lambda e: 0)
        g = e.alloc(16); e.w32(g, 0xD0D0); e.w32(0x789d50, g)
        # system calls
        e.syscalls.update({4079: self.settime, 4005: self.sys_open, 4054: self.ioctl, 4006: lambda e: 0, 4213: self.stat})
        self.exec_log = []; self.prep_log = []

    # ---- playback
    def get_param(self, e):
        if e.arg(0) == 2: self.e.put_wstr(e.arg(1), self.path)
        elif e.arg(0) == 5: e.w32(e.arg(1), self.pos); e.w32(e.arg(2), self.total)
        else: raise AssertionError(f'get_param {e.arg(0)}')
        return 0
    def seek(self, e): self.calls.append(('seek', e.arg(0))); self.pos = e.arg(0)
    def play_track(self, path, total, pos=0): self.path, self.total, self.pos, self.state = path, total, pos, 0
    def tick(self, advance=500, n=1):
        """n periods of 0.5 s; while playing the position advances by `advance` ms each."""
        for _ in range(n):
            if self.state == 0: self.pos = min(self.pos + advance, self.total)
            self.e.w32(self.e.addon['ls_cnt'], 49)
            self.e.call('listen_delay', 10)
            self.e.time += 1 if advance >= 500 else 0
    def listens(self): return self.files.get(LOG, b'').decode().splitlines()

    # ---- files
    def open(self, e):
        p, mode = e.wstr(e.arg(0)), e.cstr(e.arg(1))
        if p.startswith('a:\\') and getattr(self, 'card_missing', False): return 0
        if mode.startswith('r'):
            if p not in self.files: return 0
        elif mode.startswith('w'): self.files[p] = bytearray()
        else: self.files.setdefault(p, bytearray())
        h = self.next_h; self.next_h += 16
        self.handles[h] = [p, len(self.files[p]) if mode.startswith('a') else 0, mode]; return h
    def read(self, e):
        h = self.handles[e.arg(3)]; d = self.files[h[0]]; n = e.arg(1) * e.arg(2)
        b = bytes(d[h[1]:h[1] + n]); h[1] += len(b); e.u.mem_write(e.arg(0), b); return len(b)
    def write(self, e):
        h = self.handles[e.arg(3)]; n = e.arg(1) * e.arg(2); b = bytes(e.u.mem_read(e.arg(0), n))
        d = self.files[h[0]]
        if h[2].startswith('a'): h[1] = len(d)
        d[h[1]:h[1] + n] = b; h[1] += n; return n
    def close(self, e): self.handles.pop(e.arg(0)); return 0
    def fseek(self, e):
        h = self.handles[e.arg(0)]; off = struct.unpack('<i', struct.pack('<I', e.arg(1)))[0]
        h[1] = off if e.arg(2) == 0 else len(self.files[h[0]]) + off if e.arg(2) == 2 else h[1] + off; return 0
    def rename(self, e): self.files[e.wstr(e.arg(1))] = self.files.pop(e.wstr(e.arg(0))); return 0
    def transform(self, e):
        p = cbytes(e, e.arg(0))
        assert p[:3] == b'a:\\', p
        out = b'/mnt/sd_0/' + p[3:].replace(b'\\', b'/'); e.u.mem_write(e.arg(1), out + b'\0'); return 0

    # ---- system calls
    def settime(self, e):
        sec = e.r32(e.arg(0)); self.clock_sets.append(sec); e.time = sec; return 0
    def sys_open(self, e): return 3 if e.cstr(e.arg(0)) == '/dev/rtc0' and not getattr(self, 'no_rtc', False) else -2
    def ioctl(self, e):
        assert e.arg(0) == 3 and e.arg(1) == 0x8024700a
        self.rtc.append(struct.unpack('<9i', e.u.mem_read(e.arg(2), 36))); return 0
    def stat(self, e):
        p = cbytes(e, e.arg(0)).decode()
        if p not in self.mtimes: return -2
        e.u.mem_write(e.arg(1), b'\0' * 104); e.w32(e.arg(1) + 72, self.mtimes[p]); return 0

    # ---- playlists
    def create_playlist(self, e):
        name = e.wstr(e.arg(1)); key = e.wstr(e.arg(0)) + name + '.m3u'
        if self.db.execute('SELECT 1 FROM PLAYLIST_TABLE WHERE path=?', (key + Z,)).fetchone(): return 2
        pid = (self.db.execute('SELECT MAX(id) FROM PLAYLIST_TABLE').fetchone()[0] or 0) + 1
        # Like the player: text is stored with its terminating NUL (it binds strings with their terminator).
        self.db.execute('INSERT INTO PLAYLIST_TABLE VALUES (?,?,?,?,0)', (pid, key + Z, name + '.m3u' + Z, name[:1] + Z))
        self.db.execute(f'CREATE TABLE m3u_{pid}({COLS})'); self.calls.append(('create', name)); return 0
    def playlist(self, name):
        r = self.db.execute('SELECT id FROM PLAYLIST_TABLE WHERE path=?', ('data\\playlist\\' + name + '.m3u' + Z,)).fetchone()
        return None if r is None else [p.rstrip(Z) for (p,) in self.db.execute(f'SELECT path FROM m3u_{r[0]} ORDER BY rowid')]

    # ---- SQLite (a real database behind the C glue)
    def prepare(self, e):
        sql = e.cstr(e.arg(1)); assert e.arg(2) == 0xffffffff
        h = self.next_st; self.next_st += 16; self.st[h] = {'sql': sql, 'b': {}, 'rows': None, 'i': 0}
        self.prep_log.append(sql)
        e.w32(e.arg(3), h); return 0
    def step(self, e):
        st = self.st[e.arg(0)]
        if st['rows'] is None:
            n = max(st['b'], default=0); args = [st['b'].get(i + 1) for i in range(n)]
            st['rows'] = self.db.execute(st['sql'], args).fetchall(); st['i'] = 0
        st['i'] += 1; return 100 if st['i'] <= len(st['rows']) else 101
    def reset(self, e): st = self.st[e.arg(0)]; st['rows'] = None; st['i'] = 0; return 0
    def value(self, e): st = self.st[e.arg(0)]; return st['rows'][st['i'] - 1][e.arg(1)]
    def col_text(self, e):
        v = self.value(e)
        if v is None: return 0
        b = str(v).encode() + b'\0'; a = e.alloc(len(b)); e.u.mem_write(a, b); return a
    def col_int(self, e): v = self.value(e); return int(v or 0)
    def bind_text(self, e):
        assert e.arg(3) == 0xffffffff and e.arg(4) == 0xffffffff
        self.st[e.arg(0)]['b'][e.arg(1)] = cbytes(e, e.arg(2)).decode(); return 0
    def bind_int(self, e): self.st[e.arg(0)]['b'][e.arg(1)] = struct.unpack('<i', struct.pack('<I', e.arg(2)))[0]; return 0
    def exec(self, e):
        sql = e.cstr(e.arg(1)); self.exec_log.append(sql); buf = ''
        try:
            for line in sql.splitlines(keepends=True):
                buf += line
                if sqlite3.complete_statement(buf): self.db.execute(buf); buf = ''
            if buf.strip(): self.db.execute(buf)
        except sqlite3.Error as x:
            m = str(x).encode() + b'\0'; a = e.alloc(len(m)); e.u.mem_write(a, m); e.w32(e.arg(4), a); return 1
        return 0
