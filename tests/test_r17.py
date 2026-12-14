"""R17 in the emulator: the play queue.

The player's own code runs for real with the R17 patches:
  - lg_activity_category's key handler (0x4572e0): long press and the M menu,
  - lg_music_player_next (0x432580) and lg_music_player_prev (0x4323a0), with the player's own
    next-position code (0x42f440), track lookup (0x4316e0) and position opening (0x4321a0).
Modelled: the list objects (row records, count), the player's lock, opening a track (0x431d00 records
the path), context updates, the menu and message dialogs, and the wide-string library calls."""
import struct
from emu import Emu

e = Emu()
P = 0x7827f0                      # global_music_player
REC = 0x964
for lo, hi in [(0x4572e0, 0x457540), (0x432580, 0x432760), (0x4323a0, 0x432580), (0x42f440, 0x42fac0),
               (0x4316c0, 0x431800), (0x4321a0, 0x4323a0)]:
    e.allow(lo, hi)

def ws(a): return e.wstr(a)
def record(path, name=None):
    r = e.alloc(REC); e.put_wstr(r + 4, path); e.put_wstr(r + 0x20c, name or path.split('\\')[-1]); return r

# wide-string and memory library calls used by the native code
def wcscmp(e):
    a, b = ws(e.arg(0)), ws(e.arg(1)); return 0 if a == b else (1 if a > b else -1)
e.stub(0x41bca0, wcscmp)
e.stub(0x41bf00, lambda e: e.arg(0) if ws(e.arg(1)) in ws(e.arg(0)) else 0)               # wcsstr
e.stub(0x41bba0, lambda e: e.put_wstr(e.arg(0), ws(e.arg(1))[:e.arg(2) - 1]) or e.arg(0))   # wcsncpy
e.stub(0x746590, lambda e: e.u.mem_write(e.arg(0), bytes([e.arg(1) & 255]) * e.arg(2)) or e.arg(0))  # memset
e.stub(0x746770, lambda e: e.u.mem_write(e.arg(0), bytes(e.u.mem_read(e.arg(1), e.arg(2)))) or e.arg(0))  # memcpy
e.stub(0x48a2c0, lambda e: 0); e.stub(0x48aa60, lambda e: 0)                                 # log
ctx = {}
e.stub(0x421120, lambda e: ctx.__setitem__(e.arg(0), e.arg(1)) or 0)                        # lg_context_update
e.stub(0x431c40, lambda e: 0)                                                                # history record
e.stub(0x421b20, lambda e: 0)                                                                # lg_context_push_index
e.stub(0x430c60, lambda e: 0)                                                                # status
e.stub(0x42df60, lambda e: 0)                                                                # source is an album? (no)
opened = []
e.stub(0x431d00, lambda e: opened.append(ws(e.arg(1) + 4)) or 0)                           # open the record
locks = []
e.w32(P + 0x44, e.fake(lambda e: locks.append('lock') or 0))
e.w32(P + 0x48, e.fake(lambda e: locks.append('unlock') or 0))

# ---------------------------------------------------------------- the library list on screen
LIB = 'a:\\Music\\Artists\\'
shown = [record(LIB + f'Slowdive\\Souvlaki\\{i + 1:02} {t}.flac', t) for i, t in
         enumerate(['Alison', 'Machine Gun', '40 Days', 'Sing', 'Here She Comes'])]
act = e.alloc(0x400); data = e.alloc(0x40); lst = e.alloc(0x100); view = e.alloc(0x40)
sel = {'i': 0}
e.w32(act + 0x100, data); e.w32(act + 0xfc, lst)
e.w32(data + 0x2c, e.fake(lambda e: shown[e.arg(1)] if e.arg(1) < len(shown) else 0))
e.w32(lst + 0x9c, e.fake(lambda e: sel['i']))
e.stub(0x47d100, lambda e: act)                                                              # lg_view_get_data
menu = e.alloc(0x28c)
e.w32(menu, 3); e.put_wstr(menu + 4, 'Add to playlist'); e.put_wstr(menu + 0x84, 'Add to favorites')
e.put_wstr(menu + 0x104, 'Remove from favorites'); e.w32(menu + 0x284, act); e.w32(menu + 0x288, 0x456780)
e.w32(act + 0x184, menu)
fav_menu = e.alloc(0x28c); e.w32(fav_menu, 2); e.w32(fav_menu + 0x288, 0x456a40); e.w32(act + 0x188, fav_menu)
dialogs, fast, stock_choice = [], [], []
e.stub(0x4821a0, lambda e: dialogs.append(e.arg(1)) or 0)                                    # lg_common_dialog_create
e.stub(0x45a820, lambda e: fast.append(e.arg(0)) or 0)                                       # letter jump
e.stub(0x456780, lambda e: stock_choice.append((e.arg(0), e.arg(1))) or 0)                   # stock menu choice
messages = []
def create(e):
    o = e.alloc(0x100); st = {}
    e.w32(o + 0x6c, e.fake(lambda e: st.update(init=e.arg(1), key=e.arg(2)) or 0))
    e.w32(o + 0x58, e.fake(lambda e: st.update(parent=e.arg(1), w=e.arg(4), h=e.arg(5)) or 0))
    e.w32(o + 0x70, e.fake(lambda e: 0))
    e.w32(o + 0x68, e.fake(lambda e: 0))
    e.w32(o + 0x64, e.fake(lambda e: st.update(text=ws(e.arg(1))) or 0))
    messages.append((o, st)); return o
e.stub(0x45ed20, create); e.stub(0x45ee00, lambda e: 0)
timeouts = []; e.stub(0x47e2c0, lambda e: timeouts.append(e.arg(1)) or 0)

def message():
    o, st = messages[-1]
    assert e.cstr(0x6af840) == 'lg_dialog_msg' and st['parent'] == act and (st['w'], st['h']) == (0x140, 0x140)
    assert st['key'] == 0x45af60
    e.call(st['init'], o); return st['text']

def key(typ, code, kind):
    """A key event in lg_activity_category (kind 2 = short press, 3 = long press)."""
    e.w32(act + 0x18c, typ)
    ev = e.alloc(16); e.w32(ev + 4, kind); e.w32(ev + 8, code)
    return e.call(0x4572e0, view, ev)

def queued(): return [ws(e.addon['q_recs'] + REC * ((e.r32(e.addon['q_head']) + i) % 50) + 4).split('\\')[-1]
                      for i in range(e.r32(e.addon['q_n']))]

# long press on a song (album song list, type 4): queued, message, the press is used up
sel['i'] = 3
assert key(4, 0x10, 3) == 1
assert queued() == ['04 Sing.flac'] and message() == 'Added to queue (1)' and timeouts[-1] == 2000
assert e.r32(act + 0x190) == 1 and fast == []
assert key(4, 0x10, 4) == 1 and queued() == ['04 Sing.flac']      # repeats of the same press: nothing
e.w32(act + 0x190, 0)
# holding M in a song list also queues; in the All songs list it keeps the letter jump
sel['i'] = 0
assert key(8, 0x800, 3) == 1 and queued() == ['04 Sing.flac', '01 Alison.flac'] and message() == 'Added to queue (2)'
e.w32(act + 0x190, 0)
assert key(2, 0x800, 3) == 1 and fast == [act] and len(queued()) == 2
e.w32(act + 0x190, 0)
assert key(7, 0x800, 3) == 1 and fast == [act, act]                # Artist list: letter jump as before
e.w32(act + 0x190, 0)
assert key(7, 0x10, 3) == 1 and len(queued()) == 2                  # an artist row isn't a song
e.w32(act + 0x190, 0)
assert key(9, 0x10, 3) == 1 and len(queued()) == 2                  # nor an album row (R16 albums list)
e.w32(act + 0x190, 0)
print('PASS long press: a song is queued with a message ("Added to queue (n)"); holding M keeps the letter '
      'jump in the All songs, Album, Genre and Artist lists; artist/album rows are not queued')

# M (short press) on a song: the menu is Add to queue / Add to playlist
sel['i'] = 1
assert key(4, 0x800, 2) == 1 and dialogs == [menu]
assert e.r32(menu) == 2 and ws(menu + 4) == 'Add to queue' and ws(menu + 0x84) == 'Add to playlist'
assert e.r32(menu + 0x288) == e.addon['q_menu_choice'] and e.r32(menu + 0x284) == act
assert key(4, 0x800, 2) == 1 and ws(menu + 0x84) == 'Add to playlist'            # opened again: unchanged
assert e.call('q_menu_choice', act, 0) == 0 and queued()[-1] == '02 Machine Gun.flac' and message() == 'Added to queue (3)'
e.call('q_menu_choice', act, 1); assert stock_choice == [(act, 0)]                # the player's Add to playlist
# the Favourites list keeps its own menu
assert key(0, 0x800, 2) == 1 and dialogs[-1] == fav_menu and e.r32(fav_menu) == 2 and e.r32(fav_menu + 0x288) == 0x456a40
assert locks.count('lock') == locks.count('unlock') == 3
print('PASS M menu: "Add to queue" / "Add to playlist" (the player\'s own text and handler); the Favourites '
      'list menu is unchanged')

# ---------------------------------------------------------------- playing
QUEUE = queued()                        # Sing, Alison, Machine Gun
ALBUM = [record(LIB + f'Ikkimel\\Fotze\\{i + 1:02} Track {i + 1}.flac') for i in range(5)]
plist = e.alloc(0x40)
e.w32(plist + 0x2c, e.fake(lambda e: ALBUM[e.arg(1)] if 0 <= e.arg(1) < len(ALBUM) else 0))
e.w32(plist + 0x30, e.fake(lambda e: len(ALBUM)))
e.w32(P + 0x28, plist)
e.put_wstr(P + 0x4e4, 'artist\\Ikkimel')
def state(): return e.r32(P + 0x2c)
def play(i):
    e.w32(P + 0x2c, i); e.put_wstr(P + 0x4c, ws(ALBUM[i] + 4))
def nxt(): e.call(0x432580, 0); return opened[-1].split('\\')[-1]
def prv(): e.call(0x4323a0, 0); return opened[-1].split('\\')[-1]

e.w32(P + 0x24, 2)                      # in order
play(1)
assert nxt() == '04 Sing.flac' and state() == 1                   # queued songs first, list position kept
assert nxt() == '01 Alison.flac' and state() == 1
assert ws(P + 0x4c).endswith('01 Alison.flac') and e.r32(plist + 0x2c) != e.addon['q_get']   # get method restored
assert prv() == '02 Track 2.flac' and state() == 1                 # previous: the song before the queue
assert nxt() == '02 Machine Gun.flac' and state() == 1             # the queue continues
assert nxt() == '03 Track 3.flac' and state() == 2                 # then the list, where it was
assert nxt() == '04 Track 4.flac' and state() == 3
assert prv() == '03 Track 3.flac' and state() == 2                 # previous outside the queue: as before
print('PASS playing in order: Sing, Alison, (previous: Track 2), Machine Gun, then Track 3, 4 -- the list '
      'position stays on Track 2 while queued songs play')

# repeat all at the end of the list, and adding while a queued song plays
e.w32(P + 0x24, 3); play(4)
sel['i'] = 4; key(6, 0x10, 3); e.w32(act + 0x190, 0); sel['i'] = 2; key(6, 0x10, 3); e.w32(act + 0x190, 0)
assert nxt() == '05 Here She Comes.flac' and state() == 4
sel['i'] = 0; key(6, 0x10, 3); e.w32(act + 0x190, 0)             # added while a queued song plays
assert nxt() == '03 40 Days.flac' and nxt() == '01 Alison.flac' and state() == 4
assert nxt() == '01 Track 1.flac' and state() == 0                 # repeat all wraps as before
# repeat one: the queue still plays first, then the same song again
e.w32(P + 0x24, 0); play(2); sel['i'] = 3; key(6, 0x10, 3); e.w32(act + 0x190, 0)
assert nxt() == '04 Sing.flac' and nxt() == '03 Track 3.flac' and state() == 2
assert e.r32(e.addon['q_n']) == 0
print('PASS repeat all / repeat one: queued songs first (also songs added while a queued one plays), then the '
      'player\'s own order')

# a full queue
e.w32(P + 0x24, 2)
for k in range(51):
    key(4, 0x10, 3); e.w32(act + 0x190, 0)
assert e.r32(e.addon['q_n']) == 50 and message() == 'Queue is full (50)'
print('PASS full queue: 50 songs, then "Queue is full (50)"')

# shuffle: the player's own shuffle state isn't touched while queued songs play
calls = []
e.stub(0x42f440, lambda e: calls.append(e.arg(1)) or 3)
e.w32(e.addon['q_n'], 1); e.w32(e.addon['q_head'], 0); e.w32(P + 0x24, 1); play(1)
before = bytes(e.u.mem_read(P + 0x4c8, 16))
assert nxt() != '' and calls == [] and state() == 1 and bytes(e.u.mem_read(P + 0x4c8, 16)) == before
nxt(); assert calls == [1]
print('PASS shuffle: while queued songs play the player\'s next-position code (and its shuffle order) is not '
      'used; afterwards it is')
