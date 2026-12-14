"""R15 in the emulator: the compiled addon (listen.h, stats.h, sys.h) runs for real; the player's
playback state, files, system calls and SQLite are Python models. The statistics SQL itself is
verified on SQLite 3.12.2 by test_stats.py; here a real (newer) SQLite stands behind the C glue."""
from player_model import *   # Player, Emu, T, LOG, RESUME, Z, cbytes, expand, SCHEMA, COLS, ...

P = 'a:\\Music\\Artists\\'
A_200 = P + 'Slowdive\\Souvlaki\\01 Alison.flac'
B_600 = P + 'Slowdive\\Souvlaki\\10 Dagger.flac'
C_20 = P + 'Interludes\\03 Intro.flac'
D_300 = P + 'Ikkimel\\Fotze\\03 Keta.flac'
LONG = P + 'Podcasts\\Episode 12 \U0001F399.mp3'

# ---------------------------------------------------------------- listens (player thread)
p = Player(); e = p.e
start = e.time
p.play_track(A_200, 200_000); p.tick(n=1)
p.tick(n=199)                     # 0.5 s .. 100 s played
assert p.listens() == [], p.listens()
p.tick(n=1)                       # 100.5 s: half reached
assert p.listens() == [f'{start}\t200000\t{A_200}'], p.listens()
p.tick(n=220)                     # to the end: counted once
assert len(p.listens()) == 1
print('PASS listen: counted once, when half of the track was played (start time, length, path)')

p.play_track(B_600, 600_000); t0 = e.time; p.tick(n=1)
p.tick(n=479); assert len(p.listens()) == 1
p.tick(n=1); assert p.listens()[-1] == f'{t0}\t600000\t{B_600}', p.listens()   # 240 s of a 10-minute track
print('PASS listen: long tracks count after 4 minutes')

p.play_track(C_20, 20_000); p.tick(n=60); assert len(p.listens()) == 2
print('PASS listen: tracks under 30 seconds never count')

p.play_track(D_300, 300_000); p.tick(n=21)          # 10 s
p.pos = 200_000; p.tick(n=1)                       # seek to 3:20
p.tick(n=199)                                       # to the end: about 110 s actually played
assert len(p.listens()) == 2
print('PASS listen: seeking does not count as listening (10 s + seek + 100 s of a 300 s track: no listen)')

p.play_track(A_200, 200_000); p.tick(n=100); p.state = 1; p.tick(n=300); assert len(p.listens()) == 2   # paused at 50 s
p.state = 0; p.tick(n=101); assert len(p.listens()) == 3
p.tick(n=200); t1 = e.time; p.pos = 0; p.tick(n=1)  # repeat one: same file from the start
p.tick(n=201); assert len(p.listens()) == 4 and p.listens()[-1].startswith(f'{t1}\t200000\t'), p.listens()
print('PASS listen: pausing adds nothing; playing the same track again (repeat one) is a new listen')

# ---------------------------------------------------------------- resume (player thread)
p.play_track(LONG, 3600_000); p.tick(n=1); p.calls.clear()
p.tick(n=3000)                                      # 25 minutes
assert RESUME in p.files                            # saved every minute while playing
p.play_track(A_200, 200_000); p.tick(n=1)            # leave the episode at ~25:00
saved = p.files[RESUME]
assert saved[:6] == b'H2RS\x01\x01', saved[:6]
l = saved[6]; assert saved[7:7 + 2 * l].decode('utf-16le', 'surrogatepass') == LONG
pos = struct.unpack('<i', saved[7 + 2 * l:11 + 2 * l])[0]; assert 1_499_000 <= pos <= 1_501_000, pos
p.play_track(LONG, 3600_000); p.tick(n=1)
assert p.calls[-3:] == [('set_param', 0x12, 0, 0), ('seek', pos), ('play',)], p.calls[-3:]
print(f'PASS resume: a 60-minute file left at {pos // 60000} min continues there (same calls as the native seek)')
p.calls.clear(); p.tick(n=10); assert not any(c[0] == 'seek' for c in p.calls)
p.pos = 3_570_000; p.tick(n=1); p.play_track(A_200, 200_000); p.tick(n=1)   # finished it (last minute)
assert p.files[RESUME][5] == 0, p.files[RESUME]
p.play_track(LONG, 3600_000); p.calls.clear(); p.tick(n=3)
assert not any(c[0] == 'seek' for c in p.calls)
p.play_track(D_300, 300_000); p.pos = 120_000; p.tick(n=2); p.play_track(A_200, 200_000); p.tick(n=1)
assert p.files[RESUME][5] == 0          # short files never get a position
print('PASS resume: finished files and files under 20 minutes start from the beginning')

# ---------------------------------------------------------------- refresh (UI thread)
q = Player(); e = q.e
lib = [(A_200, 'Alison', 'Souvlaki', 'Slowdive', 'Shoegaze', 1), (B_600, 'Dagger', 'Souvlaki', 'Slowdive', 'Shoegaze', 10),
       (D_300, 'Keta', 'Fotze', 'Ikkimel', 'Rap', 3), (C_20, 'Intro', 'Interludes', 'Various', 'Ambient', 3)]
for k, (path, t, al, ar, g, n) in enumerate(lib):
    q.db.execute('INSERT INTO MEDIA_TABLE VALUES (?,?,?,?,?,?,2020,?,0,0,0,-1,?,0,44100,16,0,2,9,"")', (k + 1, path + Z, t + Z, al + Z, ar + Z, g + Z, n, t[0] + Z))
bad = T(2014, 12, 11, 3)                            # the player's clock before it is set
e.time = bad + 600
q.files[LOG] = bytearray(f'{bad}\t200000\t{A_200}\n{bad + 300}\t300000\t{D_300}\n'.encode())
q.files['a:\\set-clock.txt'] = bytearray(b'2026-12-14 09:30\n')
# A playlist the user made with the same name as an auto-playlist is never touched.
q.db.execute("INSERT INTO PLAYLIST_TABLE VALUES (1,'data\\playlist\\Most played.m3u'||char(0),'Most played.m3u'||char(0),'M'||char(0),0)")
q.db.execute(f'CREATE TABLE m3u_1({COLS})'); q.db.execute(f"INSERT INTO m3u_1 SELECT * FROM MEDIA_TABLE WHERE name='Intro'||char(0)")
q.mtimes = {'/mnt/sd_0/Music/Artists/Slowdive/Souvlaki/01 Alison.flac': 1000, '/mnt/sd_0/Music/Artists/Ikkimel/Fotze/03 Keta.flac': 3000,
            '/mnt/sd_0/Music/Artists/Slowdive/Souvlaki/10 Dagger.flac': 1001}
e.call('stats_scan', 0xD0D0)
assert q.db.execute('SELECT path, added FROM CASSETTE_ADDED ORDER BY added').fetchall() == \
    [(A_200, 1000), (B_600, 1001), (D_300, 3000), (C_20, bad + 600)]
print('PASS scan: file dates recorded for Recently added (now, if a file has no date)')

e.call('stats_refresh')
now = T(2026, 12, 14, 9, 30)
assert q.clock_sets == [now] and q.rtc == [(0, 30, 9, 14, 11, 126, 1, 0, 0)], (q.clock_sets, q.rtc)
assert 'a:\\set-clock.txt' not in q.files
done = q.files['a:\\set-clock-done.txt'].decode()
assert done.startswith('Clock set to 2026-12-14 09:30:00 (it was 2014-12-11 03:10:00).\nSaved in the player') , done
rows = q.db.execute('SELECT ts, clock_ok, name, sent FROM CASSETTE_LISTEN ORDER BY ts').fetchall()
assert rows == [(now - 600, 1, 'Alison', 1), (now - 300, 1, 'Keta', 1)], rows
print('PASS clock: set-clock.txt sets the clock and the RTC (Monday 2026-12-14 09:30); listens from before')
print('     the clock was set move by the same correction; set-clock-done.txt reports it')
scrob = q.files['a:\\.scrobbler.log'].decode().splitlines()
assert scrob == ['#AUDIOSCROBBLER/1.1', '#TZ/UNKNOWN', '#CLIENT/HIFI WALKER H2 Cassette R17',
                 f'Slowdive\tSouvlaki\tAlison\t1\t200\tL\t{now - 600}\t', f'Ikkimel\tFotze\tKeta\t3\t300\tL\t{now - 300}\t'], scrob
report = q.files['a:\\Listening stats.txt'].decode()
assert '== December 2026 (2 listens) ==' in report and '  1. Keta - Ikkimel (1)' in report, report
print('PASS exports: .scrobbler.log (with header) and Listening stats.txt')
assert q.playlist('Top songs - December 2026') == [D_300, A_200]
assert q.playlist('Most played') == [C_20], q.playlist('Most played')       # the user's own list: unchanged
assert q.playlist('Never played') == [C_20, B_600], q.playlist('Never played')
assert q.playlist('Recently added') == [C_20, D_300, A_200, B_600], q.playlist('Recently added')   # Intro: no file date, so 'now'
print('PASS auto-playlists: created natively and filled; a playlist of the same name made by the user is left alone')

# Nothing new: no statistics run, nothing written.
before = {k: bytes(v) for k, v in q.files.items()}; q.exec_log.clear(); q.calls.clear()
e.call('stats_refresh')
assert not any('c_scrob' in x for x in q.exec_log) and {k: bytes(v) for k, v in q.files.items()} == before and not q.calls
print('PASS refresh: does nothing when there are no new listens')

# New listens: only those are imported and appended to the Last.fm log (no second header).
e.time = now + 3600
q.files[LOG] += f'{now + 100}\t600000\t{B_600}\n{now + 200}\t200000\t{A_200}\n'.encode() + b'99'   # last line incomplete
np_id = q.db.execute("SELECT id FROM PLAYLIST_TABLE WHERE path='data\\playlist\\Never played.m3u'||char(0)").fetchone()[0]
np_rows = q.db.execute(f'SELECT rowid FROM m3u_{np_id} ORDER BY rowid').fetchall()
q.prep_log.clear(); q.exec_log.clear()
e.call('stats_refresh')
# R15.2: Dagger left "Never played": that one row is deleted, nothing rewritten; Recently added isn't rebuilt.
assert q.db.execute(f'SELECT rowid FROM m3u_{np_id} ORDER BY rowid').fetchall() == np_rows[:1], np_rows
assert any(x.startswith(f'DELETE FROM main.m3u_{np_id} WHERE path NOT IN') for x in q.prep_log)
assert not any(x.startswith(f'DELETE FROM main.m3u_{np_id}') for x in q.exec_log)
assert not any(x.startswith(f'INSERT INTO main.m3u_{np_id} ') for x in q.prep_log)
assert q.playlist('Recently added') == [C_20, D_300, A_200, B_600]
assert q.db.execute('SELECT COUNT(*) FROM CASSETTE_LISTEN').fetchone() == (4,)
scrob2 = q.files['a:\\.scrobbler.log'].decode().splitlines()
assert scrob2[:5] == scrob and len(scrob2) == 7 and scrob2[5].startswith('Slowdive\tSouvlaki\tDagger\t10\t600\tL\t')
assert q.playlist('Never played') == [C_20]
assert q.playlist('Top songs - December 2026') == [A_200, B_600, D_300], q.playlist('Top songs - December 2026')
q.files[LOG] += b'00\t200000\t' + A_200.encode() + b'\n'                     # the rest of that line arrives
e.call('stats_refresh')
assert q.db.execute('SELECT ts FROM CASSETTE_LISTEN ORDER BY rowid DESC LIMIT 1').fetchone() == (9900,)
print('PASS refresh: imports only new complete lines; appends to the Last.fm log; playlists follow (a song that\n'
      '     leaves "Never played" is deleted from it; the list is not rewritten)')

# Card missing: the Last.fm lines are kept and written next time.
q.card_missing = True
q.files[LOG] += f'{now + 400}\t300000\t{D_300}\n'.encode(); e.call('stats_refresh')
assert q.db.execute('SELECT COUNT(*) FROM CASSETTE_LISTEN WHERE sent=0').fetchone() == (1,)
q.card_missing = False; q.files['a:\\.scrobbler.log'] = bytearray(); e.call('stats_refresh')
assert q.files['a:\\.scrobbler.log'].decode().endswith(f'Ikkimel\tFotze\tKeta\t3\t300\tL\t{now + 400}\t\n')
print('PASS card missing: Last.fm lines are kept until the card is back')

# Bad set-clock.txt: nothing changes, the reason is reported.
q.files['a:\\set-clock.txt'] = bytearray(b'tomorrow\n'); q.mtimes = {}; sets = len(q.clock_sets); e.call('stats_refresh')
assert len(q.clock_sets) == sets and q.files['a:\\set-clock-done.txt'].startswith(b'set-clock.txt was not used')
print('PASS clock: a set-clock.txt without a usable date changes nothing and says why')

# A scan never overlaps a refresh.
e.u.mem_write(e.addon['stats_scan_active'], b'\x01')
q.files[LOG] += f'{now + 500}\t300000\t{D_300}\n'.encode(); n0 = q.db.execute('SELECT COUNT(*) FROM CASSETTE_LISTEN').fetchone()
e.call('stats_refresh'); assert q.db.execute('SELECT COUNT(*) FROM CASSETTE_LISTEN').fetchone() == n0
print('PASS refresh: skipped while a library scan is running')

# ---------------------------------------------------------------- the patched native loop
# Run the player's own message thread (lg_music_playing_running) with the patch: no message
# waiting, so each iteration calls lg_delay(10) through listen_delay; the stop flag ends it.
r = Player(); e = r.e; e.allow(0x432760, 0x432a40)   # only lg_music_playing_running itself runs natively
GMP = 0x7827f0
e.w32(GMP + 0x10, 0)
seen = []
e.stub('lg_lock_mutex', lambda e: 0); e.stub('lg_unlock_mutex', lambda e: 0)
e.stub('lg_messager_receive', lambda e: 1)                     # nothing in the queue
def delay(e):
    seen.append(e.arg(0))
    if len(seen) == 120: e.w32(GMP + 0x10, 1)                   # player shutting down
    return 0
e.stub(0x48a100, delay); e.stub('lg_end_thread', lambda e: 0)
r.play_track(A_200, 200_000)
e.call('lg_music_playing_running', 0)
assert seen == [10] * 120, seen[:5]
assert e.r32(e.addon['ls_cnt']) == 120 % 50 and r.files.get(LOG) is None
assert ''.join(chr(c) for c in struct.unpack('<6H', e.u.mem_read(e.addon['ls_path'], 12))) == A_200[:6]
print('PASS player loop: the patched lg_music_playing_running still calls lg_delay(10) every iteration (through')
print('     listen_delay, which sampled the playing track twice in 120 iterations) and still exits on its stop flag')
