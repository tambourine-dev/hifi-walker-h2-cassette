"""R13 launcher list: run the real native launcher (ctor, on_create, key and
wheel handlers, redraw, OK dispatch, on_destroy, stock row text helper)
together with the addon; the GUI framework is modeled at its API boundary.

Checks: list geometry and labels, focus bar/selected row follow native index
changes in both directions with wrap-around, OK still opens the native
activities, every object/image we create is released exactly once, borrowed
native slots are restored before release, and failure paths fall back to the
stock carousel without leaks.
"""
import struct, sys
from emu import Emu

LABELS = ['Category', 'Explorer', 'Settings', 'System Settings']
# R19: the English names are replaced; other languages keep main_menu.ini's text.
SHOWN = {'Category': 'Music Library', 'Explorer': 'File Explorer', 'Settings': 'Music Settings', 'System Settings': 'System Settings'}
KEYS = ['category', 'category_en', 'explorer', 'explorer_en', 'play_set', 'play_set_en', 'sys_set', 'sys_set_en']
LAUNCHER_IMAGES = list(range(0x76, 0x7f))


class Gui:
    def __init__(self, e, fail_image=None):
        self.e = e; self.objs = {}; self.images = {}; self.freed_images = []; self.destroyed = []
        self.started = []; self.redraws = 0; self.log = []; self.fail_image = fail_image
        self.vt = {name: e.fake(fn) for name, fn in [
            ('image', self.set_image), ('text', self.set_text), ('size', self.ok),
            ('color', self.set_color), ('attr', self.ok), ('dtor', self.ok)]}
        s = e.stub
        s('lg_activity_on_create', self.ok); s('lg_activity_on_destroy', self.ok)
        s('lg_get_extern_font_error', self.ok); s('lg_set_extern_font_error', self.ok)
        s('lg_exception_dialog_create', self.ok)
        s('lg_image_load2', self.load); s('lg_image_unload', self.unload)
        s('lg_get_text_from_ini', self.ini); s('lg_wcsatoi', lambda e: 7)
        s('lg_create_object', self.create); s('lg_destroy_object', self.destroy)
        s('lg_view_set_background', self.background)
        s('lg_view_set_view_range', self.rect); s('lg_view_set_view_range2', self.rect2)
        s('lg_viewgroup_add_view', self.add); s('lg_view_redraw', self.redraw)
        s('lg_view_set_visible', self.visible)
        s('lg_get_config_data', lambda e: {7: 0xc0c0c0, 8: 0xedb72b, 0x1e: 16, 0x1f: 18}.get(e.arg(0), 0))
        for n in ['lg_topbar_set_attribute', 'lg_activity_set_content_view', 'lg_context_update', 'lg_log_e', 'lg_log_d']:
            s(n, self.ok)
        s('lg_view_set_key_listen', lambda e: self.listen('key'))
        s('lg_view_set_ring_listen', lambda e: self.listen('ring'))
        s('lg_view_set_data', lambda e: self.obj(e.arg(0)).__setitem__('data', e.arg(1)))
        s('lg_view_get_data', lambda e: self.obj(e.arg(0)).get('data', 0))
        s('lg_start_activity2', lambda e: self.started.append(e.cstr(e.arg(1))))
        s('lg_music_player_is_start', self.ok)
        s('strlen', lambda e: len(e.cstr(e.arg(0))))
        s('strcmp', lambda e: (lambda a, b: (a > b) - (a < b))(e.cstr(e.arg(0)), e.cstr(e.arg(1))))
        s('memset', lambda e: (e.u.mem_write(e.arg(0), bytes([e.arg(1) & 255]) * e.arg(2)), e.arg(0))[1])

    def ok(self, e): return 0
    def obj(self, p):
        assert p in self.objs, f'use of unknown/destroyed object {p:#x}'; return self.objs[p]
    def load(self, e):
        rid = e.arg(0)
        if rid == self.fail_image: return 0
        p = e.alloc(0x40); e.w32(p + 0xc, 22); e.w32(p + 0x10, 22)
        self.images[p] = rid; self.log.append(('load', rid)); return p
    def unload(self, e):
        p = e.arg(0); assert p in self.images, f'unload of unknown/freed image {p:#x}'
        self.log.append(('unload', self.images[p])); self.freed_images.append(self.images.pop(p))
    def ini(self, e):
        f, k, out = e.cstr(e.arg(0)), e.cstr(e.arg(1)), e.arg(2)
        if f == 'main_menu.ini':
            e.put_wstr(out, LABELS[KEYS.index(k) // 2] + ('' if KEYS.index(k) % 2 == 0 else ' EN'))
        else:
            e.put_wstr(out, '7')
        return 0
    def create(self, e):
        assert e.arg(0) == 5
        cls = e.cstr(e.arg(1)); p = e.alloc(0x100)
        for off, n in [(0x1c, 'dtor'), (0x64, 'image'), (0x74, 'text'), (0x78, 'size'), (0x7c, 'color'), (0x80, 'attr')]:
            e.w32(p + off, self.vt[n])
        self.objs[p] = {'cls': cls, 'children': [], 'hidden': False}; return p
    def destroy(self, e):
        p = e.arg(0); o = self.obj(p); self.destroyed.append(p); del self.objs[p]
        # Stock on_destroy frees its own images before its views; that is native
        # behavior. Views destroyed before native teardown starts (ours) must
        # not reference freed images.
        if not any(r in LAUNCHER_IMAGES for r in self.freed_images):
            for k in ('image', 'bg'):
                if k in o: assert o[k] in self.images, f'{o["cls"]} destroyed while showing a freed image'
    def background(self, e): self.obj(e.arg(0))['bg'] = e.arg(1); self.log.append(('bg', e.arg(0), e.arg(1)))
    def rect(self, e): self.obj(e.arg(0))['rect'] = struct.unpack('<4i', e.u.mem_read(e.arg(1), 16))
    def rect2(self, e): self.obj(e.arg(0))['rect'] = tuple(struct.unpack('<i', struct.pack('<I', e.arg(i)))[0] for i in range(1, 5))
    def add(self, e): self.obj(e.arg(0))['children'].append(e.arg(1)); self.obj(e.arg(1))['parent'] = e.arg(0)
    def redraw(self, e): self.redraws += 1
    def visible(self, e): self.obj(e.arg(0))['hidden'] = bool(e.arg(1))
    def listen(self, kind): self.obj(self.e.arg(0))[kind] = self.e.arg(1)
    def set_image(self, e): self.obj(e.arg(0))['image'] = e.arg(1)
    def set_text(self, e): self.obj(e.arg(0))['text'] = e.wstr(e.arg(1))
    def set_color(self, e): self.obj(e.arg(0))['color'] = e.arg(1)


def setup(fail_image=None):
    e = Emu(); g = Gui(e, fail_image)
    for lo, hi in [(0x444ba0, 0x444be4), (0x444c60, 0x444d64), (0x444d80, 0x444ec0), (0x444ec0, 0x444f44),
                   (0x444f60, 0x4451dc), (0x4451e0, 0x445ae4), (0x445b00, 0x445bc0), (0x4aea20, 0x4aeb78)]:
        e.allow(lo, hi)
    return e, g


def new_launcher(e, prev='lg_activity_play_set'):
    act = e.alloc(0x600); name = e.alloc(64); e.u.mem_write(name, prev.encode() + b'\0'); e.w32(act + 0x48, name)
    e.call(0x444ba0, act)
    assert e.r32(act + 0xe0) == e.addon['menu_on_create'] and e.r32(act + 0xe4) == e.addon['menu_on_destroy']
    e.call(e.r32(act + 0xe0), act)
    return act


def rows(e, g, act):
    group = g.obj(e.r32(act + 0xf8))
    kids = [g.obj(k) | {'p': k} for k in group['children']]
    return [k for k in kids if k['cls'] == 'lg_imageview' and k['p'] != e.r32(act + 0x120) and k['p'] != e.r32(act + 0x124)], \
           [k for k in kids if k['cls'] == 'lg_textview' and k['p'] not in (e.r32(act + 0x128), e.r32(act + 0x12c))]


def check_list(e, g, act, sel):
    assert e.r32(act + 0x560) == sel
    icons, texts = rows(e, g, act)
    assert len(icons) == 4 and len(texts) == 4
    for i in range(4):
        y = 26 + 30 * i
        assert icons[i]['rect'] == (10, y + 4, 22, 22), icons[i]
        # R19.1: the item's own icon (category_f, explorer_f, playset_f, setting_f = image ids 0x7b..0x7e)
        assert g.images[icons[i]['image']] == 0x7b + i, (i, hex(g.images[icons[i]['image']]))
        assert texts[i]['rect'] == (42, y, 268, 30), texts[i]['rect']
        assert texts[i]['text'] == SHOWN.get(LABELS[i], LABELS[i]), texts[i]['text']
        assert texts[i]['color'] == (0xedb72b if i == sel else 0xc0c0c0), (i, sel, hex(texts[i]['color']))
    focus = g.obj(e.r32(act + 0x124))
    assert not focus['hidden'] and focus['rect'] == (1, 26 + 30 * sel, 318, 31), focus['rect']
    assert g.images[focus['image']] == 0x41
    for off in (0x120, 0x128, 0x12c): assert g.obj(e.r32(act + off))['hidden'], hex(off)
    assert g.images[g.obj(e.r32(act + 0xf8))['bg']] == 0x40


def key(e, g, act, typ, code):
    ev = e.alloc(16); e.w32(ev + 4, typ); e.w32(ev + 8, code)
    group = e.r32(act + 0xf8)
    return e.call(g.obj(group)['key'], group, ev)


def ring(e, g, act, code):
    ev = e.alloc(16); e.w32(ev + 8, code); group = e.r32(act + 0xf8)
    return e.call(g.obj(group)['ring'], group, ev)


def destroy(e, g, act):
    e.call(e.r32(act + 0xe4), act)


# 1. Creation, index restore and geometry.
for prev, sel in [('lg_activity_music_category', 0), ('lg_activity_explorer', 1), ('lg_activity_play_set', 2), ('lg_activity_sys_set', 3), ('lg_activity_about_dev', 1)]:
    e, g = setup(); act = new_launcher(e, prev); check_list(e, g, act, sel)
    destroy(e, g, act); assert not g.objs and not g.images, (g.objs, g.images)
print('PASS create: list geometry, labels, icons, focus and native restored index (incl. stock default 1 for other activities)')

# 2. Navigation: next/prev keys (types 3 and 4) and wheel, with wrap-around.
e, g = setup(); act = new_launcher(e, 'lg_activity_music_category'); sel = 0
for typ, code, step in [(3, 8, 1)] * 5 + [(4, 4, -1)] * 6 + [(4, 8, 1)] * 2:
    key(e, g, act, typ, code); sel = (sel + step) % 4; check_list(e, g, act, sel)
print('PASS keys: 13 next/prev presses incl. wrap both ways keep focus, highlight and native index in sync')

# 3. OK dispatch is unchanged.
want = ['lg_activity_music_category', 'lg_activity_music_collection', 'lg_activity_play_set', 'lg_activity_sys_set']
for i in range(4):
    e.w32(act + 0x560, i); g.started.clear(); key(e, g, act, 2, 0x10); assert g.started == [want[i]], g.started
print('PASS ok: OK opens', ', '.join(w.split('activity_')[1] for w in want))
before = e.r32(act + 0x560)
ring(e, g, act, 0x99); check_list(e, g, act, before)
seen = set()
for code in [0x31] * 5 + [0x30] * 5:
    prev = e.r32(act + 0x560); ring(e, g, act, code); now = e.r32(act + 0x560)
    assert now != prev; seen.add(now); check_list(e, g, act, now)
assert seen == {0, 1, 2, 3}
print('PASS wheel: 10 wheel steps both directions visit all rows with focus in sync')
destroy(e, g, act); assert not g.objs and not g.images
print('PASS destroy: all 11 views and 11 images released once, no use-after-free')

# 4. Two launchers alive at once (create-before-destroy), then out of order release.
e, g = setup(); a = new_launcher(e, 'lg_activity_sys_set'); b = new_launcher(e, 'lg_activity_explorer')
check_list(e, g, a, 3); check_list(e, g, b, 1)
key(e, g, a, 3, 8); check_list(e, g, a, 0); check_list(e, g, b, 1)
destroy(e, g, a); check_list(e, g, b, 1); destroy(e, g, b); assert not g.objs and not g.images
c = new_launcher(e); check_list(e, g, c, 2); destroy(e, g, c); assert not g.objs and not g.images
print('PASS overlap: two live launchers keep separate state; slots are reused after destroy')

# 5. Failure paths: our images fail -> stock carousel kept; native image fails -> native early exit.
for fail in (0x40, 0x41):
    e, g = setup(fail); act = new_launcher(e, 'lg_activity_play_set')
    assert not g.obj(e.r32(act + 0x120))['hidden'] and not g.obj(e.r32(act + 0x128))['hidden']
    icons, texts = rows(e, g, act); assert not icons and not texts
    key(e, g, act, 3, 8); destroy(e, g, act); assert not g.objs and not g.images
for fail in LAUNCHER_IMAGES:
    e, g = setup(fail); act = new_launcher(e)
    assert e.r32(act + 0xf8) == 0
    destroy(e, g, act); assert not g.objs and not g.images, (hex(fail), g.objs, g.images)
print('PASS fallback: missing list images keep the stock carousel; native image failures leak nothing')

# R19: localized labels stay as they are (only the stock English text is renamed).
LABELS[:] = ['Kategorie', 'Explorer', 'Einstellungen', 'Systemeinstellungen']
e, g = setup(); act = new_launcher(e, 'lg_activity_music_category'); check_list(e, g, act, 0)
assert [rows(e, g, act)[1][i]['text'] for i in range(4)] == ['Kategorie', 'File Explorer', 'Einstellungen', 'Systemeinstellungen']
destroy(e, g, act)
print('PASS names: Music Library / File Explorer / Music Settings / System Settings in English, other languages unchanged')
