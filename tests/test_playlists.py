"""R13 SD-card playlist import, executed through the real native scan worker
(0x4c1220) and native playlist create/add/remove code. File system, SQLite
and the music database are modeled at their API boundaries.
"""
import struct
from pathlib import Path
from emu import Emu, STOP

SONGS = ['a:\\Music\\Artist\\01 Song.flac', 'a:\\Music\\Artist\\02 Song.flac',
         'a:\\Music\\Ünïcode\\Café.flac', 'a:\\Other\\x.mp3', 'a:\\Music\\Artist\\03 Ünder.flac']
EXIT_FLAG = 0x761bd8
DEBUG = 'a:\\cassette-debug.txt'


def utf8(*lines, bom=True, eol='\r\n'):
    return (b'\xef\xbb\xbf' if bom else b'') + eol.join(lines).encode('utf-8') + eol.encode()


def build_card():
    files = {s: b'audio' for s in SONGS}
    files['a:\\Playlists\\Road Trip.m3u8'] = utf8(
        '#EXTM3U', '#EXTINF:123,Artist - Song', '../Music/Artist/01 Song.flac',
        '\\Music\\Artist\\02 Song.flac', 'E:\\Music\\Ünïcode\\Café.flac', '/mnt/sd_0/Other/x.mp3',
        'TF1:\\Music\\Artist\\03 Ünder.flac', 'http://radio.example/stream', 'missing.flac',
        './../Music/./Artist//01 Song.flac', '   ', '')
    # Latin-1 (Windows-1252) bytes, LF only, no BOM, playlist next to the songs.
    files['a:\\Music\\Album.m3u'] = '\n'.join(['Artist/02 Song.flac', 'Ünïcode/Café.flac', 'Artist/01 Song.flac']).encode('latin-1')
    files['a:\\Lists\\Win.m3u'] = b'\xff\xfe' + '..\\Music\\Artist\\01 Song.flac\r\n..\\Other\\x.mp3'.encode('utf-16le')
    files['a:\\Favourites.m3u'] = utf8('Music/Artist/01 Song.flac')
    files['a:\\._Road Trip.m3u8'] = b'junk'          # macOS metadata file
    files['a:\\.Trashes\\Old.m3u'] = utf8('Music/Artist/01 Song.flac')
    files['a:\\Music\\Artist\\notes.txt'] = b'x'
    return files


# R15: file dates for "Recently added", collected after the R14 tidy-up.
STATS_SCAN_SQL = ('SELECT path FROM temp.c_newf', 'INSERT OR IGNORE INTO main.CASSETTE_ADDED VALUES (?,?)',
                  "SELECT v FROM main.CASSETTE_STATE WHERE k='album_years'")   # R18 album years: off in this model


class World:
    def __init__(self, e, files):
        self.e = e; self.files = files; self.handles = {}; self.finds = {}; self.next = 0x100
        self.data = {}                     # /data files (registry)
        self.playlists = {}                # key -> {'id', 'name', 'songs': [(path, name, index)]}
        self.order = []; self.card = True; self.scan_result = 0; self.exit_after = None; self.dirs_listed = 0
        self.events = []
        s = e.stub
        s('lfindfirstW', self.findfirst); s('lfindnextW', self.findnext); s('lfindcloseW', self.findclose)
        s('lfaccessW', lambda e: 0 if e.wstr(e.arg(0)) in self.files else -1)
        s('lfopenW', self.open); s('lfread', self.read); s('lfwrite', self.write)
        s('lfclose', self.close); s('lfrename', self.rename)
        s('lg_music_update', self.scan); s('lg_get_music_update_exit_status', lambda e: e.r32(EXIT_FLAG))
        s('lg_get_record_count_in_table', lambda e: (e.arg(0) == 0xf or self.fail('table')) and len(self.playlists))
        s('lg_insert_into_music_db', self.insert_playlist)
        s('lg_insert_into_playlist_db', self.insert_song)
        s('lg_delete_playlist_table', self.delete_playlist)
        s('lg_get_id3msg', self.id3); s('lg_get_hl_param', lambda e: 0)
        # Small statement model: MAX(id), playlist id by path (bound UTF-16 text), entry count per m3u_<id>.
        self.stmts = {}; self.sql_log = []
        s('sqlite3_prepare_v2', self.prepare); s('sqlite3_step', self.step)
        s('sqlite3_bind_text16', self.bind); s('sqlite3_column_int', self.column_int)
        s('sqlite3_finalize', lambda e: (self.stmts.pop(e.arg(0)), 0)[1])
        # R14 library tidy-up: sqlite3_exec(db, sql, 0, 0, &err). Records the SQL; exec_fail makes the script fail.
        self.exec_log = []; self.exec_fail = False
        s('sqlite3_exec', self.exec_sql); s('sqlite3_free', lambda e: 0)
        for n in ['lg_lock_mutex', 'lg_unlock_mutex', 'lg_music_player_close', 'hl_notify_media_scan_state']: s(n, lambda e: 0)
        s('lg_end_thread', self.end_thread)
        # HiBy Link change notifications issued by the native playlist helpers (stock behaviour).
        self.notifies = 0
        s('bluetooth_hiby_media_reset_data', self.notify); s(0x437d80, self.notify)
        s('memset', lambda e: (e.u.mem_write(e.arg(0), bytes([e.arg(1) & 255]) * e.arg(2)), e.arg(0))[1])
        db = e.alloc(16); holder = e.alloc(16); e.w32(holder, db); e.w32(0x789d50, holder)

    def fail(self, why): raise AssertionError(why)
    def notify(self, e): self.notifies += 1; return 0
    def scan(self, e): self.events.append('scan'); return self.scan_result
    def end_thread(self, e): self.events.append(('done', e.r32(0x761bd0 + 0x14)))

    # directory API: attributes at +0x10, UTF-16 name at +0x1a
    def listing(self, d):
        names = {}
        for p in self.files:
            if p.lower().startswith(d.lower()) and len(p) > len(d):
                rest = p[len(d):]; head = rest.split('\\')[0]
                names[head] = '\\' in rest
        return sorted(names.items())
    def fill(self, buf, item):
        name, is_dir = item; e = self.e
        e.u.mem_write(buf, b'\0' * 576); e.w32(buf + 0x10, 0x10 if is_dir else 0x20)
        if name.startswith('.Trashes'): e.w32(buf + 0x10, 0x12)
        e.u.mem_write(buf + 0x1a, name.encode('utf-16le') + b'\0\0')
    def findfirst(self, e):
        pat = e.wstr(e.arg(0)); assert pat.endswith('\\*'), pat
        if not self.card: return -1
        if self.exit_after is not None:
            self.exit_after -= 1
            if self.exit_after < 0: e.w32(EXIT_FLAG, 1)
        items = self.listing(pat[:-1]); self.dirs_listed += 1
        if not items: return -1
        self.finds[e.arg(1)] = items[1:]; self.fill(e.arg(1), items[0]); return 0
    def findnext(self, e):
        rest = self.finds[e.arg(0)]
        if not rest: return -1
        self.fill(e.arg(0), rest.pop(0)); return 0
    def findclose(self, e): self.finds.pop(e.arg(0)); return 0

    # stdio-like file API
    def open(self, e):
        path, mode = e.wstr(e.arg(0)), e.cstr(e.arg(1))
        if mode == 'rb':
            src = self.data if path.startswith('/data/') else self.files
            if path not in src: return 0
            data = bytearray(src[path])
        else:
            assert mode == 'wb' and (path.startswith('/data/') or path == DEBUG), (path, mode); data = bytearray()
        h = self.next; self.next += 1; self.handles[h] = [path, mode, data, 0]; return h
    def read(self, e):
        h = self.handles[e.arg(3)]; n = e.arg(1) * e.arg(2); chunk = bytes(h[2][h[3]:h[3] + n]); h[3] += len(chunk)
        # Native lfread/lfwrite return fread()/fwrite() * size, i.e. BYTES, not items (0x4910cc, 0x49110c).
        e.u.mem_write(e.arg(0), chunk); return (len(chunk) // e.arg(1)) * e.arg(1)
    def write(self, e):
        h = self.handles[e.arg(3)]; h[2] += e.u.mem_read(e.arg(0), e.arg(1) * e.arg(2)); return e.arg(1) * e.arg(2)
    def close(self, e):
        path, mode, data, _ = self.handles.pop(e.arg(0))
        if mode == 'wb': (self.files if path == DEBUG else self.data)[path] = bytes(data)
        return 0
    def rename(self, e):
        a, b = e.wstr(e.arg(0)), e.wstr(e.arg(1)); self.data[b] = self.data.pop(a); return 0

    # music database model
    def insert_playlist(self, e):
        assert e.arg(0) == 0x12 and e.arg(1) == 0 and e.arg(3) == 0 and e.arg(4) == 0
        rec = e.arg(2); key = e.wstr(rec + 4); pid = e.r32(rec)
        if key in self.playlists: return 19            # SQLITE_CONSTRAINT: PRIMARY KEY(path)
        assert pid not in [p['id'] for p in self.playlists.values()], f'id {pid} reused'
        self.playlists[key] = {'id': pid, 'name': e.wstr(rec + 0x20c), 'songs': []}; self.order.append(('create', key))
        return 0
    def insert_song(self, e):
        rec, key = e.arg(0), e.wstr(e.arg(1))
        assert key in self.playlists, key
        assert e.r32(rec + 0x418) == 0 and e.r32(rec + 0x420) == 0xffffffff and e.r32(rec + 0x424) == 0xffffffff
        song = (e.wstr(rec + 4), e.wstr(rec + 0x20c), e.r32(rec + 0x428))
        assert song[0] in self.files, song
        self.playlists[key]['songs'].append(song); return 0
    def delete_playlist(self, e):
        key = e.wstr(e.arg(0)); self.order.append(('delete', key)); self.playlists.pop(key, None); return 0
    def id3(self, e): assert e.r32(e.arg(0) + 0x424) == 0xffffffff; return 0
    def prepare(self, e):
        sql = e.cstr(e.arg(1)); assert e.arg(2) == 0xffffffff; self.sql_log.append(sql)
        assert sql in ('SELECT MAX(id) FROM PLAYLIST_TABLE', 'SELECT id FROM PLAYLIST_TABLE WHERE path=?') \
            or sql.startswith('SELECT COUNT(*) FROM m3u_') or sql in STATS_SCAN_SQL, sql
        h = 0x5717 + 16 * len(self.sql_log); self.stmts[h] = {'sql': sql, 'bind': None, 'done': False}
        e.w32(e.arg(3), h); return 0
    def exec_sql(self, e):
        sql = e.cstr(e.arg(1)); self.exec_log.append(sql)
        if self.exec_fail and sql.startswith('DROP TABLE IF EXISTS temp.c_t'):
            msg = self.e.alloc(32); self.e.u.mem_write(msg, b'no such table: X\0'); self.e.w32(e.arg(4), msg); return 1
        return 0
    def bind(self, e):
        st = self.stmts[e.arg(0)]; assert e.arg(1) == 1 and e.arg(3) == 0xffffffff and e.arg(4) == 0xffffffff
        st['bind'] = e.wstr(e.arg(2)); return 0
    def row(self, st):
        sql = st['sql']
        if sql in STATS_SCAN_SQL: return None      # R15 stats_scan: no new files in this model (tests/test_r15.py covers it)
        if sql.startswith('SELECT MAX(id)'): return max([p['id'] for p in self.playlists.values()], default=0)
        if sql.startswith('SELECT id FROM'):
            p = self.playlists.get(st['bind']); return None if p is None else p['id']
        pid = int(sql.rsplit('_', 1)[1])
        return next(len(p['songs']) for p in self.playlists.values() if p['id'] == pid)
    def step(self, e):
        st = self.stmts[e.arg(0)]
        if st['done'] or self.row(st) is None: return 101
        st['done'] = True; return 100
    def column_int(self, e): return self.row(self.stmts[e.arg(0)])


def setup(files=None):
    e = Emu(); w = World(e, files or build_card())
    for lo, hi in [(0x4c1220, 0x4c12e8), (0x43a100, 0x43a2b4), (0x439480, 0x439554), (0x43a2c0, 0x43a370),
                   (0x437ec0, 0x437f94), (0x41bb60, 0x41bf00)]:
        e.allow(lo, hi)
    return e, w


def scan(e, w):
    # lg_music_update_init (0x4c1358) clears the exit flag (initially 1) before starting the worker.
    w.events.clear(); e.w32(0x761bd0 + 0x14, 0); e.w32(EXIT_FLAG, 0)
    e.call(0x4c1220)
    assert w.events[0] == 'scan' and w.events[-1] == ('done', 1), w.events


def songs(w, name): return [s[0] for s in w.playlists['data\\playlist\\' + name + '.m3u']['songs']]
def registry(w):
    b = w.data.get('/data/cassette-playlists.cfg')
    if b is None: return None
    assert b[:5] == b'H2PL\x01'; n = b[5]; out = []; i = 6
    for _ in range(n): l = b[i]; out.append(b[i + 1:i + 1 + 2 * l].decode('utf-16le')); i += 1 + 2 * l
    return out


# 1. First scan; the user's own "Favourites" playlist already exists (ids 2 and 5 after deletions).
e, w = setup()
w.playlists['data\\playlist\\Favourites.m3u'] = {'id': 2, 'name': 'Favourites.m3u', 'songs': [('user', 'user', 0)]}
w.playlists['data\\playlist\\Gym.m3u'] = {'id': 5, 'name': 'Gym.m3u', 'songs': []}
scan(e, w)
assert songs(w, 'Road Trip') == [SONGS[0], SONGS[1], SONGS[2], SONGS[3], SONGS[4], SONGS[0]], songs(w, 'Road Trip')
assert [s[2] for s in w.playlists['data\\playlist\\Road Trip.m3u']['songs']] == list(range(6))
assert [s[1] for s in w.playlists['data\\playlist\\Road Trip.m3u']['songs']][2] == 'Café.flac'
assert songs(w, 'Album') == [SONGS[1], SONGS[2], SONGS[0]]
assert songs(w, 'Win') == [SONGS[0], SONGS[3]]
assert w.playlists['data\\playlist\\Favourites.m3u']['songs'] == [('user', 'user', 0)]
ids = sorted(p['id'] for p in w.playlists.values()); assert ids == [2, 5, 6, 7, 8], ids
assert w.playlists['data\\playlist\\Album.m3u']['name'] == 'Album.m3u'
assert sorted(registry(w)) == ['Album', 'Road Trip', 'Win'], registry(w)
assert not any('Old' in k or '._' in k for k in w.playlists)
print('PASS import: UTF-8/BOM+CRLF, Latin-1, UTF-16LE; relative, ../, card-absolute, drive-letter, /mnt/sd_0, TF1: entries;')
print('     comments, URLs, blanks and missing files skipped; hidden folders and ._ files ignored; user playlist kept')
print('PASS ids: new playlists get MAX(id)+1 (6,7,8) instead of the stock COUNT+1 that would reuse id 3/5')

# 2. Re-scan after editing one file and deleting another: imported lists mirror the card.
w.files['a:\\Playlists\\Road Trip.m3u8'] = utf8('../Music/Artist/02 Song.flac')
del w.files['a:\\Lists\\Win.m3u']
w.order.clear(); scan(e, w)
assert songs(w, 'Road Trip') == [SONGS[1]] and 'data\\playlist\\Win.m3u' not in w.playlists
assert ('delete', 'data\\playlist\\Win.m3u') in w.order
assert w.order.index(('delete', 'data\\playlist\\Road Trip.m3u')) < w.order.index(('create', 'data\\playlist\\Road Trip.m3u'))
assert w.playlists['data\\playlist\\Favourites.m3u']['songs'] == [('user', 'user', 0)]
assert sorted(registry(w)) == ['Album', 'Road Trip']
ids = [p['id'] for p in w.playlists.values()]; assert len(ids) == len(set(ids)), ids
print('PASS rescan: edited playlist replaced, deleted file removes its playlist, user playlist untouched, ids unique')

# 3. Card missing: nothing removed, registry kept.
before = {k: list(v['songs']) for k, v in w.playlists.items()}
w.card = False; w.order.clear(); scan(e, w)
assert {k: v['songs'] for k, v in w.playlists.items()} == before and not w.order
assert sorted(registry(w)) == ['Album', 'Road Trip']
w.card = True
print('PASS no card: imported playlists and registry preserved')

# 4. Failed scan: import skipped entirely.
w.scan_result = 1; w.order.clear(); n = w.dirs_listed; scan(e, w)
assert w.dirs_listed == n and not w.order; w.scan_result = 0
print('PASS failed scan: no playlist work and done flag still raised')

# 5. Cancelled during the walk: no stale removal.
del w.files['a:\\Music\\Album.m3u']
w.exit_after = 1; w.order.clear(); scan(e, w)
assert 'data\\playlist\\Album.m3u' in w.playlists and ('delete', 'data\\playlist\\Album.m3u') not in w.order
assert 'Album' in registry(w)
w.exit_after = None; scan(e, w)
assert 'data\\playlist\\Album.m3u' not in w.playlists and registry(w) == ['Road Trip']
print('PASS cancel: interrupted walk removes nothing; next complete scan removes the stale import')

# 6. Corrupt registry is ignored safely.
w.data['/data/cassette-playlists.cfg'] = b'H2PL\x01\x05\x40'
scan(e, w)
assert 'data\\playlist\\Road Trip.m3u' not in w.playlists or songs(w, 'Road Trip') == [SONGS[1]]
print('PASS corrupt registry: no crash, no foreign playlist removed')

# 7. R13.1: playlists written by Antra. Entries are relative to the folder ABOVE the
#    playlist, but the .m3u sits inside the album folder next to its songs (real files from the
#    user's library: "Playlists/Now come step into the dream/Now come step into the dream.m3u").
DREAM = 'a:\\Playlists\\Now come step into the dream\\'
IKK = 'a:\\Artists\\Ikkimel bangers\\'
JOE = 'a:\\Artists\\jöämen\\'
card = {DREAM + '01 - little bugs.flac': b'a', DREAM + "10 - Isn't It A Pity.flac": b'a',
        IKK + '01 - Kein Kokain.flac': b'a', IKK + '23 - Ikkimel die Geile.flac': b'a',
        JOE + '01 - Wendy.flac': b'a', JOE + '05 - Loud.flac': b'a',
        'a:\\Loose\\Track.flac': b'a', 'a:\\Loose\\Sub\\Track.flac': b'a', 'a:\\Loose\\Sub\\Only Here.flac': b'a'}
card[DREAM + 'Now come step into the dream.m3u'] = utf8(
    '#EXTM3U', 'Now come step into the dream/01 - little bugs.flac',
    "Now come step into the dream/10 - Isn't It A Pity.flac", 'Now come step into the dream/99 - gone.flac',
    bom=False, eol='\n')
card[IKK + 'Ikkimel bangers.m3u'] = utf8(
    '#EXTM3U', 'Ikkimel bangers/01 - Kein Kokain.flac', 'Ikkimel bangers/23 - Ikkimel die Geile.flac', bom=False, eol='\n')
# Standard layout (playlist one level up), non-ASCII folder name: already worked in R13.
card['a:\\Artists\\jöämen.m3u'] = utf8('#EXTM3U', 'jöämen/01 - Wendy.flac', 'jöämen/05 - Loud.flac', bom=False, eol='\n')
# Precedence: the standard location wins when both exist; bare-file-name last resort.
card['a:\\Loose\\Sub\\Mixed.m3u'] = utf8('Track.flac', 'Elsewhere/Deep/Only Here.flac', 'Sub/Track.flac', bom=False, eol='\n')
e, w = setup(card)
scan(e, w)
assert songs(w, 'Now come step into the dream') == [DREAM + '01 - little bugs.flac', DREAM + "10 - Isn't It A Pity.flac"], \
    songs(w, 'Now come step into the dream')
assert songs(w, 'Ikkimel bangers') == [IKK + '01 - Kein Kokain.flac', IKK + '23 - Ikkimel die Geile.flac']
assert songs(w, 'jöämen') == [JOE + '01 - Wendy.flac', JOE + '05 - Loud.flac']
assert [s[2] for s in w.playlists['data\\playlist\\Now come step into the dream.m3u']['songs']] == [0, 1]
assert songs(w, 'Mixed') == ['a:\\Loose\\Sub\\Track.flac', 'a:\\Loose\\Sub\\Only Here.flac', 'a:\\Loose\\Sub\\Track.flac'], songs(w, 'Mixed')
print('PASS antra layout: entries relative to the parent folder are found (Now come step into the dream, Ikkimel bangers);')
print('     standard layout (jöämen) unchanged; standard location wins over parent; bare file name as last resort; missing still skipped')


# 8. R13.2: opt-in diagnostics report. Model a small database for the read-only queries.
class FakeDB:
    """Statements by SQL prefix -> (columns, rows)."""
    def __init__(self, e, w):
        self.e = e; self.st = {}; self.next = 0x6000; self.sql = []
        self.tables = [('sqlite_sequence',), ('MEDIA_TABLE',), ('PLAYLIST_TABLE',), ('COLLECT_TABLE',), ('m3u_list7',)]
        s = e.stub
        s('sqlite3_prepare_v2', self.prepare); s('sqlite3_step', self.step); s('sqlite3_finalize', self.finalize)
        s('sqlite3_column_count', lambda e: len(self.st[e.arg(0)][0]))
        s('sqlite3_column_name', lambda e: self.text(self.st[e.arg(0)][0][e.arg(1)]))
        s('sqlite3_column_text', lambda e: self.text(self.st[e.arg(0)][1][self.st[e.arg(0)][2] - 1][e.arg(1)]))
        s('sqlite3_column_int', lambda e: int(self.st[e.arg(0)][1][self.st[e.arg(0)][2] - 1][e.arg(1)]))
        s('sqlite3_errmsg', lambda e: self.text('no such table'))
    def text(self, v):
        if v is None: return 0
        b = str(v).encode() + b'\0'; a = self.e.alloc(len(b)); self.e.u.mem_write(a, b); return a
    def prepare(self, e):
        sql = e.cstr(e.arg(1)); self.sql.append(sql)
        if 'MANAGER_TABLE' in sql: return 1                          # prepare error path
        if sql.startswith('SELECT MAX(id)'): res = (['m'], [(max([p['id'] for p in w.playlists.values()], default=0),)])
        elif sql.startswith('SELECT name FROM sqlite_master'): res = (['name'], self.tables)
        elif 'GROUP BY path HAVING' in sql and sql.startswith('SELECT path'): res = (['path', 'n'], [('a:\\X\\Alison.flac', 4)])
        elif 'Souvlaki' in sql: res = (['rowid', 'id', 'path'], [(1, 10, 'a:\\X\\Alison.flac'), (9, 31, 'a:\\X\\Alison.flac')])
        else: res = (['c'], [])
        h = self.next; self.next += 16; self.st[h] = [res[0], res[1], 0]; e.w32(e.arg(3), h); return 0
    def step(self, e):
        st = self.st[e.arg(0)]; st[2] += 1; return 100 if st[2] <= len(st[1]) else 101
    def finalize(self, e): self.st.pop(e.arg(0)); return 0

card2 = dict(card); card2[DEBUG] = b''
card2[DREAM + 'Now come step into the dream.m3u'] = utf8('Now come step into the dream/01 - little bugs.flac', 'nope/gone.flac', bom=False, eol='\n')
e, w = setup(card2); db = FakeDB(e, w)
scan(e, w)
rep = w.files[DEBUG].decode('utf-8')
assert rep.startswith('H2 Cassette R19.1 diagnostics\nscan result: 0\n'), rep[:80]
assert 'PLAYLIST a:\\Playlists\\Now come step into the dream\\Now come step into the dream.m3u' in rep
assert 'found: a:\\Playlists\\Now come step into the dream\\01 - little bugs.flac\n    add result: 0' in rep
assert 'line: nope/gone.flac\n    NOT FOUND. standard path: a:\\Playlists\\Now come step into the dream\\nope\\gone.flac\n    open() finds it: no' in rep
assert 'name: jöämen' in rep                                          # UTF-16 -> UTF-8
assert 'a:\\X\\Alison.flac\t4' in rep and '9\t31\ta:\\X\\Alison.flac' in rep
assert 'prepare failed 1: no such table' in rep
assert '## SELECT rowid,id,path,name,cue_id FROM "m3u_list7" LIMIT 40' in rep
assert not any('PLAYLIST_TABLE\" LIMIT' in q or 'MEDIA_TABLE\" LIMIT' in q or 'sqlite_sequence\"' in q for q in db.sql)
report_sql = [q for q in db.sql if q not in STATS_SCAN_SQL]   # R15's scan step is not part of the report
assert all(q.lstrip().upper().startswith('SELECT') for q in report_sql), [q for q in report_sql if not q.upper().startswith('SELECT')]
assert songs(w, 'Now come step into the dream') == [DREAM + '01 - little bugs.flac']
# Without the trigger file nothing is written and no diagnostic queries run.
e, w = setup(dict(card)); db = FakeDB(e, w); scan(e, w)
assert DEBUG not in w.files and all(q.startswith('SELECT MAX(id)') or q in STATS_SCAN_SQL for q in db.sql), db.sql
print('PASS diagnostics: with a:\\cassette-debug.txt the scan writes an import trace and read-only DB report')
print('     (found / not found + open() cross-check, add results, duplicates, favorites, playlist tables, SQL errors);')
print('     without the file nothing is written and only the normal queries run')


# 9. R13.3: the state found on the device (2026-12-14 report). R13 created the Antra playlists
#    EMPTY (path bug) and never saved its registry (lfwrite returns bytes), so later scans saw
#    "create result 2" and skipped them forever. Empty same-name playlists are now taken over;
#    a non-empty one (made by R13 or by the user) is still left alone.
e, w = setup(dict(card))
w.playlists['data\\playlist\\Theme.m3u'] = {'id': 1, 'name': 'Theme.m3u', 'songs': [('a:\\x.flac', 'x', 0)]}
w.playlists['data\\playlist\\Now come step into the dream.m3u'] = {'id': 2, 'name': 'Now come step into the dream.m3u', 'songs': []}
w.playlists['data\\playlist\\Ikkimel bangers.m3u'] = {'id': 4, 'name': 'Ikkimel bangers.m3u', 'songs': []}
w.playlists['data\\playlist\\jöämen.m3u'] = {'id': 3, 'name': 'jöämen.m3u', 'songs': [('a:\\keep.flac', 'keep', 0)]}
assert '/data/cassette-playlists.cfg' not in w.data
scan(e, w)
assert songs(w, 'Now come step into the dream') == [DREAM + '01 - little bugs.flac', DREAM + "10 - Isn't It A Pity.flac"]
assert songs(w, 'Ikkimel bangers') == [IKK + '01 - Kein Kokain.flac', IKK + '23 - Ikkimel die Geile.flac']
assert songs(w, 'jöämen') == ['a:\\keep.flac'] and songs(w, 'Theme') == ['a:\\x.flac']
reg = registry(w); assert reg is not None and 'Now come step into the dream' in reg and 'Ikkimel bangers' in reg and 'jöämen' not in reg, reg
ids = [p['id'] for p in w.playlists.values()]; assert len(ids) == len(set(ids)), ids
# Next scan: they are now known imports and are refreshed normally (deleted + re-created).
w.order.clear(); scan(e, w)
assert ('delete', 'data\\playlist\\Ikkimel bangers.m3u') in w.order and len(songs(w, 'Ikkimel bangers')) == 2
print('PASS device state: empty playlists left by R13 are taken over and filled; non-empty same-name and own playlists kept;')
print('     the registry is now actually saved (lfwrite returns bytes), so the next scan refreshes them normally')


# 10. R14: after the import, the library tidy-up runs once, in its own transaction, with exactly
#     the SQL verified by test_library.py (SQLite 3.12.2). A failing script is rolled back and reported.
import sys as _sys; _sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from gen_library_sql import expand
e, w = setup(dict(card)); scan(e, w)
assert w.exec_log[:3] == ['begin transaction', expand(), 'commit'], [x[:40] for x in w.exec_log]
# R18: then the "Album years" setting is applied (off in this model: the names from the tags are kept)
YEARS = ['CREATE TABLE IF NOT EXISTS main.CASSETTE_STATE(k TEXT PRIMARY KEY, v INT)', 'begin transaction', expand(name='years_off'), 'commit']
assert w.exec_log[3:7] == YEARS, [x[:40] for x in w.exec_log[3:7]]
assert all('CASSETTE_ADDED' in x or 'c_newf' in x or x in ('begin transaction', 'commit') for x in w.exec_log[7:]), w.exec_log[7:]
w.scan_result = 1; w.exec_log.clear(); scan(e, w); assert w.exec_log == []; w.scan_result = 0
card3 = dict(card); card3[DEBUG] = b''
e, w = setup(card3); FakeDB(e, w); w.exec_fail = True; scan(e, w)
assert w.exec_log[:3] == ['begin transaction', expand(), 'rollback'], [x[:40] for x in w.exec_log]
rep = w.files[DEBUG].decode()
assert '==== library tidy-up (R14) ====\nresult: 1  no such table: X' in rep, rep[rep.find('library'):][:120]
print('PASS library tidy-up: runs after each successful scan in one transaction with the verified SQL, then album years;')
print('     skipped after a failed scan; errors roll back and appear in the diagnostics report')
