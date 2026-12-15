"""R19: main menu names, Music Library -> "Automatic Playlists", Playlist screen modes.

Runs the real native list loader of the Playlist screen (0x43d0a0) and the real lists with the addon's
row query on a real SQLite database (player schema, text with the player's hidden trailing NUL), the real
Back handler of lg_activity_category for Recently Played, and the Music Library's real row-count
switch. Screens, context and the activity manager are modeled at their API boundary.

Checks:
 - Playlist (mode 0) shows only the user's playlists; Automatic Playlists shows Recently Played,
   Recently Added, Never Played, Top Songs; Top Songs shows All time, then each year followed by its
   months, newest first. The stored names stay (the song list finds a playlist by name); only the
   text shown changes. Add mode always shows the user's playlists. Without R15's table: stock rows.
 - navigation: Music Library row 3 -> Automatic Playlists -> Top Songs -> Back -> Back -> Music
   Library (focus on row 3); Recently Played and Back from it; real playlists open as before (stock);
   an empty Top Songs shows the stock "nothing found" message.
 - Music Library: row 3 label "Automatic Playlists" with its row count and "Item(s)", the Playlist row
   counts only the user's playlists, title "Music Library" (English only).
"""
import sqlite3, tempfile
from pathlib import Path
from emu import Emu
from test_r18 import Db
from player_db import SCHEMA

Z = '\0'
USER = ['Road trip', 'Chill']
AUTO = ['Most played', 'Top songs - November 2026', 'Top songs - December 2026', 'Top songs - 2026',
        'Top songs - January 2027', 'Top songs - March 2027', 'Top songs - 2027', 'Never played', 'Recently added']
TOP_SHOWN = ['All time', '2027', 'March 2027', 'January 2027', '2026', 'December 2026', 'November 2026']
MC_INI = {'title': 'Music Classification', 'all': 'All Songs', 'favorite': 'Favorite Collection', 'm3ulist': 'Playlist',
          'recent': 'Recently Played', 'artist': 'Artist', 'album': 'Album', 'genre': 'Genre', 'clear_song_lib': 'Clear History'}


class Db16(Db):
    """test_r18.Db plus sqlite3_column_text16, and prepare failing like SQLite on a missing table."""
    def __init__(self, e, path):
        super().__init__(e, path)
        e.stub(0x545360, self.col_text16)
    def prepare(self, e):
        sql = e.cstr(e.arg(1))
        try: self.c.execute('EXPLAIN ' + sql)
        except sqlite3.Error: e.w32(e.arg(3), 0); return 1
        return super().prepare(e)
    def col_text16(self, e):
        s = self.st[e.arg(0)]; v = s['rows'][s['i']][e.arg(1)]
        if v is None: return 0
        p = e.alloc(2 * len(v) + 4); e.u.mem_write(p, str(v).encode('utf-16le') + b'\0\0'); return p


def database(path, auto=True, tops=True):
    c = sqlite3.connect(path)
    for s in SCHEMA: c.execute(s)
    names = USER[:1] + [a for a in AUTO if tops or not (a == 'Most played' or a.startswith('Top songs'))] + USER[1:]
    for i, n in enumerate(names):                         # creation order: user, R15's lists, user again
        c.execute('INSERT INTO PLAYLIST_TABLE VALUES (?,?,?,?,0)', (i + 1, f'data\\playlist\\{n}.m3u' + Z, f'{n}.m3u' + Z, n[0] + Z))
    if auto:
        c.execute('CREATE TABLE IF NOT EXISTS CASSETTE_AUTO(name TEXT COLLATE NOCASE PRIMARY KEY)')
        for n in names:
            if n not in USER: c.execute('INSERT INTO CASSETTE_AUTO VALUES (?)', (n,))
    c.commit(); c.close()
    return {n: i + 1 for i, n in enumerate(names)}


class Player:
    def __init__(self, db_path):
        self.e = e = Emu()
        for lo, hi in [(0x474000, 0x476000),           # lg_list_* (the real lists)
                       (0x43d0a0, 0x43d240),           # Playlist screen list loader
                       (0x43e080, 0x43e0f0),           # Playlist screen title
                       (0x456360, 0x456540),           # lg_activity_category Back handler
                       (0x459220, 0x4592c0),           # Music Library row count switch
                       (0x421d80, 0x421e80)]:          # lg_get_text_to_list
            e.allow(lo, hi)
        s = e.stub
        s('lg_malloc', lambda e: e.alloc(e.arg(0))); s('lg_free', lambda e: 0)
        s('memcpy', lambda e: (e.u.mem_write(e.arg(0), bytes(e.u.mem_read(e.arg(1), e.arg(2)))), e.arg(0))[1])
        s('memmove', lambda e: (e.u.mem_write(e.arg(0), bytes(e.u.mem_read(e.arg(1), e.arg(2)))), e.arg(0))[1])
        s(0x746590, lambda e: (e.u.mem_write(e.arg(0), bytes([e.arg(1) & 0xff]) * e.arg(2)), e.arg(0))[1])   # memset
        s('lg_lock_mutex', lambda e: 0); s('lg_unlock_mutex', lambda e: 0)
        def wcscpy(e):
            d, src, i = e.arg(0), e.arg(1), 0
            while True:
                u = bytes(e.u.mem_read(src + 2 * i, 2)); e.u.mem_write(d + 2 * i, u); i += 1
                if u == b'\0\0': return d
        s(0x41bb60, wcscpy)
        def wcsrchr(e):
            p, ch, last, i = e.arg(0), e.arg(1) & 0xffff, 0, 0
            while True:
                u = int.from_bytes(e.u.mem_read(p + 2 * i, 2), 'little')
                if u == ch: last = p + 2 * i
                if u == 0: return last
                i += 1
        s(0x41bec0, wcsrchr)
        self.empty = e.alloc(4)
        self.ctx = {}; self.log = []; self.titles = []; self.dialogs = []
        def ctx_update(e):
            k, v = e.arg(0), e.arg(1)
            self.ctx[k] = e.wstr(v) if k in (1, 2, 3, 0x15) and v else v
            return 0
        s('lg_context_update', ctx_update)
        s('lg_context_get', lambda e: self.empty)        # field 0x15 (a name to focus): empty
        s('lg_start_activity2', lambda e: self.log.append(('start', e.cstr(e.arg(0)), e.cstr(e.arg(1)), dict(self.ctx))) or 0)
        s('lg_topbar_set_attribute', lambda e: self.titles.append(e.wstr(e.arg(1))) or 0)
        self.ini_lang = dict(MC_INI)
        def ini(e):
            f, k = e.cstr(e.arg(0)), e.cstr(e.arg(1))
            text = {'music_category.ini': self.ini_lang, 'playlist.ini': {'playlist': 'File List'}}[f][k]
            e.put_wstr(e.arg(2), text); return 0
        s('lg_get_text_from_ini', ini)
        s(0x442460, lambda e: self.dialogs.append(e.arg(1)) or 0)                 # lg_m3ulist_dialog_create
        s(0x43e760, lambda e: self.log.append(('stock playlist key', e.r32(e.arg(1) + 8))) or 1)
        s(0x459e20, lambda e: self.log.append(('stock library key', e.r32(e.arg(1) + 8))) or 1)
        s(0x438680, lambda e: self.log.append(('stock search', e.wstr(e.arg(0)))) or 0)
        s(0x422340, lambda e: 0)                                                  # out_extern_protocol
        s(0x50b500, lambda e: 100 + e.arg(0))                                      # lg_get_record_count_in_table
        s(0x4385e0, lambda e: 50)                                                  # lg_get_m3ufile_count (all)
        self.views = {}
        s(0x47d100, lambda e: self.views.get(e.arg(0), 0))                         # lg_view_get_data
        self.db = Db16(e, db_path)
        self.focus = 0

    def nav(self, v=None):
        a = self.e.addon['ap_nav']
        if v is not None: self.e.w32(a, v)
        return self.e.r32(a)

    def playlist_screen(self, add_mode=0):
        """A Playlist screen activity after on_create's list load (ap_load) and title (ap_screen_title)."""
        e = self.e
        act = e.alloc(0x200); e.w32(act + 0x134, add_mode)
        lv = e.alloc(0x200); e.w32(lv + 0x9c, e.fake(lambda e: self.focus)); e.w32(act + 0x108, lv)
        root = e.alloc(0x40); self.views[root] = act
        n = e.call('ap_load', act)
        e.call('ap_screen_title', act)
        items = [e.call(0x474580, e.r32(act + 0x10c), i) for i in range(e.r32(e.r32(act + 0x10c) + 0xc))]
        shown = [e.wstr(e.call(0x474580, e.r32(act + 0x110), i) + 8) for i in range(e.r32(e.r32(act + 0x110) + 0xc))]
        rows = [(e.r32(it) - (1 << 32) if e.r32(it) >= 1 << 31 else e.r32(it), e.wstr(it + 4), e.wstr(it + 0x20c)) for it in items]
        assert n == len(rows) == len(shown), (n, rows, shown)
        return root, rows, shown

    def key(self, root, row, code=0x10, typ=2, fn='ap_key'):
        self.focus = row
        ev = self.e.alloc(16); self.e.w32(ev + 4, typ); self.e.w32(ev + 8, code)
        before = len(self.log)
        rc = self.e.call(fn, root, ev)
        return rc, self.log[before:]


def main():
    tmp = Path(tempfile.mkdtemp())
    ids = database(tmp / 'a.db')
    p = Player(tmp / 'a.db'); e = p.e

    # --- rows of the three modes ---
    root, rows, shown = p.playlist_screen()
    assert shown == USER and [r[0] for r in rows] == [ids[n] for n in USER], (rows, shown)
    assert p.titles[-1] == 'File List'
    print('PASS Playlist: only the user\'s playlists', shown, '(R15\'s 9 lists hidden), title unchanged')
    p.nav(1); root, rows, shown = p.playlist_screen()
    assert shown == ['Recently Played', 'Recently Added', 'Never Played', 'Top Songs'], shown
    assert rows[1] == (ids['Recently added'], 'data\\playlist\\Recently added.m3u', 'Recently added.m3u'), rows[1]
    assert rows[2] == (ids['Never played'], 'data\\playlist\\Never played.m3u', 'Never played.m3u'), rows[2]
    assert rows[0][0] == -2 and rows[3][0] == -3 and e.r32(e.addon['ap_top_row']) == 3
    assert p.titles[-1] == 'Automatic Playlists'
    print('PASS Automatic Playlists:', shown, '- stored names kept for the song list:', [r[2] for r in rows[1:3]])
    p.nav(2); root, rows, shown = p.playlist_screen()
    assert shown == TOP_SHOWN, shown
    want = ['Most played', 'Top songs - 2027', 'Top songs - March 2027', 'Top songs - January 2027', 'Top songs - 2026',
            'Top songs - December 2026', 'Top songs - November 2026']
    assert [r[2] for r in rows] == [w + '.m3u' for w in want] and [r[0] for r in rows] == [ids[w] for w in want], rows
    assert p.titles[-1] == 'Top Songs'
    print('PASS Top Songs:', ' - '.join(shown))
    p.nav(1); root, rows, shown = p.playlist_screen(add_mode=1)
    assert shown == USER and p.titles[-1] == 'File List'
    print('PASS add mode ("Add to playlist") shows only the user\'s playlists, whatever screen was open before')
    rows_seen = [e.r32(e.addon['ap_rows'] + 4 * i) for i in range(3)]
    assert rows_seen == [2, 4, 7], rows_seen

    # --- navigation ---
    p.nav(0); p.log.clear()
    ml = e.alloc(0x200); lv = e.alloc(0x200); e.w32(lv + 0x9c, e.fake(lambda e: p.focus)); e.w32(ml + 0xfc, lv)
    e.w32(ml + 0x100, e.alloc(16)); mlroot = e.alloc(0x40); p.views[mlroot] = ml
    rc, log = p.key(mlroot, 3, fn='ml_key')
    assert rc == 1 and p.nav() == 1 and len(log) == 1 and log[0][1:3] == ('lg_activity_category', 'lg_activity_m3ufile'), log
    c = log[0][3]
    assert c[1] == c[3] == 'category::m3ufile' and c[2] == 'playlist' and c[5] == 0 and c[6] == 0 and c[0x15] == '', c
    rc, log = p.key(mlroot, 2, fn='ml_key')
    assert p.nav() == 0 and log == [('stock library key', 0x10)]
    p.nav(1); rc, log = p.key(mlroot, 0, fn='ml_key'); assert log == [('stock library key', 0x10)] and p.nav() == 1
    print('PASS Music Library: row 3 opens Automatic Playlists like the Playlist row opens Playlist; rows 0 and 2 stock (row 2 resets the mode)')
    p.nav(1); root, rows, shown = p.playlist_screen()
    rc, log = p.key(root, 0)
    assert rc == 1 and log[0][1:3] == ('lg_activity_music_category', 'lg_activity_category') and log[0][3][2] == log[0][3][1] == 'recent'
    assert p.titles[-1] == 'Recently Played'
    print('PASS Recently Played opens the stock history list, as the Music Library row did')
    rc, log = p.key(root, 2)
    assert log == [('stock playlist key', 0x10)] and p.nav() == 1
    rc, log = p.key(root, 2, code=0x800); assert log == [('stock playlist key', 0x800)]
    rc, log = p.key(root, 0, code=0x800); assert rc == 1 and log == []
    print('PASS Never Played (a real playlist): OK and menu are stock; no menu on Recently Played')
    rc, log = p.key(root, 3)
    assert rc == 1 and p.nav() == 2 and log[0][1:3] == ('lg_activity_m3ufile', 'lg_activity_m3ufile') and log[0][3][5] == 0
    root, rows, shown = p.playlist_screen(); assert shown == TOP_SHOWN
    rc, log = p.key(root, 1); assert log == [('stock playlist key', 0x10)]
    rc, log = p.key(root, 4, code=0x20)
    assert rc == 1 and p.nav() == 1 and log[0][1:3] == ('lg_activity_m3ufile', 'lg_activity_m3ufile') and log[0][3][5] == 3
    root, rows, shown = p.playlist_screen()
    rc, log = p.key(root, 3, code=0x20)
    assert rc == 1 and p.nav() == 0 and log[0][1:3] == ('lg_activity_m3ufile', 'lg_activity_music_category') and log[0][3][1] == 'recent'
    print('PASS Top Songs -> 2027 stock; Back -> Automatic Playlists (focus Top Songs) -> Back -> Music Library (focus on its row 3)')
    rc, log = p.key(root, 0, code=0x20); assert log == [('stock playlist key', 0x20)]
    p.nav(1); act = p.views[root]; e.w32(act + 0x134, 1)
    rc, log = p.key(root, 0); assert log == [('stock playlist key', 0x10)]
    print('PASS Playlist (mode 0) and add mode: keys stock')
    # Back from Recently Played: the real lg_activity_category Back handler, type 2
    cat = e.alloc(0x200); e.w32(cat + 0x18c, 1); p.nav(0); p.log.clear()
    assert e.call(0x456360, cat) == 1
    assert p.nav() == 1 and p.log[-1][1:3] == ('lg_activity_category', 'lg_activity_m3ufile') and p.log[-1][3][5] == 0
    for typ, want in [(0, 'menu_collect'), (2, 'menu_all')]:
        e.w32(cat + 0x18c, typ); p.nav(0); p.log.clear(); assert e.call(0x456360, cat) == 1
        assert p.log[-1][1:3] == ('lg_activity_category', 'lg_activity_music_category') and p.log[-1][3][1] == want, p.log
        assert p.nav() == 0
    print('PASS Back from Recently Played (list type 1) -> Automatic Playlists (focus row 0); Favorites and All Songs -> Music Library as before')

    # --- Music Library rows ---
    keys = [e.alloc(16) for _ in range(8)]
    for k, name in zip(keys, ['all', 'favorite', 'm3ulist', 'recent', 'artist', 'album', 'genre', 'clear_song_lib']):
        e.u.mem_write(k, name.encode() + b'\0')
    karr = e.alloc(32)
    for i, k in enumerate(keys): e.w32(karr + 4 * i, k)
    e.stub('lg_ini_file_open', lambda e: 0x7000)
    e.stub('lg_ini_file_close', lambda e: 0)
    e.stub('lg_get_text_from_data_file', lambda e: (e.put_wstr(e.arg(2), MC_INI[e.cstr(e.arg(1))]), 0)[1])
    lst = e.call(0x475d40, 8, 0x224)
    ini = e.alloc(32); e.u.mem_write(ini, b'music_category.ini\0')
    e.call('ml_texts', ini, karr, 8, lst)
    labels = [e.wstr(e.call(0x474580, lst, i)) for i in range(8)]
    assert labels == ['All Songs', 'Favorite Collection', 'Playlist', 'Automatic Playlists', 'Artist', 'Album', 'Genre', 'Clear History'], labels
    counts = [e.call('ml_count', i) for i in range(8)]
    assert counts == [100, 104, 2, 4, 102, 101, 103, 1], counts
    assert e.r32(0x4595c8) == 0x24421d4c                   # unit of row 3: unit_m3u_list ("Item(s)")
    e.call('ml_title'); assert p.titles[-1] == 'Music Library'
    p.ini_lang['title'] = 'Musikbibliothek'; e.call('ml_title'); assert p.titles[-1] == 'Musikbibliothek'
    print('PASS Music Library rows:', labels, 'counts', counts, '; title "Music Library" (other languages kept)')

    # --- edge cases ---
    ids2 = database(tmp / 'b.db', tops=False)
    q = Player(tmp / 'b.db'); q.nav(1); root, rows, shown = q.playlist_screen()
    assert shown == ['Recently Played', 'Recently Added', 'Never Played', 'Top Songs']
    rc, log = q.key(root, 3); assert rc == 1 and q.dialogs == [1] and q.nav() == 1 and log == []
    print('PASS Top Songs before any listening: the stock "nothing found" message, stays on Automatic Playlists')
    database(tmp / 'c.db', auto=False)
    r = Player(tmp / 'c.db'); root, rows, shown = r.playlist_screen()
    assert r.log == [('stock search', 'data\\playlist\\')]
    r.nav(1); root, rows, shown = r.playlist_screen()
    assert shown == ['Recently Played', 'Top Songs'], shown
    assert [r.e.call('ml_count', i) for i in (2, 3)] == [50, 2]
    print('PASS before R15\'s first run (no CASSETTE_AUTO): Playlist rows and count are stock; Automatic Playlists has its 2 fixed rows')

    # --- patch sites ---
    j = lambda name: 0x0c000000 | ((e.addon[name] >> 2) & 0x3ffffff)
    for a, name in [(0x459a90, 'ml_texts'), (0x459c28, 'ml_title'), (0x4597ec, 'ml_count'), (0x459ee0, 'ml_count'),
                    (0x43e22c, 'ap_load'), (0x43e54c, 'ap_screen_title'), (0x43d134, 'ap_search'), (0x43eda8, 'ap_search'),
                    (0x46e33c, 'ap_search'), (0x456478, 'ap_recent_back')]:
        assert e.r32(a) == j(name), (hex(a), name)
    for a, w in [(0x439dec, 0x0411fa24), (0x43a05c, 0x0411f988), (0x43ff7c, 0x0411e1c0)]:
        assert e.r32(a) >> 16 == 0x0411, hex(a)            # creating playlists still lists all of them (stock bal)
    print('PASS patch sites: 13 calls replaced; the three playlist-creation searches are stock')


if __name__ == '__main__':
    main()
