"""R16 in the emulator: Artist -> "All tracks" + the artist's albums.

The player's own list code runs for real (the patched tap handler 0x4570a0 and Back handler 0x456360
of lg_activity_category), together with the addon (artist.h). Modelled: the navigation context
(lg_context_update/get), the row index stack, opening a screen (lg_start_activity2), the protocol
breadcrumbs, and the database calls that fill the list table (PREP_TABLE or PLAY_TABLE: the player
alternates between them) and count its rows.

R16.1 cases from the player: "All tracks" missing when the list was built in PLAY_TABLE; the last
album missing because the row count was taken before "All tracks" was added; after playing a song
from an album, Back went to the Album list."""
import struct
from player_model import *

CAT = 'lg_activity_category'
ARTIST, ALBUMS, SONGS_ARTIST, SONGS_ALBUM, ALBUM = 7, 9, 8, 4, 3
TYPE = {'artist': 7, 'all_album_in_an_artist': 9, 'an_artist': 8, 'an_album': 4, 'album': 3}
FLAG = {'PREP_TABLE': 0xaa, 'PLAY_TABLE': 0xab}


class Nav:
    """The parts of the player that the list screens use to move between lists."""
    def __init__(self, q):
        self.q = q; e = self.e = q.e
        self.ctx = {1: 'artist', 3: '', 4: '', 5: 0, 6: 0}
        self.stack = []; self.opened = []; self.proto = []
        e.stub(0x421120, self.update); e.stub(0x4215a0, self.get)
        e.stub(0x421b20, self.push); e.stub(0x421b80, self.pop)
        e.stub(0x45e0e0, lambda e: self.opened.append((e.cstr(e.arg(0)), e.cstr(e.arg(1)), self.ctx[1])) or 0)
        e.stub(0x422260, lambda e: self.proto.append(('in', e.wstr(e.arg(0)))) or 0)
        e.stub(0x422340, lambda e: self.proto.append(('out',)) or 0)
        obj = e.alloc(0x40); fn = e.alloc(8)          # the index stack object (*0x781488), +0x30: depth
        e.w32(obj + 0x30, fn); e.w32(0x781488, obj); e.stub(fn, lambda e: len(self.stack))
        self.act = e.alloc(0x400); self.item = e.alloc(0x800)

    def update(self, e):
        k, v = e.arg(0), e.arg(1)
        if k in (1, 2, 3, 4):
            if v: self.ctx[k] = e.wstr(v)           # copied (wcsncat); a NULL pointer changes nothing
        else: self.ctx[k] = struct.unpack('<i', struct.pack('<I', v))[0]
        return 0

    def get(self, e):
        k = e.arg(0); v = self.ctx.get(k, 0)
        if isinstance(v, str):
            b = (v + '\0').encode('utf-16le'); a = e.alloc(len(b)); e.u.mem_write(a, b); return a
        return v

    def push(self, e):
        self.stack.append(struct.unpack('<i', e.u.mem_read(e.arg(0), 4))[0]); return 0

    def pop(self, e): return self.stack.pop() if self.stack else 0

    def screen(self): return TYPE[self.ctx[1]]

    def tap(self, typ, row, name):
        self.e.w32(self.act + 0x18c, typ)
        b = (name + '\0').encode('utf-16le'); self.e.u.mem_write(self.item + 0x20c, b)
        n = len(self.opened)
        assert self.e.call(0x4570a0, self.act, row, self.item) == 1
        assert len(self.opened) == n + 1 and self.opened[-1][:2] == (CAT, CAT), self.opened
        return self.screen()

    def back(self, typ):
        self.e.w32(self.act + 0x18c, typ)
        n = len(self.opened)
        assert self.e.call(0x456360, self.act) == 1
        assert len(self.opened) == n + 1
        return self.screen()


q = Player(); e = q.e
e.allow(0x4570a0, 0x4572e0)      # lg_activity_category: tap handler (patched)
e.allow(0x456360, 0x456560)      # lg_activity_category: Back handler (patched)
e.stub(0x50b500, lambda e: 100)  # lg_get_record_count_in_table: the album list isn't empty
nav = Nav(q)

# ---------------------------------------------------------------- the library and the player's list filling
for t in FLAG: q.db.execute(f'CREATE TABLE {t}({COLS})')
P = 'a:\\Music\\Artists\\'
SONGS = [  # artist, album, track number, title
    ('Slowdive', 'Souvlaki', 1, 'Alison'), ('Slowdive', 'Souvlaki', 2, 'Machine Gun'), ('Slowdive', 'Souvlaki', 10, 'Dagger'),
    ('Slowdive', 'Pygmalion', 1, 'Rutti'), ('Slowdive', 'Pygmalion', 0, 'Blue Skied an\' Clear'),
    ('Slowdive', 'Just for a Day', 3, 'Catch the Breeze'),
    ('SXTN', 'Asozialisierungsprogramm', 1, 'Hass Frau'), ('SXTN', 'Leben am Limit', 1, 'Intro'), ('SXTN', 'Leben am Limit', 2, 'Kanax'),
    ('Stereolab', 'Dots and Loops', 1, 'Brakhage'),
]
state = {'table': 'PREP_TABLE', 'flag': 0xaa, 'counted': {}}

def insert_db(e):
    """lg_insert_into_music_db: op 9 = the artist's albums (field 3), op 5 = the artist's songs (field 4).
    Like the player: the rows go into PREP_TABLE or PLAY_TABLE, text with its terminating NUL, then the
    flag is set and the rows are counted (lg_set_prep_play_count)."""
    op = e.arg(0); t = state['table']; q.db.execute(f'DELETE FROM {t}')
    if op == 9:
        albums = sorted({al for ar, al, _, _ in SONGS if ar == nav.ctx[3]})
        for i, al in enumerate(albums):
            n = sum(1 for ar, a, _, _ in SONGS if ar == nav.ctx[3] and a == al)
            q.db.execute(f'INSERT INTO {t} VALUES (?,?,?,0,0,0,0,?,0,0,0,0,?,0,0,0,0,0,0,0)', (i, al + Z, al + Z, n, al[0] + Z))
    elif op == 5:
        rows = sorted((s for s in SONGS if s[0] == nav.ctx[4]), key=lambda s: s[3].lower())
        for i, (ar, al, tr, ti) in enumerate(rows):
            q.db.execute(f'INSERT INTO {t} VALUES (?,?,?,?,?,0,0,?,0,0,0,0,?,0,0,0,0,0,0,0)',
                         (i, f'{P}{ar}\\{al}\\{tr:02} {ti}.flac' + Z, ti + Z, al + Z, ar + Z, tr, ti[0] + Z))
    else: raise AssertionError(op)
    state['flag'] = FLAG[t]; count(7 if t == 'PREP_TABLE' else 8); return 1

def count(k):
    t = 'PREP_TABLE' if k == 7 else 'PLAY_TABLE'
    state['counted'][k] = q.db.execute(f'SELECT count(*) FROM {t}').fetchone()[0]; return state['counted'][k]

e.stub(0x50a400, insert_db); e.stub(0x507800, lambda e: state['flag']); e.stub(0x506ec0, lambda e: count(e.arg(0)))
rec = e.alloc(0x800)

def shown():
    """What the list shows: the first <count> rows of the table the flag names (titles without the NUL)."""
    t = 'PREP_TABLE' if state['flag'] == 0xaa else 'PLAY_TABLE'
    k = 7 if t == 'PREP_TABLE' else 8
    rows = q.db.execute(f'SELECT name FROM {t} ORDER BY rowid LIMIT ?', (state['counted'][k],)).fetchall()
    return [r[0].rstrip('\0') for r in rows]

def load(typ):
    """The list screen's loader for the current context (only the patched calls are run)."""
    assert typ == nav.screen()
    if typ == ALBUMS: assert e.call('r16_albums_load', 9, 0, rec, 0, 0) == 1
    elif typ == SONGS_ARTIST: assert e.call('r16_artist_load', 5, 0, rec, 0, 0) == 1
    return shown()

# ---------------------------------------------------------------- albums list, in both tables
for t in FLAG:
    state['table'] = t
    for artist, albums in (('Slowdive', ['Just for a Day', 'Pygmalion', 'Souvlaki']),
                           ('SXTN', ['Asozialisierungsprogramm', 'Leben am Limit']), ('Stereolab', ['Dots and Loops'])):
        nav.ctx.update({1: 'artist'}); nav.stack.clear()
        assert nav.tap(ARTIST, 1, artist) == ALBUMS
        assert load(ALBUMS) == ['All tracks'] + albums, (t, artist, shown())
        nav.back(ALBUMS)
    tab = q.db.execute(f'SELECT id, ck_id FROM {t} ORDER BY rowid').fetchall()
    assert tab == [(-1, 1), (0, 1)], tab           # Stereolab: "All tracks" carries the song count
assert q.exec_log[-1] == 'RELEASE r16'
state['table'] = 'PREP_TABLE'; state['flag'] = 0xac       # some other list: left alone
before = q.db.execute('SELECT count(*) FROM PREP_TABLE').fetchone()
e.stub(0x50a400, lambda e: 1); assert e.call('r16_albums_load', 9, 0, rec, 0, 0) == 1
assert q.db.execute('SELECT count(*) FROM PREP_TABLE').fetchone() == before
e.stub(0x50a400, insert_db)
print('PASS albums list: "All tracks" first and every album shown (the row count is redone), '
      'whether the player builds it in PREP_TABLE or PLAY_TABLE (Slowdive 3, SXTN 2, Stereolab 1 album)')

# ---------------------------------------------------------------- navigation
for t in FLAG:
    state['table'] = t
    nav.ctx.update({1: 'artist', 3: '', 4: ''}); nav.stack.clear()
    assert nav.tap(ARTIST, 12, 'Slowdive') == ALBUMS and nav.ctx[3] == nav.ctx[4] == 'Slowdive' and nav.stack == [12]
    load(ALBUMS)
    # an album: the artist's songs, only that album, in track order
    assert nav.tap(ALBUMS, 3, 'Souvlaki') == SONGS_ARTIST and nav.stack == [12, 3]
    assert nav.ctx[3] == 'Souvlaki' and nav.ctx[4] == 'Slowdive' and nav.proto[-1] == ('in', 'Souvlaki')
    assert load(SONGS_ARTIST) == ['Alison', 'Machine Gun', 'Dagger'], shown()
    # play Alison; the player screen comes back to the same list (loaded again): still only Souvlaki
    nav.stack.append(0)
    assert load(SONGS_ARTIST) == ['Alison', 'Machine Gun', 'Dagger'], shown()
    nav.stack.pop()
    # Back -> the artist's albums, on Souvlaki
    assert nav.back(SONGS_ARTIST) == ALBUMS and nav.ctx[3] == 'Slowdive' and nav.ctx[5] == 3 and nav.stack == [12]
    assert load(ALBUMS)[0] == 'All tracks'
    # numbered tracks first, then the others by title
    assert nav.tap(ALBUMS, 2, 'Pygmalion') == SONGS_ARTIST and load(SONGS_ARTIST) == ['Rutti', 'Blue Skied an\' Clear'], shown()
    nav.back(SONGS_ARTIST)
    # "All tracks": every song of the artist
    assert nav.tap(ALBUMS, 0, 'All tracks') == SONGS_ARTIST and nav.ctx[3] == nav.ctx[4] == 'Slowdive'
    assert len(load(SONGS_ARTIST)) == 6
    assert nav.back(SONGS_ARTIST) == ALBUMS and nav.ctx[5] == 0 and nav.stack == [12]
    # Back from the albums -> the Artist list, on Slowdive
    assert nav.back(ALBUMS) == ARTIST and nav.ctx[5] == 12 and nav.stack == []
print('PASS navigation: Artist -> albums -> album (only its songs, in track order, also after the player screen) '
      '-> Back -> albums -> "All tracks" (all songs) -> Back -> albums -> Back -> Artist list, each on the row tapped')

# An album named "All tracks" that isn't the first row is still an album.
nav.tap(ARTIST, 1, 'Slowdive')
assert nav.tap(ALBUMS, 2, 'All tracks') == SONGS_ARTIST and nav.ctx[3] == 'All tracks'
nav.back(SONGS_ARTIST); nav.back(ALBUMS); assert nav.stack == []
# The Album list is unchanged: album -> songs -> Back -> the Album list.
assert nav.tap(ALBUM, 5, 'Souvlaki') == SONGS_ALBUM and nav.ctx[3] == 'Souvlaki'
assert nav.back(SONGS_ALBUM) == ALBUM and nav.ctx[5] == 5 and nav.stack == []
# The old artist tap list (all songs) opened some other way (e.g. "go to artist" from the player
# screen) shows all songs and goes back to the Artist list, even right after using an artist's albums.
nav.tap(ARTIST, 1, 'Slowdive'); load(ALBUMS); nav.tap(ALBUMS, 3, 'Souvlaki'); load(SONGS_ARTIST)
nav.ctx.update({1: 'an_artist', 3: 'SXTN', 4: 'SXTN'}); nav.stack[:] = [7]
assert load(SONGS_ARTIST) == ['Hass Frau', 'Intro', 'Kanax'], shown()
assert nav.back(SONGS_ARTIST) == ARTIST and nav.ctx[5] == 7
# ... also for the same artist ("go to artist" from the player screen sets fields 3 and 4 to the artist)
nav.tap(ARTIST, 1, 'Slowdive'); load(ALBUMS); nav.tap(ALBUMS, 3, 'Souvlaki'); load(SONGS_ARTIST)
nav.ctx.update({1: 'an_artist', 3: 'Slowdive', 4: 'Slowdive'}); nav.stack[:] = [4]
assert len(load(SONGS_ARTIST)) == 6 and nav.back(SONGS_ARTIST) == ARTIST and nav.ctx[5] == 4
print('PASS unchanged paths: Album list -> songs -> Back; artist songs opened elsewhere show all songs and go '
      'back to the Artist list; an album called "All tracks" is an album')
