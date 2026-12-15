"""Run the R13 emulation tests and the unchanged R11 regression suite.
usage: python tests/run_tests.py [R11_SOURCE_DIR]   (results go to build/validation/)"""
import subprocess, sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]; out = root / 'build/validation'; out.mkdir(parents=True, exist_ok=True)
ok = True
for name in ['test_menu', 'test_playlists', 'test_unicode', 'test_library', 'test_stats', 'test_r15', 'test_r16', 'test_r17', 'test_r18', 'test_r19', 'test_r19_1']:
    r = subprocess.run([sys.executable, f'{name}.py'], cwd=root / 'tests', capture_output=True, text=True)
    (out / f'{name}.txt').write_text(r.stdout + r.stderr); print(name, 'PASS' if r.returncode == 0 else 'FAIL', flush=True)
    ok &= r.returncode == 0
if len(sys.argv) > 1:
    r = subprocess.run([sys.executable, str(root / 'tools/r11_regression.py'), sys.argv[1]], capture_output=True, text=True)
    (out / 'r11-regression.txt').write_text(r.stdout + r.stderr); print(r.stdout.strip()); ok &= r.returncode == 0
sys.exit(0 if ok else 1)
