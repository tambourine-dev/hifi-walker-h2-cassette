"""R14 library tidy-up (addon/library.sql), executed by SQLite 3.12.2 (the player's version,
built as toolchain/sqlrun, see toolchain/README.md) against a database with the player's exact table definitions.
The library is modeled on the 2026-12-14 device report plus edge cases.
"""
import sqlite3, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from gen_library_sql import expand

from player_db import COLS, SCHEMA, SQLRUN

P = 'a:\\Music\\'
SOUV = P + 'Artists\\Slowdive\\Souvlaki (1993)\\'
DREAM = P + 'Playlists\\Now come step into the dream\\'
souv = ['Alison', 'Machine Gun', '40 Days', 'Sing', 'Here She Comes', 'Souvlaki Space Station',
        'When the Sun Hits', 'Altogether', 'Melon Yellow', 'Dagger']
tracks = []   # (path, title, album, artist, genre, year, ck_id)
for i, t in enumerate(souv, 1):
    tracks.append((f'{SOUV}Slowdive - Souvlaki - {i:02} - {t}.flac', t, 'Souvlaki', 'Slowdive', 'Shoegaze', 1993, i))
# The playlist folder: its own copies of 7 Souvlaki tracks (as on the card) plus other songs.
for n, t in zip(range(40, 47), ['Alison', 'Machine Gun', 'Sing', 'Here She Comes', 'Souvlaki Space Station', 'When the Sun Hits', 'Dagger']):
    tracks.append((f'{DREAM}{n} - {t}.flac', t, 'Souvlaki', 'Slowdive', 'Shoegaze', 1993, souv.index(t) + 1))
tracks.append((f'{DREAM}01 - little bugs.flac', 'little bugs', 'little bugs', 'Ana Roxanne', 'Ambient', 2020, 1))
# Alison on another release stays (different album).
tracks.append((P + 'Artists\\Slowdive\\Outside Your Room EP (1993)\\02 - Alison.flac', 'Alison', 'Outside Your Room EP', 'Slowdive', 'Shoegaze', 1993, 2))
# Same artist, same album name, different releases -> split by year.
for i, t in enumerate(['Slowdive', 'Avalyn I', 'Avalyn II'], 1):
    tracks.append((f'{P}Artists\\Slowdive\\Slowdive (1990)\\{i:02} - {t}.flac', t, 'Slowdive', 'Slowdive', 'Shoegaze', 1990, i))
for i, t in enumerate(['Slomo', 'Star Roving', "Don't Know Why"], 1):
    tracks.append((f'{P}Artists\\Slowdive\\Slowdive (2017)\\{i:02} - {t}.flac', t, 'Slowdive', 'Slowdive', 'Shoegaze', 2017, i))
# Different artists, same album name -> split by artist.
for i, t in enumerate(['Dancing Queen', 'Waterloo'], 1):
    tracks.append((f'{P}Artists\\ABBA\\Greatest Hits\\{i:02} {t}.flac', t, 'Greatest Hits', 'ABBA', 'Pop', 1992, i))
for i, t in enumerate(['Bohemian Rhapsody', "Don't Stop Me Now", 'Somebody to Love'], 1):
    tracks.append((f'{P}Artists\\Queen\\Greatest Hits\\{i:02} {t}.flac', t, 'Greatest Hits', 'Queen', 'Rock', 1981, i))
# Multi-disc compilation in CD1/CD2 folders: never split, never deduped across its discs.
for d in (1, 2):
    for i, a in enumerate(['Artist A', 'Artist B', 'Artist C'], 1):
        tracks.append((f'{P}Comp\\Now 100\\CD{d}\\{i:02} Song {d}{i}.flac', f'Song {d}{i}', 'Now 100', a, 'Pop', 2018, i))
    tracks.append((f'{P}Comp\\Now 100\\CD{d}\\09 Intro.flac', 'Intro', 'Now 100', 'Artist A', 'Pop', 2018, 9))
# Two different tracks with the same title in ONE folder: both kept.
tracks.append((f'{P}Artists\\X\\Album X\\03 Interlude.flac', 'Interlude', 'Album X', 'X', 'Jazz', 2000, 3))
tracks.append((f'{P}Artists\\X\\Album X\\07 Interlude.flac', 'Interlude', 'Album X', 'X', 'Jazz', 2000, 7))
# A track with no album tag is never deduped.
tracks.append((f'{P}Loose\\untitled.mp3', 'untitled', '', 'Someone', '', 0, 0))
tracks.append((f'{P}Loose2\\untitled.mp3', 'untitled', '', 'Someone', '', 0, 0))


def build(favorites=True):
    d = tempfile.mkdtemp(); db = Path(d) / 'usrlocal_media.db'
    c = sqlite3.connect(db)
    for s in SCHEMA: c.execute(s)
    ids = {}
    for k, (path, t, al, ar, g, y, ck) in enumerate(tracks):
        ids[path] = 1000 + k
        c.execute('INSERT INTO MEDIA_TABLE VALUES (?,?,?,?,?,?,?,?,0,0,0,-1,?,?,96000,24,0,2,9,"")',
                  (1000 + k, path, t, al, ar, g, y, ck, t[0].upper(), 1000 + k))
    # A CUE image with two child tracks: never touched even though a title repeats.
    for q in (0, 1):
        c.execute('INSERT INTO MEDIA_TABLE VALUES (?,?,?,?,?,?,?,?,1,0,0,?,?,0,44100,16,0,2,1,"")',
                  (5000 + q, P + 'Cue\\live.flac', 'Alison', 'Souvlaki', 'Slowdive', 'Shoegaze', 1993, q + 1, q, 'A'))
    for tbl, col in (('ALBUM_TABLE', 'album'), ('ARTIST_TABLE', 'artist'), ('GENRE_TABLE', 'genre')):
        rows = c.execute(f'SELECT {col}, COUNT(*) FROM MEDIA_TABLE GROUP BY {col} ORDER BY {col} COLLATE NOCASE').fetchall()
        for i, (v, n) in enumerate(rows):
            c.execute(f'INSERT INTO {tbl} VALUES (?,?,?,?)', (i + 1, v, (v or '#')[0].upper(), n))
    # Favorites (COLLECT_TABLE) and Recently played (HISTORY_TABLE), as in the report: old paths.
    if not favorites: c.commit(); c.close(); return db
    def fav(tbl, path, t, al, ar, cue=-1, i=1):
        c.execute(f'INSERT INTO {tbl} VALUES (?,?,?,?,?,"g",0,0,0,0,0,?,"",0,0,0,0,0,0,"")', (i, path, t, al, ar, cue))
    fav('COLLECT_TABLE', P + 'Slowdive\\1993 - Souvlaki\\02 Machine Gun.flac', 'Machine Gun', 'Souvlaki', 'Slowdive', i=133)  # moved: album+artist match
    fav('COLLECT_TABLE', P + 'Public (Soulseek)\\Ana\\little bugs\\01 - little bugs.flac', 'little bugs', 'other', 'other', i=518)  # moved: file name match
    fav('COLLECT_TABLE', DREAM + '40 - Alison.flac', 'Alison', 'Souvlaki', 'Slowdive', i=7)        # copy removed by dedupe
    fav('COLLECT_TABLE', P + 'Gone\\Nothing like it.flac', 'Nothing like it', 'Gone', 'Nobody', i=9)  # no match: stays
    fav('COLLECT_TABLE', SOUV + 'Slowdive - Souvlaki - 08 - Altogether.flac', 'Altogether', 'Souvlaki', 'Slowdive', i=ids[SOUV + 'Slowdive - Souvlaki - 08 - Altogether.flac'])  # fine
    fav('COLLECT_TABLE', P + 'Queen Old\\Bohemian Rhapsody.flac', 'Bohemian Rhapsody', 'Greatest Hits', 'Queen', i=11)  # album renamed by split
    fav('HISTORY_TABLE', P + 'Slowdive\\1993 - Souvlaki\\01 Alison.flac', 'Alison', 'Souvlaki', 'Slowdive', i=1)
    c.commit(); c.close()
    return db


def run(db):
    script = Path(db).parent / 'tidy.sql'
    script.write_text('begin transaction;\n' + expand() + 'commit;\n')
    r = subprocess.run([str(SQLRUN), str(db), str(script)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    if r.stderr: print(r.stderr)
    assert r.stdout.startswith('3.12.2 ok'), r.stdout
    return sqlite3.connect(db)


def q(c, sql, *a): return c.execute(sql, a).fetchall()


db = build(); c = run(db)
# 1. duplicates
souvlaki = q(c, "SELECT path FROM MEDIA_TABLE WHERE album='Souvlaki' AND has_child_file=0 ORDER BY ck_id")
assert [p for (p,) in souvlaki] == [f'{SOUV}Slowdive - Souvlaki - {i:02} - {t}.flac' for i, t in enumerate(souv, 1)], souvlaki
assert q(c, "SELECT COUNT(*) FROM MEDIA_TABLE WHERE path LIKE ?", DREAM + '4%') == [(0,)]
assert q(c, "SELECT COUNT(*) FROM MEDIA_TABLE WHERE path=?", DREAM + '01 - little bugs.flac') == [(1,)]
assert q(c, "SELECT COUNT(*) FROM MEDIA_TABLE WHERE name='Alison' AND album='Outside Your Room EP'") == [(1,)]
assert q(c, "SELECT COUNT(*) FROM MEDIA_TABLE WHERE name='Interlude'") == [(2,)]
assert q(c, "SELECT COUNT(*) FROM MEDIA_TABLE WHERE name='Intro'") == [(2,)]
assert q(c, "SELECT COUNT(*) FROM MEDIA_TABLE WHERE name='untitled'") == [(2,)]
assert q(c, "SELECT COUNT(*) FROM MEDIA_TABLE WHERE has_child_file=1") == [(2,)]
assert q(c, "SELECT cn FROM ALBUM_TABLE WHERE album='Souvlaki'") == [(12,)]       # 10 files + 2 CUE rows (was 19)
assert q(c, "SELECT cn FROM ARTIST_TABLE WHERE artist='Slowdive'") == [(19,)], q(c, "SELECT cn FROM ARTIST_TABLE WHERE artist='Slowdive'")  # 26 rows - 7 copies
print('PASS duplicates: 7 Souvlaki copies in the playlist folder hidden; real album, other releases, CUE tracks,')
print('     same-folder and same-album-folder (CD1/CD2) repeats and untagged files kept; song counts corrected')
# 2. same-name albums
albums = [a for (a,) in q(c, "SELECT album FROM ALBUM_TABLE")]
for a in ['Slowdive (1990)', 'Slowdive (2017)', 'Greatest Hits (ABBA)', 'Greatest Hits (Queen)', 'Now 100', 'Souvlaki']:
    assert a in albums, (a, albums)
assert 'Slowdive' not in albums and 'Greatest Hits' not in albums, albums
assert albums == sorted(albums, key=str.lower), albums
assert q(c, "SELECT COUNT(*) FROM MEDIA_TABLE WHERE album='Slowdive (2017)'") == [(3,)]
assert q(c, "SELECT cn, character FROM ALBUM_TABLE WHERE album='Greatest Hits (Queen)'") == [(3, 'G')]
ids = [i for (i,) in q(c, "SELECT id FROM ALBUM_TABLE")]; assert len(ids) == len(set(ids)), ids
assert q(c, "SELECT COUNT(DISTINCT album) FROM MEDIA_TABLE WHERE path LIKE ?", P + 'Comp\\%') == [(1,)]
print('PASS same-name albums: Slowdive 1990/2017 split by year, Greatest Hits split by artist, compilation on')
print('     CD1/CD2 kept together; album list stays alphabetical with unique ids and correct counts')
# 3. favorites / recently played
favs = q(c, "SELECT id, path FROM COLLECT_TABLE ORDER BY rowid")
assert favs[0][1] == SOUV + 'Slowdive - Souvlaki - 02 - Machine Gun.flac', favs[0]
assert favs[1][1] == DREAM + '01 - little bugs.flac', favs[1]
assert favs[2][1] == SOUV + 'Slowdive - Souvlaki - 01 - Alison.flac', favs[2]
assert favs[3][1] == P + 'Gone\\Nothing like it.flac' and favs[3][0] == 9
assert favs[4][1] == SOUV + 'Slowdive - Souvlaki - 08 - Altogether.flac'
assert favs[5][1] == P + 'Artists\\Queen\\Greatest Hits\\01 Bohemian Rhapsody.flac', favs[5]
for i, p in favs[:3]:
    assert q(c, "SELECT id FROM MEDIA_TABLE WHERE path=?", p) == [(i,)], (i, p)
assert q(c, "SELECT path FROM HISTORY_TABLE") == [(SOUV + 'Slowdive - Souvlaki - 01 - Alison.flac',)]
print('PASS favorites/recently played: moved files re-linked by title + album/artist or file name, order kept;')
print('     entries without a match left unchanged')
# Idempotent: a second run (e.g. a scan that found nothing new) changes nothing further.
before = {t: q(c, f'SELECT * FROM {t} ORDER BY rowid') for t in ('MEDIA_TABLE', 'ALBUM_TABLE', 'COLLECT_TABLE', 'HISTORY_TABLE')}
c.close(); c = run(db)
after = {t: q(c, f'SELECT * FROM {t} ORDER BY rowid') for t in before}
assert before == after
print('PASS second run: no further changes')
# Robustness: an empty library (card missing) changes nothing; an error rolls back completely.
db2 = build(); c2 = sqlite3.connect(db2); c2.execute('DELETE FROM MEDIA_TABLE'); c2.commit()
fav_before = q(c2, 'SELECT * FROM COLLECT_TABLE'); alb_before = q(c2, 'SELECT * FROM ALBUM_TABLE'); c2.close()
c2 = run(db2); assert q(c2, 'SELECT * FROM COLLECT_TABLE') == fav_before and q(c2, 'SELECT * FROM ALBUM_TABLE') == alb_before
print('PASS empty library: favorites and album list untouched')

# ---------------------------------------------------------------- R15.1: the player's hidden terminators
# The player stores every text value with its terminating NUL (it binds strings including the terminator).
# R14 computed folders with rtrim(), which stops reading at that NUL, so on the player every track became
# its own folder: albums were split per artist ("kleine Feuer" x6, all shown with the same name) and
# duplicates kept the wrong copy. The tidy-up must give the same result with and without terminators,
# and names it writes keep exactly one terminator, as the player's own queries bind them that way.
TEXT = {'MEDIA_TABLE': ('path', 'name', 'album', 'artist', 'genre'), 'COLLECT_TABLE': ('path', 'name', 'album', 'artist', 'genre'),
        'HISTORY_TABLE': ('path', 'name', 'album', 'artist', 'genre'), 'ALBUM_TABLE': ('album',), 'ARTIST_TABLE': ('artist',),
        'GENRE_TABLE': ('genre',)}
plain, nul = build(), build()
cn = sqlite3.connect(nul)
for tbl, cols in TEXT.items():
    cn.execute(f"UPDATE {tbl} SET " + ', '.join(f"{k}={k}||char(0)" for k in cols))
cn.commit(); cn.close()
cp, cz = run(plain), run(nul)
def state(c, strip):
    f = (lambda v: v[:-1] if isinstance(v, str) and v.endswith('\0') else v) if strip else (lambda v: v)
    out = {}
    for tbl, cols in TEXT.items():
        out[tbl] = sorted(tuple(f(v) for v in r) for r in c.execute(f"SELECT rowid, {', '.join(cols)} FROM {tbl}"))
    return out
sp, sz = state(cp, False), state(cz, True)
for tbl in TEXT: assert sp[tbl] == sz[tbl], (tbl, [r for r in sz[tbl] if r not in sp[tbl]][:5])
bad = q(cz, "SELECT album FROM MEDIA_TABLE WHERE length(CAST(album AS BLOB)) <> length(CAST(substr(album,1,length(album)) AS BLOB))+1")
assert not bad, bad[:5]
assert q(cz, "SELECT COUNT(*) FROM ALBUM_TABLE WHERE album='Greatest Hits (Queen)'||char(0)") == [(1,)]
print('PASS terminators: same duplicates, album splits and relinked favorites when every text value ends in the '
      "player's hidden NUL; new album names keep exactly one")

# Speed: 5,000 tracks (twice the user's library), 300 favorites, 500 history entries, many moved.
import time, random
rnd = random.Random(5)
tracks.clear()
for a in range(250):
    for t in range(20):
        al = f'Album {a // 2}' if a % 7 else 'Greatest Hits'
        tracks.append((f'{P}Artists\\Artist {a}\\{al}\\{t:02} Song {t}.flac', f'Song {t}', al, f'Artist {a}', 'G', 2000 + a % 20, t))
db3 = build(favorites=False); c3 = sqlite3.connect(db3)
for tbl, n in (('COLLECT_TABLE', 300), ('HISTORY_TABLE', 500)):
    for i in range(n):
        p, t, al, ar, *_ = rnd.choice(tracks)
        c3.execute(f'INSERT OR IGNORE INTO {tbl} VALUES (?,?,?,?,?,"g",0,0,0,0,0,-1,"",0,0,0,0,0,0,"")',
                   (i, p.replace('Artists', 'Old') if i % 2 else p, t, al, ar))
c3.commit(); c3.close()
t0 = time.time(); c3 = run(db3); dt = time.time() - t0
moved = q(c3, "SELECT COUNT(*) FROM COLLECT_TABLE WHERE path LIKE '%\\Old\\%'")[0][0]
print(f'PASS speed: 5,000 tracks / 800 favorites+history in {dt*1000:.0f} ms on this Mac '
      f'(~{dt*40:.1f} s estimated on the player); {moved} favorites left unmatched')
assert dt < 2.0, dt
