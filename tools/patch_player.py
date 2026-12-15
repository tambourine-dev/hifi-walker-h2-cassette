"""Patch the stock V2.3 hiby_player with the addon ELF.

usage: patch_player.py STOCK ADDON.elf OUT [--release r11|r13] [--json patches.json]

Every patched word is checked against its expected stock value before writing,
so a wrong base binary or a stale address aborts the build instead of producing
a broken image.
"""
import argparse, io, json, struct
from pathlib import Path
from elftools.elf.elffile import ELFFile

ADDON_BASE = 0x900000


class Patcher:
    def __init__(self, stock: bytes, addon_path: str):
        self.src = stock
        self.dst = bytearray(stock)
        self.native = ELFFile(io.BytesIO(stock))
        self.log = []
        e = ELFFile(open(addon_path, 'rb'))
        self.sym = {s.name: s['st_value'] for s in e.get_section_by_name('.symtab').iter_symbols() if s.name}
        loads = [s for s in e.iter_segments() if s['p_type'] == 'PT_LOAD']
        size = max(s['p_vaddr'] + s['p_memsz'] for s in loads) - ADDON_BASE
        self.addon = bytearray(size)
        for s in loads:
            o = s['p_vaddr'] - ADDON_BASE
            self.addon[o:o + s['p_filesz']] = s.data()
        assert self.sym['cassette_tick'] == ADDON_BASE, 'timer entry must be first'

    def off(self, va):
        seg = next(s for s in self.native.iter_segments()
                   if s['p_type'] == 'PT_LOAD' and s['p_vaddr'] <= va < s['p_vaddr'] + s['p_filesz'])
        return seg['p_offset'] + va - seg['p_vaddr']

    def word(self, va, new, expected):
        o = self.off(va)
        old = struct.unpack_from('<I', self.src, o)[0]
        assert old == expected, (hex(va), hex(old), hex(expected))
        assert hex(va) not in {e[0] for e in self.log}, f'{va:#x} patched twice'   # two features on one site
        struct.pack_into('<I', self.dst, o, new)
        self.log.append([hex(va), hex(old), hex(new)])

    def jal(self, name):
        return 0x0c000000 | (self.sym[name] >> 2)

    def callback(self, hi, lo, reg, name, oldhi, oldlo):
        """Replace a GOT-relative `lw reg,..(gp); addiu reg,reg,lo` pair with `lui/addiu` of an addon symbol."""
        a = self.sym[name]
        self.word(hi, 0x3c000000 | (reg << 16) | (((a + 0x8000) >> 16) & 0xffff), oldhi)
        self.word(lo, 0x24000000 | (reg << 21) | (reg << 16) | (a & 0xffff), oldlo)

    def beq_target(self, va, target):
        o = va - 0x400000
        old = struct.unpack_from('<I', self.src, o)[0]
        assert old >> 16 == 0x1040
        new = old & 0xffff0000 | (((target - va - 4) // 4) & 0xffff)
        struct.pack_into('<I', self.dst, o, new)
        self.log.append([hex(va), hex(old), hex(new)])

    def finish(self):
        dst = self.dst
        # Playback-plane timer callback = addon entry (lw a2,..(gp) -> lui a2,0x90).
        assert struct.unpack_from('<I', self.src, 0x37384)[0] == 0x8f86869c
        struct.pack_into('<I', dst, 0x37384, 0x3c060090)
        # Insert the addon PT_LOAD before PT_DYNAMIC so LOADs stay sorted by vaddr,
        # reusing the stock binary's trailing PT_NULL slot.
        heads = [bytes(dst[52 + i * 32:84 + i * 32]) for i in range(11)]
        assert struct.unpack_from('<I', heads[-1])[0] == 0
        pos = (len(dst) + 65535) // 65536 * 65536
        dst.extend(b'\0' * (pos - len(dst)))
        dst.extend(self.addon)
        new = struct.pack('<8I', 1, pos, ADDON_BASE, ADDON_BASE, len(self.addon), len(self.addon), 7, 65536)
        heads = heads[:5] + [new] + heads[5:-1]
        for i, h in enumerate(heads):
            dst[52 + i * 32:84 + i * 32] = h
        return bytes(dst)


def r11_patches(p: Patcher):
    # Screen-off button handling (branch retargets).
    for a, t in [(0x4bf71c, 0x4bf854), (0x4bfb00, 0x4bf9ec), (0x4bfd3c, 0x4bfe5c)]:
        p.beq_target(a, t)
    p.word(0x4b23a0, 0x24640002, 0x00602021)                 # rows n + 2: Cassette animation, R18.2 Album years
    p.word(0x4b2878, p.jal('cassette_settings_model'), 0x0411fe29)
    p.callback(0x4b2540, 0x4b2544, 3, 'cassette_settings_row', 0x8f839308, 0x2463f060)
    p.callback(0x4b27b0, 0x4b27bc, 5, 'cassette_settings_key', 0x8f859308, 0x24a51440)
    p.word(0x457afc, p.jal('cassette_recent_text'), 0x0411ff40)
    p.word(0x457be4, p.jal('cassette_recent_text'), 0x0411ff06)
    for a, old in [(0x42b06c, 0x04112d14), (0x436950, 0x0411fedb)]:
        p.word(a, p.jal('cassette_plane_destroy'), old)
    p.word(0x77da88, p.sym['cassette_plane_destroy'], 0x4364c0)
    p.word(0x4326ec, p.jal('cassette_next_end'), 0x0411fad4)


def r13_menu(p: Patcher):
    # Launcher class ctor (0x444ba0) stores on_create/on_destroy into +0xe0/+0xe4.
    p.callback(0x444bac, 0x444bb0, 2, 'menu_on_create', 0x8f82871c, 0x244251e0)
    p.callback(0x444bb8, 0x444bbc, 2, 'menu_on_destroy', 0x8f82871c, 0x24424c60)
    # Key handler and wheel handler call the static redraw 0x444d80 with a0 = activity.
    p.word(0x444ef8, p.jal('menu_redraw'), 0x0411ffa1)
    p.word(0x445b50, p.jal('menu_redraw'), 0x0411fc8b)


def r13_patches(p: Patcher):
    for hook in R13_HOOKS:
        hook(p)


def r13_playlists(p: Patcher):
    # Scan worker 0x4c1220: `jalr lg_music_update` -> scan, then import SD playlists.
    p.word(0x4c12a0, p.jal('cassette_music_update'), 0x0320f809)
    # lg_m3ufile_create3_v2: `jalr lg_get_record_count_in_table(0xf)` -> MAX(id) (id = result + 1).
    p.word(0x43a20c, p.jal('playlist_max_id'), 0x0320f809)


def r14_unicode(p: Patcher):
    # Replace the BMP-only converters by surrogate-aware versions (addon/unicode.h):
    # entry `j addon_fn` + `nop`. All three are called with a normal ra, so the addon returns directly.
    for va, name, w0, w1 in [(0x47a840, 'cassette_unicode_to_utf8', 0x94830000, 0x1060002d),
                             (0x47b300, 'cassette_utf8_to_unicode', 0x3c1c0031, 0x279ca2c0),
                             (0x47b3c0, 'cassette_utf8_to_unicode2', 0x3c1c0031, 0x279ca200)]:
        p.word(va, 0x08000000 | ((p.sym[name] >> 2) & 0x3ffffff), w0)
        p.word(va + 4, 0, w1)


def r15_listen(p: Patcher):
    # Player message thread lg_music_playing_running: `jalr lg_delay` (a0 = 10 in the delay slot)
    # -> listen counting and resume for long files (addon/listen.h), which then calls lg_delay itself.
    p.word(0x432850, p.jal('listen_delay'), 0x0320f809)


def r16_artist(p: Patcher):
    # R16 (addon/artist.h): Artist -> the artist's albums with "All tracks" first.
    # 1. Tapping an artist (lg_activity_category type 7) sets list type L"all_album_in_an_artist"
    #    (0x6b1bc8) instead of L"an_artist" (0x6b0000-0xb20); fields 3 and 4 already hold the artist.
    p.word(0x45723c, 0x24a51bc8, 0x24a5f4e0)                 # addiu a1, a1, 0x1bc8
    # 2. Type 9 loader: lg_insert_into_music_db(9, ...) -> r16_albums_load (adds "All tracks").
    p.word(0x4560f0, p.jal('r16_albums_load'), 0x0320f809)
    # 3. Tap in type 9: r16_album_tap(activity, row, item, &saved_row), then the handler's own epilogue
    #    at 0x4571bc (restores ra/s0, returns 1).
    p.word(0x4571d0, p.jal('r16_album_tap'), 0x8f998750)     # was lw t9, in_extern_protocol
    p.word(0x4571d4, 0x27a7002c, 0x24d0020c)                 # addiu a3, sp, 0x2c   (delay slot)
    p.word(0x4571d8, 0x1000fff8, 0x0320f809)                 # b 0x4571bc
    p.word(0x4571dc, 0x00000000, 0x02002021)                 # nop
    # 4. Type 8 loader: lg_insert_into_music_db(5, ...) -> r16_artist_load (narrows to a tapped album).
    p.word(0x455ca8, p.jal('r16_artist_load'), 0x0320f809)
    # 5. Back from type 8 (an artist's songs): r16_back(8), then the back handler's epilogue at
    #    0x45641c (returns 1). Type 9's branch (0x4563c8) is untouched; type 4 is stock again (R16.1).
    p.word(0x4563b8, p.jal('r16_back'), 0x8f998314)
    p.word(0x4563bc, 0x24040008, 0x0320f809)                 # addiu a0, zero, 8   (delay slot)
    p.word(0x4563c0, 0x10000016, 0x24040004)                 # b 0x45641c
    p.word(0x4563c4, 0x00000000, 0x8fbc0010)                 # nop


def r17_queue(p: Patcher):
    # R17 (addon/queue.h): play queue.
    # 1. lg_activity_category key handler, long press (event type 3/4, first event): instead of
    #    `lw v1,8(s1); li v0,0x800; beq v1,v0,0x4574f0; nop` -> q_long_press(activity, event), then
    #    return 1 through 0x457380 (restores ra/s0/s1; s1 = 1 is set in the branch's delay slot 0x4573fc).
    p.word(0x4573ec, 0x02002021, 0x8e230008)                 # move a0, s0
    p.word(0x4573f0, p.jal('q_long_press'), 0x24020800)
    p.word(0x4573f4, 0x02202821, 0x1062003e)                 # move a1, s1   (delay slot)
    p.word(0x4573f8, 0x1000ffe1, 0x00000000)                 # b 0x457380
    # 2. Song menu (M): `jalr lg_common_dialog_create` -> q_menu_open (Add to queue / Add to playlist).
    p.word(0x4574dc, p.jal('q_menu_open'), 0x0320f809)
    # 3. lg_music_player_next: next list position and opening it.
    p.word(0x4325f8, p.jal('q_next_index'), 0x0411f391)     # was bal 0x42f440
    p.word(0x432728, p.jal('q_play_position'), 0x0411fe9d)  # was bal 0x4321a0
    # 4. lg_music_player_prev: previous list position.
    p.word(0x432418, p.jal('q_prev_index'), 0x0411f409)     # was bal 0x42f440


def r18_settings(p: Patcher):
    # R18.2: "Album years" is a Settings row added by cassette_settings_model (see r11_patches and
    # addon/settings.h); R18's System Settings sites are stock again.
    # R18.1 (addon/years.h): the library scan also stores the year tag. The four scan paths that insert
    # into MEDIA_TABLE copy the tags with `jal 0x500360` (a0 = meta, a1 = record in the delay slot).
    for a in (0x504e10, 0x50552c, 0x505d4c, 0x5064bc):
        p.word(a, p.jal('ay_scan_meta'), 0x0c1400d8)

def r19_lists(p: Patcher):
    # R19 (addon/autolists.h): Music Library row 3 -> "Automatic Playlists"; Playlist screen modes.
    # Music Library (lg_activity_music_category) on_create 0x459940:
    p.word(0x459a90, p.jal('ml_texts'), 0x0320f809)          # jalr lg_get_text_to_list (row labels)
    p.callback(0x459bf8, 0x459c04, 5, 'ml_key', 0x8f8588dc, 0x24a59e20)   # key listener 0x459e20
    p.word(0x459c28, p.jal('ml_title'), 0x0411ff25)          # bal 0x4598c0 (title)
    # Row count (0x459220): row builder and the OK check; row 3 shows "Item(s)" (unit_m3u_list).
    p.word(0x4597ec, p.jal('ml_count'), 0x0411fe8c)
    p.word(0x459ee0, p.jal('ml_count'), 0x0411fccf)
    p.word(0x4595c8, 0x24421d4c, 0x24421d5c)                 # addiu v0, v0, unit_m3u_list
    # Playlist screen (lg_activity_m3ufile) on_create 0x43e100:
    p.word(0x43e22c, p.jal('ap_load'), 0x0411fb9c)           # bal 0x43d0a0 (list loader), a0 = activity
    p.word(0x43e54c, p.jal('ap_screen_title'), 0x0411fecc)   # bal 0x43e080 (title)
    p.word(0x43e550, 0x02002021, 0x00000000)                 # move a0, s0   (delay slot)
    p.callback(0x43e504, 0x43e510, 5, 'ap_key', 0x8f85871c, 0x24a5e760)   # key listener 0x43e760
    # lg_search_m3ufile(L"data\\playlist\\", list) where playlists are listed to the user: the Playlist
    # screen's loader (0x43d0a0, also add mode), the "Add to playlist" chooser (0x43ed20) and
    # lg_add_m3ufile. Creating a playlist (0x439da0, 0x43a000, 0x43ff00) still sees all of them.
    p.word(0x43d134, p.jal('ap_search'), 0x0411ed52)
    p.word(0x43eda8, p.jal('ap_search'), 0x0411e635)
    p.word(0x46e33c, p.jal('ap_search'), 0x0320f809)
    # lg_activity_category Back (0x456360), list type 1 (Recently Played): ap_recent_back(), then the
    # handler's epilogue at 0x45641c (returns 1). Stock set L"recent" (delay slot 0x456488, now
    # unreachable) and opened the Music Library.
    p.word(0x456478, p.jal('ap_recent_back'), 0x8f858040)
    p.word(0x45647c, 0x00000000, 0x8f998104)                 # nop   (delay slot)
    p.word(0x456480, 0x1000ffe6, 0x24040001)                 # b 0x45641c
    p.word(0x456484, 0x00000000, 0x1000ffee)                 # nop   (delay slot)


def r19_song_menu(p: Patcher):
    # R19.1 (addon/songmenu.h): the song menu inside a playlist (lg_activity_m3ulist).
    p.word(0x43c308, p.jal('sm_menu_open'), 0x0320f809)       # M: jalr lg_common_dialog_create (menu +0xfc)
    p.callback(0x43ca6c, 0x43ca78, 5, 'sm_key', 0x8f85871c, 0x24a5c1a0)      # song list key listener 0x43c1a0
    # the add-to-playlist screen (lg_activity_m3ufile_operate): Back to the song list
    p.callback(0x43f9dc, 0x43f9ec, 5, 'sm_op_key', 0x8f85871c, 0x24a5ee60)   # key listener 0x43ee60
    # the new-playlist screen (lg_activity_m3ufile_type): Back to the song list
    p.callback(0x444844, 0x444854, 5, 'sm_type_key', 0x8f85871c, 0x24a538c0)  # key listener 0x4438c0
    # its dialogs' done handler 0x442360: return to the song list as if from the playlist list
    p.word(0x442404, p.jal('sm_done_start'), 0x04116f36)      # bal lg_start_activity2


R13_HOOKS = [r13_menu, r13_playlists, r14_unicode, r15_listen, r16_artist, r17_queue, r18_settings, r19_lists,
             r19_song_menu]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stock'); ap.add_argument('addon'); ap.add_argument('out')
    ap.add_argument('--release', default='r13', choices=['r11', 'r13'])
    ap.add_argument('--json')
    a = ap.parse_args()
    p = Patcher(Path(a.stock).read_bytes(), a.addon)
    r11_patches(p)
    if a.release == 'r13':
        r13_patches(p)
    out = p.finish()
    Path(a.out).write_bytes(out)
    if a.json:
        Path(a.json).write_text(json.dumps({'patches': p.log, 'timer_callback': hex(ADDON_BASE),
                                            'added_bytes': len(p.addon)}, indent=2))
    print('patched', len(p.log), 'words; addon bytes', len(p.addon))


if __name__ == '__main__':
    main()
