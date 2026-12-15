"""Run R11's own regression suite (unchanged) against the R13 build.
usage: r11_regression.py R11_SOURCE_DIR  (the r11-source folder shipped with R12)
Needs build/hiby_player, build/cassette.elf, build/patches.json and build/hiby_player.stock
(written by tools/stock.py). Only the test font path is substituted when DejaVu is absent, and (R18.2)
test_menu_model's expectations for the Settings rows: R11 appends "Cassette animation" to Settings; R18.2
appends "Album years" after it, so the list has room for n + 2 and the R11 row is the second to last
(test_toggle's list model accepts both rows)."""
import json, shutil, struct, subprocess, sys, tempfile
from pathlib import Path
root = Path(__file__).resolve().parents[1]; r11 = Path(sys.argv[1]).resolve()
font = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
alt = next((f for f in [font, '/System/Library/Fonts/Supplemental/Arial Unicode.ttf'] if Path(f).exists()), font)
R18_2_MENU_MODEL = [
    ("assert len(items)==capacity-1", "assert len(items)==capacity-2"),
    ("assert allocs==[len(enabled)+1] and len(items)==len(enabled)+1", "assert allocs==[len(enabled)+2] and len(items)==len(enabled)+2"),
    ("for b in items[:-1]]==enabled", "for b in items[:-2]]==enabled"),
    ("assert items[-1][8:].decode('utf-16le').split('\\0')[0]=='Cassette animation'",
     "assert items[-2][8:].decode('utf-16le').split('\\0')[0]=='Cassette animation'\n "
     "assert items[-1][8:].decode('utf-16le').split('\\0')[0]=='Album years' and struct.unpack_from('<I',items[-1],4)[0]==0xfffffffe"),
    ("assert struct.unpack_from('<I',items[-1],4)[0]==0xffffffff", "assert struct.unpack_from('<I',items[-2],4)[0]==0xffffffff"),
]
R18_2_TOGGLE = [   # the Settings list model also takes the "Album years" row, added after "Cassette animation"
    ("assert regs[0]==model and wide(regs[1]+8)=='Cassette animation' and r32(regs[1]+4)==0xffffffff;",
     "assert regs[0]==model and (wide(regs[1]+8),r32(regs[1]+4)) in (('Cassette animation',0xffffffff),('Album years',0xfffffffe));"),
    ("assert r32(sy['cassette_menu_index'])==native_counts and r32(model+0xc)==native_counts+1",
     "assert r32(sy['cassette_menu_index'])==native_counts and r32(model+0xc)==native_counts+2 and r32(sy['years_menu_index'])==native_counts+1"),
]
with tempfile.TemporaryDirectory() as t:
    t = Path(t); a = t / 'analysis28'
    (a / 'rootfs/usr/bin').mkdir(parents=True); (a / 'buildroot/usr/bin').mkdir(parents=True); (a / 'addon').mkdir()
    for f in (r11 / 'analysis28').glob('test_*.py'):
        text = f.read_text().replace(font, alt)
        for name, subs in [('test_menu_model.py', R18_2_MENU_MODEL), ('test_toggle.py', R18_2_TOGGLE)]:
            if f.name != name: continue
            for x, y in subs:
                assert text.count(x) == 1, x; text = text.replace(x, y)
        (a / f.name).write_text(text)
    shutil.copytree(r11 / 'analysis28/fixtures', a / 'fixtures'); shutil.copy(r11 / 'run_tests.py', t)
    stock = (root / 'build/hiby_player.stock').read_bytes()
    (a / 'rootfs/usr/bin/hiby_player').write_bytes(stock)
    shutil.copy(root / 'build/hiby_player', a / 'buildroot/usr/bin/hiby_player'); shutil.copy(root / 'build/cassette.elf', a / 'addon')
    b = bytearray(stock)
    for va, tgt in [(0x4bf71c, 0x4bf854), (0x4bfb00, 0x4bf9ec), (0x4bfd3c, 0x4bfe5c)]:
        o = va - 0x400000; old = struct.unpack_from('<I', b, o)[0]; struct.pack_into('<I', b, o, old & 0xffff0000 | ((tgt - va - 4) // 4 & 65535))
    (a / 'hiby_player.buttons').write_bytes(b)
    j = json.loads((root / 'build/patches.json').read_text())
    (a / 'patches.json').write_text(json.dumps({'buttons': j['patches'], 'timer_callback': j['timer_callback'], 'added_bytes': j['added_bytes']}))
    r = subprocess.run([sys.executable, 'run_tests.py'], cwd=t, capture_output=True, text=True)
    print('R11 regression suite on R13 build:'); print(r.stdout + r.stderr); sys.exit(r.returncode)
