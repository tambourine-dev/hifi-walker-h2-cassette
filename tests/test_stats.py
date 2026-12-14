"""R15 listening statistics (addon/stats.sql) on SQLite 3.12.2, the player's version, with the
player's exact table definitions. Covers tags, the Last.fm export, the text report and the
auto-playlists (Top songs per month/year, Most played, Never played, Recently added)."""
import sqlite3, sys, tempfile, calendar
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from gen_library_sql import expand
from player_db import SCHEMA, run_sql

P = 'a:\\Music\\Artists\\'
lib = {  # path: (title, album, artist, genre, track)
    P + 'Slowdive\\Souvlaki\\01 Alison.flac': ('Alison', 'Souvlaki', 'Slowdive', 'Shoegaze', 1),
    P + 'Slowdive\\Souvlaki\\02 Machine Gun.flac': ('Machine Gun', 'Souvlaki', 'Slowdive', 'Shoegaze', 2),
    P + 'Slowdive\\Souvlaki\\04 Sing.flac': ('Sing', 'Souvlaki', 'Slowdive', 'Shoegaze', 4),
    P + 'Ikkimel\\Fotze\\03 Keta und Krawall.flac': ('Keta und Krawall', 'Fotze', 'Ikkimel', 'Rap', 3),
    P + 'Ikkimel\\Fotze\\05 Deutschland.flac': ('DEUTSCHLAND \U0001F1E9\U0001F1EA', 'Fotze', 'Ikkimel', 'Rap', 5),
    P + 'Fontaines D.C\\Romance\\01 Romance.flac': ('Romance', 'Romance', 'Fontaines D.C.', 'Rock', 1),
    P + 'Fontaines D.C\\Romance\\02 Starburster.flac': ('Starburster', 'Romance', 'Fontaines D.C.', 'Rock', 2),
    P + 'Untagged\\demo.flac': ('demo', '', '', '', 0),
}
added = {  # file date on the card (Recently added)
    P + 'Slowdive\\Souvlaki\\01 Alison.flac': 100, P + 'Slowdive\\Souvlaki\\02 Machine Gun.flac': 101,
    P + 'Slowdive\\Souvlaki\\04 Sing.flac': 102, P + 'Ikkimel\\Fotze\\03 Keta und Krawall.flac': 500,
    P + 'Ikkimel\\Fotze\\05 Deutschland.flac': 499, P + 'Fontaines D.C\\Romance\\01 Romance.flac': 300,
}
T = lambda y, m, d, h=12: calendar.timegm((y, m, d, h, 0, 0))
ALISON, MG, SING = (P + 'Slowdive\\Souvlaki\\01 Alison.flac', P + 'Slowdive\\Souvlaki\\02 Machine Gun.flac',
                    P + 'Slowdive\\Souvlaki\\04 Sing.flac')
KETA, DE, ROM = (P + 'Ikkimel\\Fotze\\03 Keta und Krawall.flac', P + 'Ikkimel\\Fotze\\05 Deutschland.flac',
                 P + 'Fontaines D.C\\Romance\\01 Romance.flac')
listens = [  # (ts, clock_ok, path, duration ms)
    (T(2025, 6, 1), 1, ROM, 250000),
    (T(2026, 11, 3), 1, ALISON, 230000), (T(2026, 11, 4), 1, ALISON, 230000), (T(2026, 11, 5), 1, KETA, 150000),
    (T(2026, 12, 1), 1, KETA, 150000), (T(2026, 12, 2), 1, KETA, 150000), (T(2026, 12, 3), 1, DE, 170000),
    (T(2026, 12, 4), 1, ALISON, 230000),
    (T(2014, 12, 11), 0, MG, 260000),                                   # clock not set yet
    (T(2026, 12, 5), 1, 'a:\\Downloads\\Some Song.mp3', 200000),        # not in the library
    (T(2026, 12, 6), 1, P + 'Untagged\\demo.flac', 90000),              # in the library, no artist
]


def build(db):
    c = sqlite3.connect(db)
    for s in SCHEMA: c.execute(s)
    for k, (path, (t, al, ar, g, n)) in enumerate(lib.items()):
        c.execute('INSERT INTO MEDIA_TABLE VALUES (?,?,?,?,?,?,2020,?,0,0,0,-1,?,0,44100,16,0,2,9,"")',
                  (k + 1, path, t, al, ar, g, n, t[0]))
    c.execute(expand(name='stats').split(';')[0])  # CASSETTE_LISTEN
    c.execute('CREATE TABLE IF NOT EXISTS CASSETTE_ADDED(path TEXT COLLATE NOCASE PRIMARY KEY, added INT)')
    c.executemany('INSERT INTO CASSETTE_ADDED VALUES (?,?)', added.items())
    c.executemany('INSERT INTO CASSETTE_LISTEN(ts,clock_ok,path,dur,sent) VALUES (?,?,?,?,0)', listens)
    c.commit(); c.close()


def run(db, now):
    sql = f'CREATE TEMP TABLE IF NOT EXISTS c_now(t INT);\nINSERT INTO c_now VALUES ({now});\n' \
          'CREATE TEMP TABLE IF NOT EXISTS c_opt(scan INT);\nINSERT INTO c_opt VALUES (1);\n' + expand(name='stats') + \
          'CREATE TABLE out_scrob AS SELECT * FROM temp.c_scrob;\nCREATE TABLE out_report AS SELECT * FROM temp.c_report;\n' \
          'CREATE TABLE out_pl AS SELECT p.list, p.pos, m.path FROM temp.c_pl p JOIN MEDIA_TABLE m ON m.rowid=p.mr ORDER BY p.rowid;\n' \
          'CREATE TABLE out_lists AS SELECT list FROM temp.c_lists ORDER BY ord;\n'
    run_sql(db, sql)
    return sqlite3.connect(db)


d = Path(tempfile.mkdtemp()); db = d / 'usrlocal_media.db'; build(db)
c = run(db, T(2026, 12, 14, 9))
q = lambda sql, *a: c.execute(sql, a).fetchall()

# Tags
assert q("SELECT name, album, artist, genre, ck_id FROM CASSETTE_LISTEN WHERE path=?", DE)[0] == \
    ('DEUTSCHLAND \U0001F1E9\U0001F1EA', 'Fotze', 'Ikkimel', 'Rap', 5)
assert q("SELECT name, artist FROM CASSETTE_LISTEN WHERE path LIKE 'a:\\Downloads%'") == [('Some Song', '')]
print('PASS tags: taken from the library at listening time; files outside the library use their file name')

# Last.fm export
lines = [l for (r, l) in q('SELECT * FROM out_scrob ORDER BY rowid')]
assert lines[0] == f'Fontaines D.C.\tRomance\tRomance\t1\t250\tL\t{T(2025, 6, 1)}\t', lines[0]
assert len(lines) == 8, lines   # 11 listens - clock not set - no artist (2)
assert lines[-1] == f'Slowdive\tSouvlaki\tAlison\t1\t230\tL\t{T(2026, 12, 4)}\t', lines[-1]
assert not any('Some Song' in l or 'demo' in l or 'Machine Gun' in l for l in lines)
assert q('SELECT sent, COUNT(*) FROM CASSETTE_LISTEN GROUP BY sent') == [(0, 8), (2, 3)]
print('PASS Last.fm export: Rockbox .scrobbler.log lines (artist, album, title, track, seconds, L, time);')
print('     listens without a set clock or without an artist are never exported')

# Report
rep = [l for (s, l) in q('SELECT * FROM out_report ORDER BY seq')]
text = '\n'.join(rep)
heads = [l.strip() for l in text.split('\n') if l.startswith('==')]
assert heads == ['== 2026 (9 listens) ==', '== December 2026 (6 listens) ==', '== November 2026 (3 listens) ==',
                 '== 2025 (1 listen) ==', '== June 2025 (1 listen) ==', '== Since install (11 listens) =='], heads
dec = text[text.index('== December 2026'):text.index('== November 2026')]
assert ('Top songs\n  1. Keta und Krawall - Ikkimel (2)\n  2. demo (1)\n  3. Some Song (1)\n  4. Alison - Slowdive (1)\n'
        '  5. DEUTSCHLAND \U0001F1E9\U0001F1EA - Ikkimel (1)\n') in dec, dec
assert 'Top artists\n  1. Ikkimel (3)\n  2. Slowdive (1)\n' in dec, dec
assert 'Top albums\n  1. Fotze - Ikkimel (3)\n  2. Souvlaki - Slowdive (1)\n' in dec, dec
assert 'Top genres\n  1. Rap (3)\n  2. Shoegaze (1)\n' in dec, dec
y26 = text[text.index('== 2026'):text.index('== December 2026')]
assert '  1. Alison - Slowdive (3)\n  2. Keta und Krawall - Ikkimel (3)\n' in y26, y26   # tie: most recent listen first
allt = text[text.index('== Since install'):]
assert 'Top artists\n  1. Slowdive (4)\n' in allt, allt   # Machine Gun (clock not set) counts in "Since install" only
assert 'Machine Gun' not in text[:text.index('== Since install')]
assert rep[0] == 'H2 Cassette listening stats, updated 2026-12-14 09:00'
print('PASS report: each year then its months (newest first), then since install; top songs, artists,')
print('     albums and genres; ties go to the most recent listen; listens without a set clock only count since install')
(d / 'report.txt').write_text(text + '\n')

# Auto-playlists
pl = {}
for list_, pos, path in q('SELECT * FROM out_pl'): pl.setdefault(list_, []).append(path)
assert sorted(l for (l,) in q('SELECT * FROM out_lists')) == sorted(pl) == ['Most played', 'Never played', 'Recently added',
    'Top songs - 2025', 'Top songs - 2026', 'Top songs - December 2026', 'Top songs - June 2025', 'Top songs - November 2026'], sorted(pl)
assert pl['Top songs - December 2026'] == [KETA, P + 'Untagged\\demo.flac', ALISON, DE], pl['Top songs - December 2026']   # "Some Song" is not in the library
assert pl['Top songs - November 2026'] == [ALISON, KETA]
assert pl['Most played'][:2] == [ALISON, KETA] and MG in pl['Most played']
assert pl['Never played'] == [P + 'Fontaines D.C\\Romance\\02 Starburster.flac', SING], pl['Never played']
assert pl['Recently added'] == [KETA, DE, ROM, ALISON, MG, SING], pl['Recently added']
print('PASS auto-playlists: Top songs per month and year, Most played, Never played (in folder order),')
print('     Recently added (newest folder first, tracks in folder order)')

# Second run: nothing new to export; report and playlists unchanged.
c.execute('DROP TABLE out_scrob'); c.execute('DROP TABLE out_report'); c.execute('DROP TABLE out_pl'); c.execute('DROP TABLE out_lists')
c.execute('UPDATE CASSETTE_LISTEN SET sent=1 WHERE sent=0'); c.commit(); c.close()
c = run(db, T(2026, 12, 14, 9))
assert q('SELECT COUNT(*) FROM out_scrob') == [(0,)]
assert '\n'.join(l for (s, l) in q('SELECT * FROM out_report ORDER BY seq')) == text
print('PASS second run: nothing exported twice; same report')

# Empty database (fresh install): no errors, no playlists except Never played.
d2 = Path(tempfile.mkdtemp()); db2 = d2 / 'usrlocal_media.db'
c2 = sqlite3.connect(db2); [c2.execute(s) for s in SCHEMA]; c2.commit(); c2.close()
c2 = run(db2, T(2026, 12, 14, 9))
assert c2.execute('SELECT COUNT(*) FROM out_pl').fetchall() == [(0,)]
assert len(c2.execute('SELECT * FROM out_report').fetchall()) == 3
print('PASS fresh install: tables created, empty report, no playlists')
print('\nReport preview:\n' + text)

# ---------------------------------------------------------------- R15.1: real-size library, a year of listening
# The R15 statistics looked tracks up by path/title in MEDIA_TABLE (no index there): with the user's 2,652
# tracks "Recently added" alone took 1.3 s on a Mac, minutes on the player, on its UI thread, so the
# player froze after a scan and restarted. With a year of listens the top-song playlists took 78 s.
# Also every value the player stores ends in a hidden NUL (see test_library.py): tags copied into
# CASSETTE_LISTEN must come out without it, or Last.fm lines and the report would be cut short.
import random, time
rnd = random.Random(7)
d3 = Path(tempfile.mkdtemp()) / 'usrlocal_media.db'
c3 = sqlite3.connect(d3)
for s in SCHEMA: c3.execute(s)
paths = []
for k in range(2652):
    ar = f'Artist {k // 40}'; al = f'Album {k // 12}'; p = f'a:\\Music\\Artists\\{ar}\\{al}\\{k % 12 + 1:02} Song {k}.flac'
    paths.append(p)
    c3.execute('INSERT INTO MEDIA_TABLE VALUES (?,?,?,?,?,?,2020,?,0,0,0,-1,?,0,44100,16,0,2,9,"")',
               (k + 1, p + '\0', f'Song {k}\0', al + '\0', ar + '\0', f'Genre {k % 9}\0', k % 12 + 1, 'S\0'))
c3.execute(expand(name='stats').split(';')[0])
c3.execute('CREATE TABLE IF NOT EXISTS CASSETTE_ADDED(path TEXT COLLATE NOCASE PRIMARY KEY, added INT)')
c3.executemany('INSERT INTO CASSETTE_ADDED VALUES (?,?)', [(p, 1700000000 + rnd.randrange(30000000)) for p in paths])
start = T(2025, 12, 14, 9)
listened = [paths[int(rnd.paretovariate(1.2)) % 2000] for _ in range(5000)]
c3.executemany('INSERT INTO CASSETTE_LISTEN(ts,clock_ok,path,dur,sent) VALUES (?,1,?,200000,0)',
               [(start + i * 6300, p) for i, p in enumerate(listened)])
c3.commit(); c3.close()
t0 = time.time(); c3 = run(d3, start + 5000 * 6300 + 60); dt = time.time() - t0
assert dt < 3.0, dt
assert c3.execute("SELECT COUNT(*) FROM CASSETTE_LISTEN WHERE artist LIKE 'Artist %' AND instr(CAST(name||album||artist||genre AS BLOB), X'00')=0").fetchone()[0] == 5000
assert all('\0' not in l and l.count('\t') == 7 for (l,) in c3.execute('SELECT line FROM out_scrob'))
assert c3.execute('SELECT COUNT(*) FROM out_scrob').fetchone()[0] == 5000
played = set(listened)
never = [p.rstrip('\0') for (p,) in c3.execute("SELECT path FROM out_pl WHERE list='Never played'")]
assert len(never) == 2652 - len(played) and not played & set(never)
recent = [p for (p,) in c3.execute("SELECT path FROM out_pl WHERE list='Recently added'")]
assert len(recent) == 100
top = c3.execute("SELECT line FROM out_report WHERE line LIKE '  1. %'").fetchall()
assert top and all('\0' not in l for (l,) in top)
print(f'PASS scale: 2,652 tracks and a year of listens (5,000) in {dt*1000:.0f} ms on this Mac (R15: over a minute); '
      'tags without the hidden NUL, Never played excludes every played track, Recently added has 100')
