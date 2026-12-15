"""R19.1 in the emulator: the song menu inside a playlist (lg_activity_m3ulist), and the main menu icons
(those are in test_menu.py).

Runs for real, with the R19.1 patches: the song list's key listener (0x43c1a0) behind the addon's,
the song list's own menu choice handler (0x43ba60, for Delete), the add-to-playlist screen's key
listener (0x43ee60) and the new-playlist screen's (0x4438c0) behind the addon's, and the
add-to-playlist dialogs' done handler (0x442360).
Modelled: the list objects, context (as lg_context_update/lg_context_get see it), the activity
manager (lg_start_activity2 records), the dialogs, and the string library calls.

Checks:
 - M (short press) on a song: Add to queue / Add to playlist (the library menu's text) / Delete;
   the stock Play / Add to favourites / Remove from favourites are gone. An empty playlist keeps the
   stock "nothing here" message.
 - a long press on OK adds the song to the queue, once per press (as in the library lists); holding M
   keeps its stock action; Back and OK (short) keep theirs.
 - Add to queue queues the song; Delete is the stock delete (asks first); Add to playlist opens the
   stock add-to-playlist screen with the song, its row and the way back in context.
 - after adding (the dialogs' done handler), on Back, and on Back from the new-playlist screen, the
   song list comes back on the same row,
   with the "from" label of the playlist list; returns to the library and the explorer are unchanged.
"""
import struct
from emu import Emu

e = Emu()
REC = 0x964
P = 0x7827f0
for lo, hi in [(0x43c1a0, 0x43c3e0), (0x43ba60, 0x43bca0), (0x43ee60, 0x43f280), (0x442360, 0x442460),
               (0x4438c0, 0x443d20)]:
    e.allow(lo, hi)

S_M3ULIST, S_M3UFILE, S_OPERATE = 0x6af350, 0x6afbcc, 0x6afd68
S_CATEGORY, S_EXPLORER, S_LAUNCHER = 0x6af2d4, 0x6af338, 0x6aef64
for a, s in [(S_M3ULIST, 'lg_activity_m3ulist'), (S_M3UFILE, 'lg_activity_m3ufile'),
             (S_OPERATE, 'lg_activity_m3ufile_operate'), (S_CATEGORY, 'lg_activity_category'),
             (S_EXPLORER, 'lg_activity_explorer'), (S_LAUNCHER, 'lg_activity_launcher')]:
    assert e.cstr(a) == s, (hex(a), e.cstr(a))

def ws(a): return e.wstr(a)
def record(path, kind=0):
    r = e.alloc(REC); e.put_wstr(r + 4, path); e.w32(r + 0x418, kind); return r

# library calls
e.stub(0x746790, lambda e: len(e.cstr(e.arg(0))))                                           # strlen
e.stub(0x746bb0, lambda e: 0 if e.cstr(e.arg(0)) == e.cstr(e.arg(1)) else 1)                # strcmp
e.stub(0x746770, lambda e: e.u.mem_write(e.arg(0), bytes(e.u.mem_read(e.arg(1), e.arg(2)))) or e.arg(0))  # memcpy
e.stub(0x48a2c0, lambda e: 0); e.stub(0x48aa60, lambda e: 0)                                 # log
ctx = {}
e.stub(0x421120, lambda e: ctx.__setitem__(e.arg(0), e.arg(1)) or 0)                        # lg_context_update
e.stub(0x4215a0, lambda e: ctx.get(e.arg(0), 0))                                             # lg_context_get
started = []
e.stub(0x45e0e0, lambda e: started.append((e.cstr(e.arg(0)), e.cstr(e.arg(1)))) or 0)      # lg_start_activity2
INI = {('playlist.ini', 'add_playlist'): 'Add to List'}
ini_text = e.alloc(0x400)
def ini(e):
    t = INI.get((e.cstr(e.arg(0)), e.cstr(e.arg(1))), '')
    e.put_wstr(e.arg(2), t); return 0
e.stub(0x44f3e0, ini)                                                                        # lg_get_text_from_ini
locks = []
e.w32(P + 0x44, e.fake(lambda e: locks.append('lock') or 0))
e.w32(P + 0x48, e.fake(lambda e: locks.append('unlock') or 0))
messages = []
def create(e):
    o = e.alloc(0x100); st = {}
    e.w32(o + 0x6c, e.fake(lambda e: st.update(init=e.arg(1)) or 0))
    e.w32(o + 0x58, e.fake(lambda e: st.update(parent=e.arg(1)) or 0))
    e.w32(o + 0x70, e.fake(lambda e: 0)); e.w32(o + 0x68, e.fake(lambda e: 0))
    e.w32(o + 0x64, e.fake(lambda e: st.update(text=ws(e.arg(1))) or 0))
    messages.append((o, st)); return o
e.stub(0x45ed20, create); e.stub(0x45ee00, lambda e: 0); e.stub(0x47e2c0, lambda e: 0)
def message():
    o, st = messages[-1]; e.call(st['init'], o); return st['text']

# ---------------------------------------------------------------- the playlist's song list on screen
PL = 'a:\\Music\\Slowdive\\Souvlaki\\'
songs = [record(PL + f'{i + 1:02} {t}.flac') for i, t in enumerate(['Alison', 'Machine Gun', '40 Days', 'Sing'])]
songs.append(record('http://radio.example/stream', 3))                     # not a file
act = e.alloc(0x400); lst = e.alloc(0x100); data = e.alloc(0x40); view = e.alloc(0x40)
sel = {'i': 0}
e.w32(act + 0x100, lst); e.w32(act + 0x104, data)
e.w32(lst + 0x9c, e.fake(lambda e: sel['i']))
e.w32(lst + 0xc0, len(songs))
e.w32(data + 0x2c, e.fake(lambda e: songs[e.arg(1)] if e.arg(1) < len(songs) else 0))
on_screen = {'act': act}
e.stub(0x47d100, lambda e: on_screen['act'])                                                 # lg_view_get_data
menu = e.alloc(0x28c)                                                                         # as on_create builds it
e.w32(menu, 4)
for i, t in enumerate(['Play', 'Add to Favorites', 'Remove From Favorites', 'Delete']):
    e.put_wstr(menu + 4 + 0x80 * i, t)
e.w32(menu + 0x284, act); e.w32(menu + 0x288, 0x43ba60); e.w32(act + 0xfc, menu)
dialogs, played, back, long_m, nothing, ok_cancel = [], [], [], [], [], []
e.stub(0x4821a0, lambda e: dialogs.append((e.arg(0), e.arg(1), e.arg(2))) or 0)            # lg_common_dialog_create
e.stub(0x43b920, lambda e: played.append(sel['i']) or 1)                                     # play the row
e.stub(0x43aa00, lambda e: back.append(e.arg(0)) or 0)                                       # Back
e.stub(0x43bca0, lambda e: long_m.append(e.arg(0)) or 0)                                     # hold M
e.stub(0x442460, lambda e: nothing.append(e.arg(1)) or 0)                                    # lg_m3ulist_dialog_create
e.stub(0x482c40, lambda e: ok_cancel.append((e.arg(0), e.arg(1), e.arg(2))) or 0)          # lg_dialog_ok_cancel_create

def key(kind, code):
    ev = e.alloc(16); e.w32(ev + 4, kind); e.w32(ev + 8, code)
    return e.call('sm_key', view, ev)              # the listener on_create registers (stock 0x43c1a0 behind it)

# M (short press): the new menu
sel['i'] = 1
assert key(2, 0x800) == 1 and dialogs == [(act, menu, 0)]
texts = [ws(menu + 4 + 0x80 * i) for i in range(e.r32(menu))]
assert texts == ['Add to queue', 'Add to List', 'Delete'], texts
assert e.r32(menu + 0x288) == e.addon['sm_choice'] and e.r32(menu + 0x284) == act
assert key(2, 0x800) == 1 and len(dialogs) == 2 and [ws(menu + 4 + 0x80 * i) for i in range(3)] == texts   # again: same
print('PASS M menu: Add to queue / Add to playlist ("Add to List", the library menu\'s own text) / Delete; '
      'Play and the favourites entries are gone')

# the choices
assert e.call('sm_choice', act, 0) == 0 and message() == 'Added to queue (1)'
assert ws(e.addon['q_recs'] + 4).endswith('02 Machine Gun.flac') and locks == ['lock', 'unlock']
assert e.call('sm_choice', act, 2) == 0 and ok_cancel == [(act, 0, 0x43c040)]               # stock Delete: asks first
assert started == []
sel['i'] = 2
ctx[1] = e.alloc(0x40); e.put_wstr(ctx[1], 'playlist')
e.call('sm_choice', act, 1)
assert ctx[0x1b] == songs[2] and ctx[0x19] == 2 and ctx[0x1a] == ctx[1] and ctx[5] == 0 and ctx[0x18] == S_M3ULIST
assert started == [('lg_activity_m3ulist', 'lg_activity_m3ufile_operate')]
sel['i'] = 4; started.clear(); ctx.pop(0x18)
e.call('sm_choice', act, 1); assert started == [] and 0x18 not in ctx                      # a stream: not a file
print('PASS choices: Add to queue queues the song; Delete is the stock delete (asks first); Add to playlist '
      'opens the stock add-to-playlist screen with the song, its row and the way back')

# long press on OK: the song is queued, once per press (as in the library lists)
sel['i'] = 0; dialogs.clear(); before = len(messages)
assert key(1, 0x10) == 0                                         # key down: stock ignores it
assert key(3, 0x10) == 1 and message() == 'Added to queue (2)' and dialogs == []
assert ws(e.addon['q_recs'] + REC + 4).endswith('01 Alison.flac')
assert key(4, 0x10) == 1 and key(4, 0x10) == 1 and len(messages) == before + 1      # repeats of the same press
sel['i'] = 3
assert key(1, 0x10) == 0 and key(3, 0x10) == 1 and message() == 'Added to queue (3)'   # the next press
assert played == [] and dialogs == []
sel['i'] = 0
# other keys keep their stock actions
assert key(2, 0x10) == 1 and played == [0]                       # OK: play
assert key(3, 0x800) == 1 and long_m == [act]                    # hold M: stock
assert key(2, 0x20) == 1 and back == [act]                       # Back: stock
# an empty playlist: M shows the stock message, a long press nothing
e.w32(lst + 0xc0, 0); dialogs.clear()
assert key(2, 0x800) == 1 and nothing == [1] and dialogs == []
n = len(messages)
assert key(1, 0x10) == 0 and key(3, 0x10) == 1 and dialogs == [] and len(messages) == n
e.w32(lst + 0xc0, len(songs))
print('PASS long press on OK adds the song to the queue (once per press); OK, Back and holding M are '
      'unchanged; an empty playlist keeps the stock message')

# ---------------------------------------------------------------- coming back
op = e.alloc(0x400); op_lst = e.alloc(0x100)
e.w32(op + 0xfc, op_lst); e.w32(op_lst + 0x9c, e.fake(lambda e: 0))
on_screen['act'] = op
def op_key(kind, code):
    ev = e.alloc(16); e.w32(ev + 4, kind); e.w32(ev + 8, code)
    return e.call('sm_op_key', view, ev)           # registered listener (stock 0x43ee60 behind it)
def trip(back_to):
    ctx.clear(); ctx[1] = e.alloc(0x40); e.put_wstr(ctx[1], 'playlist'); ctx[0x19] = 3; ctx[0x1a] = ctx[1]
    ctx[0x18] = back_to; started.clear()
# Back from the add-to-playlist screen
trip(S_M3ULIST); e.w32(op + 0x48, S_M3ULIST)
assert op_key(2, 0x20) == 1
assert started == [('lg_activity_m3ufile', 'lg_activity_m3ulist')] and ctx[5] == 3 and ctx[6] == 0 and ctx[1] == ctx[0x1a]
# (the song list's Back branches on that label: from lg_activity_m3ufile it returns to the playlist list)
trip(S_M3ULIST); e.w32(op + 0x48, 0x6afe88)                        # opened again from the name entry screen
assert e.cstr(0x6afe88).startswith('lg_activity_m3ufile_type')
assert op_key(2, 0x20) == 1 and started == [('lg_activity_m3ufile', 'lg_activity_m3ulist')]
# the stock returns are unchanged
trip(S_CATEGORY); e.w32(op + 0x48, S_CATEGORY)
assert op_key(2, 0x20) == 1 and started == [('lg_activity_m3ufile_operate', 'lg_activity_category')] and ctx[5] == 3
trip(S_EXPLORER); e.w32(op + 0x48, S_EXPLORER)
assert op_key(2, 0x20) == 1 and started == [('lg_activity_m3ufile_operate', 'lg_activity_explorer')]
trip(S_M3ULIST); assert op_key(2, 0x2) == 0 and started == []     # other keys: stock

# Back on the new-playlist screen (the add screen's first row): to the song list, as for the library
def type_key(kind, code):
    ev = e.alloc(16); e.w32(ev + 4, kind); e.w32(ev + 8, code)
    return e.call('sm_type_key', view, ev)          # registered listener (stock 0x4438c0 behind it)
e.w32(op + 0x48, S_OPERATE)
trip(S_M3ULIST); assert type_key(2, 0x20) == 1 and started == [('lg_activity_m3ufile', 'lg_activity_m3ulist')] and ctx[5] == 3
trip(S_CATEGORY); assert type_key(2, 0x20) == 1 and started == [('lg_activity_m3ufile_operate', 'lg_activity_category')] and ctx[5] == 3
trip(S_M3ULIST); assert type_key(2, 0x2) == 0 and started == []

# after adding: the dialogs' done handler
dlg = e.alloc(0x40); e.w32(dlg + 0x20, op); e.w32(op + 0x4c, S_OPERATE)
trip(S_M3ULIST); e.call(0x442360, dlg)
assert started == [('lg_activity_m3ufile', 'lg_activity_m3ulist')] and ctx[5] == 3 and ctx[1] == ctx[0x1a]
trip(S_CATEGORY); e.call(0x442360, dlg)
assert started == [('lg_activity_m3ufile_operate', 'lg_activity_category')]
print('PASS coming back: after adding, on Back, and on Back from the new-playlist screen the song list returns '
      'on the same row, as if opened from the playlist list; returns to the library and the explorer are unchanged')

# patch sites
pl = open('../build/hiby_player', 'rb').read()
w = lambda va: struct.unpack_from('<I', pl, va - 0x400000)[0]
jal = lambda name: 0x0c000000 | ((e.addon[name] >> 2) & 0x3ffffff)
assert w(0x43c308) == jal('sm_menu_open') and w(0x43c30c) == 0x3021            # delay slot: a2 = 0
assert w(0x442404) == jal('sm_done_start') and w(0x442408) == 0x02202821      # delay slot: a1 = s1
for hi, lo, name in [(0x43ca6c, 0x43ca78, 'sm_key'), (0x43f9dc, 0x43f9ec, 'sm_op_key'),
                     (0x444844, 0x444854, 'sm_type_key')]:
    a = e.addon[name]
    assert w(hi) == 0x3c050000 | ((a + 0x8000) >> 16) and w(lo) == 0x24a50000 | (a & 0xffff), name
print('PASS patch sites: 0x43c308 (M menu), 0x43ca6c/0x43ca78 (song list keys), 0x43f9dc/0x43f9ec '
      '(add-to-playlist screen keys), 0x444844/0x444854 (new-playlist screen keys), 0x442404 (after adding)')
