"""R18.2 "Album years" row in Settings (lg_activity_play_set): run the real native settings code (the row
fill with sort and module ids, the row builder 0x4af060 and the OK handler 0x4b1220) with the addon. The GUI framework
is modeled at its API boundary (test_menu.Gui); SQLite calls go to a real database with the player's
table definitions, holding text with the player's hidden trailing NUL.

Checks:
 - the list gets "Cassette animation" (R11) and "Album years" after the 15 stock rows, which are built
   exactly as by the stock player;
 - "Album years" is a label plus an On/Off value, laid out like the stock Gapless play row;
 - OK on the stock rows does what the stock player does; OK on "Album years" toggles the setting, applies it to the
   library (Name (Year)), updates the On/Off text and shows a message; toggling back restores the
   database byte for byte; during a library update it only shows a message.
"""
import sqlite3, struct, sys, tempfile
from pathlib import Path
from emu import Emu, ROOT
from test_menu import Gui
from player_db import SCHEMA
sys.path.insert(0, str(ROOT / 'tools'))
from gen_library_sql import expand

SYS_SET_KEYS = {'language': 'Language Selection', 'theme': 'Theme Selection', 'show_set': 'Display Settings',
                'bluetooth_set': 'Bluetooth Settings', 'usb_mode': 'USB Mode', 'font_size': 'Font Size',
                'restore': 'System Restore', 'upgrade': 'Update Firmware', 'about_dev': 'Device Information',
                'on': 'On', 'off': 'Off', 'dac': 'DAC', 'usb': 'USB', 'small': 'Small', 'medium': 'Mid', 'big': 'Large',
                'theme1': 'Theme A', 'theme2': 'Theme B', 'theme3': 'Theme C'}
DB_HANDLE = 0x0ab0000


class Db:
    """sqlite3_exec / prepare_v2 / step / column / bind / finalize on a real database."""
    def __init__(self, e, path):
        self.e = e; self.c = sqlite3.connect(path, isolation_level=None)
        self.c.create_collation('pinyin', lambda a, b: (a.lower() > b.lower()) - (a.lower() < b.lower()))
        self.st = {}; self.n = 0x0ac0000; self.execs = []
        s = e.stub
        s(0x57e0c0, self.exec_); s(0x593e80, self.prepare); s(0x57d360, self.step); s(0x52b860, self.col_int)
        s(0x55f420, self.finalize); s(0x53e600, self.bind_int); s(0x51d360, lambda e: 0)
        g = e.alloc(16); e.w32(g, DB_HANDLE); e.w32(0x789d50, g)
    def exec_(self, e):
        sql = e.cstr(e.arg(1)); self.execs.append(sql.split('\n')[0][:60])
        try:
            buf = ''
            for line in sql.splitlines(keepends=True):   # statement by statement (executescript would commit first)
                buf += line
                if sqlite3.complete_statement(buf): self.c.execute(buf); buf = ''
            if buf.strip(): self.c.execute(buf)
            return 0
        except sqlite3.Error as x:
            raise AssertionError(f'SQL failed: {x}: {sql[:200]}')
    def prepare(self, e):
        self.n += 16; self.st[self.n] = {'sql': e.cstr(e.arg(1)), 'args': {}, 'rows': None}
        e.w32(e.arg(3), self.n); return 0
    def bind_int(self, e): self.st[e.arg(0)]['args'][e.arg(1)] = e.arg(2); return 0
    def step(self, e):
        s = self.st[e.arg(0)]
        if s['rows'] is None:
            args = [s['args'][k] for k in sorted(s['args'])]
            s['rows'] = list(self.c.execute(s['sql'], args)); s['i'] = -1
        s['i'] += 1
        return 100 if s['i'] < len(s['rows']) else 101
    def col_int(self, e): s = self.st[e.arg(0)]; return s['rows'][s['i']][e.arg(1)]
    def finalize(self, e): self.st.pop(e.arg(0), None); return 0


def library(path):
    c = sqlite3.connect(path)
    for s in SCHEMA: c.execute(s)
    z = '\0'
    rows = [('Souvlaki', 'Slowdive', 1993, 'Alison'), ('Souvlaki', 'Slowdive', 1993, 'Machine Gun'),
            ('Slowdive (1990)', 'Slowdive', 1990, 'Avalyn I'), ('Slowdive (2017)', 'Slowdive', 2017, 'Slomo'),
            ('Pablo Honey', 'Radiohead', 0, 'Creep'), ('Pablo Honey', 'Radiohead', 1993, 'You'),
            ('Unknown Album', 'X', 2001, 'Song'), ('Untitled', 'Y', 0, 'Nothing')]
    for i, (al, ar, yr, nm) in enumerate(rows):
        c.execute('INSERT INTO MEDIA_TABLE VALUES (?,?,?,?,?,?,?,?,0,0,0,-1,?,0,44100,16,0,2,9,?)',
                  (i + 1, f'a:\\Music\\{ar}\\{al}\\{nm}.flac' + z, nm + z, al + z, ar + z, 'Rock' + z, yr, i + 1, nm[0], ''))
    for i, al in enumerate(sorted({r[0] for r in rows}, key=str.lower)):
        c.execute('INSERT INTO ALBUM_TABLE VALUES (?,?,?,?)', (i + 1, al + z, al[0], 2))
    c.execute('INSERT INTO COLLECT_TABLE SELECT * FROM MEDIA_TABLE WHERE rowid=1')
    c.commit(); c.close()


def dump(path):
    c = sqlite3.connect(path)
    out = [list(c.execute(f'SELECT * FROM {t} ORDER BY rowid')) for t in ('MEDIA_TABLE', 'ALBUM_TABLE', 'COLLECT_TABLE', 'HISTORY_TABLE')]
    c.close(); return out


PLAY_SET_KEYS = {'update': 'Update music library', 'eq': 'EQ', 'play_mode': 'Play mode', 'bt_output': 'Bluetooth output',
                 'gain': 'Gain', 'replaygain_type': 'ReplayGain', 'balance': 'Balance', 'cover': 'Album art',
                 'wall_painting': 'Wallpaper', 'lyric': 'Lyrics', 'gapless_play': 'Gapless play',
                 'bkpoint_play': 'Resume playback', 'fixed_vol_type': 'Fixed volume', 'fixed_vol': 'Volume limit',
                 'album_skip': 'Album skip', 'on': 'On', 'off': 'Off'}


class Settings:
    """The Settings activity (lg_activity_play_set) on a player build (stock or patched)."""
    def __init__(self, player, db_path):
        self.e = e = Emu(player=player) if player else Emu()
        self.g = g = Gui(e)
        e.allow(0x4ae680, 0x4ae6c0)      # play_set_list_sort_cmp
        e.allow(0x4aea20, 0x4aef20)      # text view helper
        e.allow(0x4af060, 0x4b01a0)      # row builder
        e.allow(0x4b01a0, 0x4b1220)      # value change (OK on most rows)
        e.allow(0x4b1220, 0x4b1440)      # OK handler
        e.allow(0x4b1440, 0x4b1680)      # key listener
        e.allow(0x4b17a0, 0x4b2120)      # lg_get_modular_id (to the fill)
        e.allow(0x4b2120, 0x4b22a0)      # fill
        e.allow(0x474000, 0x476000)      # lg_list_* (the real lists)
        self.sysdata = {}
        s = e.stub
        s('lg_system_data_get', lambda e: self.sysdata.get(e.arg(0), 0))
        s('lg_system_data_set', lambda e: self.sysdata.__setitem__(e.arg(0), e.arg(1)) or 0)
        s('lg_malloc', lambda e: e.alloc(e.arg(0))); s('lg_free', lambda e: 0)
        s('memcpy', lambda e: (e.u.mem_write(e.arg(0), bytes(e.u.mem_read(e.arg(1), e.arg(2)))), e.arg(0))[1])
        s('memmove', lambda e: (e.u.mem_write(e.arg(0), bytes(e.u.mem_read(e.arg(1), e.arg(2)))), e.arg(0))[1])
        s(0x746590, lambda e: (e.u.mem_write(e.arg(0), bytes([e.arg(1) & 0xff]) * e.arg(2)), e.arg(0))[1])   # memset
        s(0x746790, lambda e: len(e.cstr(e.arg(0)).encode('latin1')))                                         # strlen
        s('lg_lock_mutex', lambda e: 0); s('lg_unlock_mutex', lambda e: 0)
        def wcscpy(e):                                     # 16-bit units, copied as raw bytes
            d, src, i = e.arg(0), e.arg(1), 0
            while True:
                u = bytes(e.u.mem_read(src + 2 * i, 2)); e.u.mem_write(d + 2 * i, u); i += 1
                if u == b'\0\0': return d
        s(0x41bb60, wcscpy)
        s('lg_context_update', lambda e: 0)
        self.files = {}                                    # Cassette animation setting file (lfopenW/lfwrite/...)
        s(0x491000, lambda e: 0x6100); s(0x4910e0, lambda e: e.arg(1) * e.arg(2)); s(0x491080, lambda e: 0)
        s(0x491300, lambda e: self.files.__setitem__('cassette-view.cfg', 1) or 0)
        s('lg_get_text_from_ini', self.ini)
        def child(e):
            o = g.objs.get(e.arg(0)); k = o['children'] if o else []
            return k[e.arg(1)] if e.arg(1) < len(k) else 0
        s('lg_viewgroup_get_child_view', child)
        s('lg_view_redraw', lambda e: setattr(g, 'redraws', g.redraws + 1) or 0)
        self.msgs = []
        self.started = g.started
        self.db = Db(e, db_path) if db_path else None
        create_view = e.stubs[e.sym['lg_create_object']]
        def create(e):
            if e.arg(0) == 8:                             # lg_dialog_msg (message popup)
                p = e.alloc(0x100); self.msgs.append(p)
                for off in (0x6c, 0x58, 0x70): e.w32(p + off, e.fake(lambda e: 0))
                return p
            v = create_view(e)
            if v: e.w32(v, e.arg(1))                      # first word: class name ("lg_textview")
            return v
        s('lg_create_object', create)
        self.act = e.alloc(0x400)
        self.listview = e.alloc(0x200)
        g.objs[self.listview] = {'cls': 'lg_listview', 'children': [], 'hidden': False, 'data': self.act}
        e.w32(self.act + 0xfc, self.listview)
        popup = e.alloc(0x200); e.w32(popup + 0x4c, 2); e.w32(self.act + 0x144, popup)   # hidden popup
        self.root = e.alloc(0x40); g.objs[self.root] = {'cls': 'lg_viewgroup', 'children': [], 'hidden': False}
        e.w32(self.act + 0xf8, self.root)
        self.patched = e.r32(0x4b2878) >> 26 == 3       # jal cassette_settings_model (Cassette) or the stock bal
        if self.patched: e.w32(e.addon['setting_loaded'], 1)   # Cassette animation setting: default (On)
        g.objs[self.root]['data'] = self.act
        self.focus = 0
        e.w32(self.listview + 0x9c, e.fake(lambda e: self.focus))
    def ini(self, e):
        f, k = e.cstr(e.arg(0)), e.cstr(e.arg(1))
        assert f == 'play_set.ini', f
        e.put_wstr(e.arg(2), PLAY_SET_KEYS.get(k, k)); return 0
    def datalist(self):
        # on_create: room for the entries of 0x761950 that are >= 0, plus 2 on the patched player
        n = 15 + (2 if self.patched else 0)
        assert self.e.r32(0x4b23a0) == (0x24640002 if self.patched else 0x00602021)
        lst = self.e.call(0x475d40, n, 0x224)
        self.e.w32(self.act + 0x104, lst); self.e.w32(self.act + 0x108, 0x5157)
        self.e.w32(self.listview + 0x68, lst)
        assert self.e.call('cassette_settings_model' if self.patched else 0x4b2120, self.act) == 0
        self.items = [self.e.call(0x474580, lst, i) for i in range(self.e.r32(lst + 0xc))]
        return [(self.e.wstr(it + 8), self.e.r32(it + 4)) for it in self.items]
    def build(self, i, row, focused):
        return self.e.call('cassette_settings_row' if self.patched else 0x4af060, self.listview, i, row, focused)
    def row(self, i, focused=0):
        r = self.build(i, 0, focused)
        if not r: return None
        return [(self.g.objs[c].get('text'), self.g.objs[c].get('rect')) for c in self.g.objs[r]['children']]
    def ok(self, i):
        r = self.build(i, 0, 1)                           # the focused row on screen: rows view +0x64
        rows = self.e.alloc(0x40); self.g.objs[rows] = {'cls': 'lg_viewgroup', 'children': [r], 'hidden': False}
        self.e.w32(self.listview + 0x64, rows); self.e.w32(self.listview + 0x70, i); self.e.w32(self.listview + 0xc4, i)
        self.focus = i
        ev = self.e.alloc(16); self.e.w32(ev + 4, 2); self.e.w32(ev + 8, 0x10)
        before = len(self.started)
        rc = self.e.call('cassette_settings_key' if self.patched else 0x4b1440, self.root, ev)
        return rc, self.started[before:]


def main():
    tmp = Path(tempfile.mkdtemp())
    stock_player = ROOT / 'build/hiby_player.stock'
    st, r18 = Settings(stock_player, None), Settings(None, None)
    sl, rl = st.datalist(), r18.datalist()
    assert rl[:-2] == sl and rl[-2:] == [('Cassette animation', 0xffffffff), ('Album years', 0xfffffffe)], (sl, rl)
    assert [m for _, m in sl] == list(range(15)), sl
    built = 0
    for i in range(len(sl)):
        for f in (0, 1):
            def outcome(x):
                try: return x.row(i, f)
                except AssertionError as err: return str(err).split(' at ')[0]   # rows needing lists this model lacks
            a, b = outcome(st), outcome(r18)
            assert a == b, (i, a, b)
            built += isinstance(a, list)
    assert r18.row(15)[0][0] == 'Cassette animation'
    print(f'PASS Settings: {len(rl)} rows, rows 0-14 (Update ... Album skip) same as stock ({built // 2} fully built), '
          'then "Cassette animation" and "Album years"')
    lib = tmp / 'usr_data.db'; library(lib); start = dump(lib)
    s = Settings(None, lib)
    last = len(s.datalist()) - 1
    assert s.e.r32(s.e.addon['years_menu_index']) == last == 16
    r = s.row(last)
    gapless = st.row(10)                                  # stock Gapless play row: label + On/Off
    assert [x[1] for x in r] == [x[1] for x in gapless], (r, gapless)
    assert r == [('Album years', (0xa, 0, 0xdc, 0x1e)), ('Off', (0xe6, 0, 0x50, 0x1e))], r
    print('PASS row "Album years | Off" uses the stock Gapless play row layout:', r, 'Gapless:', gapless)
    rc, started = s.ok(last)
    assert not started
    shown = lambda: s.g.objs[[c for c in s.g.objs if s.g.objs[c].get('text') in ('On', 'Off')][-1]]['text']
    assert shown() == 'On' and s.g.redraws >= 1 and len(s.msgs) == 1
    c = sqlite3.connect(lib)
    albums = [a.rstrip('\0') for (a,) in c.execute('SELECT album FROM ALBUM_TABLE ORDER BY rowid')]
    assert all(a.endswith('\0') for (a,) in c.execute('SELECT album FROM MEDIA_TABLE'))
    assert albums == ['Pablo Honey (1993)', 'Slowdive (1990)', 'Slowdive (2017)', 'Souvlaki (1993)', 'Unknown Album', 'Untitled'], albums
    assert c.execute("SELECT album FROM COLLECT_TABLE").fetchone()[0] == 'Souvlaki (1993)\0'
    assert c.execute("SELECT v FROM CASSETTE_STATE WHERE k='album_years'").fetchone()[0] == 1
    c.close()
    print('PASS OK on "Album years": On, message shown, albums', albums)
    s.ok(last)
    assert shown() == 'Off' and len(s.msgs) == 2
    assert dump(lib) == start, 'switching off must restore the library exactly'
    print('PASS OK again: Off, library restored byte for byte')
    s.e.w32(s.e.addon['stats_scan_active'], 1)
    s.ok(last)
    assert len(s.msgs) == 3 and dump(lib) == start and shown() == 'Off'
    s.e.w32(s.e.addon['stats_scan_active'], 0)
    print('PASS during a library update: message only, nothing changed')
    # OK on the stock rows does what the stock player does
    for i in range(15):
        a_, b_ = Settings(stock_player, None), Settings(None, None)
        a_.datalist(); b_.datalist()
        def outcome(x):
            try: return x.ok(i), x.g.redraws, len(x.msgs), sorted(x.sysdata.items())
            except AssertionError as err: return str(err).split(' at ')[0]    # dialogs this model doesn't cover: same place in both
        a, b = outcome(a_), outcome(b_)
        assert a == b, (i, a, b)
        print(f'  row {i}: {a}')
    print('PASS OK on rows 0-14: same result as the stock player')
    c = Settings(None, lib); c.datalist(); rc, _ = c.ok(15)
    assert rc == 1 and c.row(15)[1][0] == 'Off' and len(c.msgs) == 0 and c.row(16)[1][0] == 'Off'
    print('PASS OK on "Cassette animation" still toggles it (Off), Album years unchanged')
    # System Settings is stock again
    for a, w in [(0x4a275c, 0x24040009), (0x4a2ac8, 0x0411fecd), (0x4a1cf4, 0x8fbf025c), (0x4a37a4, 0x00001021)]:
        assert r18.e.r32(a) == w, hex(a)
    print('PASS System Settings code is stock again')


def scan_years():
    """R18.1: the scan's tag copy (patched jal sites) also stores the year tag 0x209 at record+0x30c."""
    e = Emu()
    for a in (0x504e10, 0x50552c, 0x505d4c, 0x5064bc):
        assert e.r32(a) == 0x0c000000 | ((e.addon['ay_scan_meta'] >> 2) & 0x3ffffff), hex(a)
    assert e.r32(0x503308) == 0x0c1400d8                       # the other table's path is unchanged
    e.allow(0x5002c0, 0x500360)                                 # real tag lookup (tries formats 4, 2, 0)
    copied = []
    e.stub(0x500360, lambda e: copied.append((e.arg(0), e.arg(1))) or 0)
    tag = {}
    asked = []
    def meta_get(e):
        asked.append((e.arg(1), e.arg(2)))
        return tag.get((e.arg(1), e.arg(2)), 0)
    e.stub(0x5cc7b4, meta_get)
    def item(kind, value):
        it = e.alloc(0x20); e.w32(it, kind); e.w32(it + 0x10, value); return it
    def wide(s): p = e.alloc(2 * len(s) + 2); e.u.mem_write(p, s.encode('utf-16-le') + b'\0\0'); return p
    def narrow(s): p = e.alloc(len(s) + 1); e.u.mem_write(p, s.encode() + b'\0'); return p
    cases = [('UTF-16 "2017-05-05"', {(0x209, 4): item(4, wide('2017-05-05'))}, 2017),
             ('UTF-16 " 1990"', {(0x209, 4): item(4, wide(' 1990'))}, 1990),
             ('8-bit "1993-06-01" (format 2)', {(0x209, 2): item(1, narrow('1993-06-01'))}, 1993),
             ('integer 1984', {(0x209, 0): item(2, 1984)}, 1984),
             ('no year tag', {}, 0), ('empty value', {(0x209, 4): item(4, 0)}, 0),
             ('text without a number', {(0x209, 4): item(4, wide('unknown'))}, 0)]
    meta = e.alloc(16)
    for name, t, want in cases:
        tag.clear(); tag.update(t); rec = e.alloc(0x340)
        e.call('ay_scan_meta', meta, rec)
        assert copied[-1] == (meta, rec)
        got = e.r32(rec + 0x30c)
        assert got == want, (name, got)
        print(f'PASS scan year from {name}: {got}')
    assert (0x209, 4) in asked


if __name__ == '__main__':
    main()
    scan_years()
