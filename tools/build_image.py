"""Build the R13 .upt from the verified R12 package. Run on Linux (see tools/docker-build.sh).

usage: build_image.py R12.upt PATCHED_hiby_player OUT_DIR VERSION_LABEL

Steps (same method as R11/R12):
  1. Check the R12 package SHA-256 and extract its UBIFS rootfs.
  2. Check the extracted player is the R12 (R11) player and that the supplied
     player was patched from the same stock binary (tools/stock.py + patcher).
  3. buildroot = rootfs + new hiby_player + version string.
  4. Device table / metadata manifest from the original inode metadata
     (uid/gid/mode/times, hard links, symlinks, device nodes).
  5. mkfs.ubifs with the original geometry; restore inode metadata and node CRCs.
  6. Write the image into the R12 package; update the rootfs MD5 in the manifest.
  7. Verify: re-extract and compare every file and inode; only the player and
     product_config.ini differ from R12; kernel/bootloader/other extents and all
     UBIFS node CRCs are checked.
"""
import hashlib, json, os, shutil, stat, struct, subprocess, sys, zlib
from pathlib import Path
from ubireader.ubi_io import ubi_file
from ubireader.ubifs import ubifs, walk
from ubireader.ubifs.output import extract_files

R12_SHA = 'afdcfbe00f179591a5cfef2c4ab6b2435c982dbee76d2a41443f6e4dad9f05e3'
R12_PLAYER_SHA = 'fe325b56ed7ddfec8c5efc211d82cee218db32a6e850473fd9f528ffae7e2c9c'
UBI = (51200, 58714112)          # rootfs extent inside the package
MANIFEST = (61466624, 259)
LEB = 126976
MAX_IMAGE = 58662912


def index(path):
    u = ubifs(ubi_file(str(path), LEB)); nodes = {}; bad = []
    walk.index(u, u.master_node.root_lnum, u.master_node.root_offs, nodes, bad)
    assert not bad, bad
    return u, nodes


def tree(nodes):
    out = []
    def visit(ino, path):
        out.append((path, ino, nodes[ino]['ino']))
        for ent in nodes[ino].get('dent', []):
            visit(ent.inum, path.rstrip('/') + '/' + ent.name)
    visit(1, '/')
    return out


def main(base_upt, player, out_dir, label):
    work = Path(out_dir); work.mkdir(parents=True, exist_ok=False)
    base = Path(base_upt).read_bytes()
    assert hashlib.sha256(base).hexdigest() == R12_SHA, 'not the verified R12 package'
    sysubi = work / 'SYSTEM.UBI'; sysubi.write_bytes(base[UBI[0]:UBI[1]])

    rootfs = work / 'rootfs'; rootfs.mkdir()
    u, nodes = index(sysubi)
    extract_files(u, str(rootfs))
    old_player = (rootfs / 'usr/bin/hiby_player').read_bytes()
    assert hashlib.sha256(old_player).hexdigest() == R12_PLAYER_SHA, 'unexpected R12 player'

    new_player = Path(player).read_bytes()
    stock = work / 'hiby_player.stock'
    here = Path(__file__).resolve().parent
    subprocess.run([sys.executable, str(here / 'stock.py'), str(rootfs / 'usr/bin/hiby_player'),
                    str(here / 'r11-patches.json'), str(stock)], check=True)
    # The new player must be the stock binary plus an appended addon; its first
    # bytes up to the stock length differ only at declared patch words + headers.
    s = stock.read_bytes()
    diff = [i for i in range(0, len(s), 4) if s[i:i + 4] != new_player[i:i + len(s[i:i + 4])]]
    patched = json.loads((Path(player).parent / 'patches.json').read_text())['patches']

    def file_offset(va):  # stock LOAD segments: text at file 0, data at 0x346c20 -> va 0x756c20
        return va - 0x400000 if va < 0x756c20 else va - 0x756c20 + 0x346c20
    allowed = {file_offset(int(a, 16)) for a, _, _ in patched} | {0x37384} | set(range(52, 52 + 11 * 32, 4))
    assert set(diff) <= allowed, sorted(set(diff) - allowed)[:10]

    build = work / 'buildroot'
    shutil.copytree(rootfs, build, symlinks=True)
    (build / 'usr/bin/hiby_player').write_bytes(new_player)
    cfg = build / 'usr/resource/product_config.ini'
    b = cfg.read_bytes()
    old = '<version>V2.3 R12</version>'.encode('utf-16-le'); new = f'<version>V2.3 {label}</version>'.encode('utf-16-le')
    assert b.startswith(b'\xff\xfe') and b.count(old) == 1
    cfg.write_bytes(b.replace(old, new))

    lines = []; manifest = {}; seen = {}
    for path, ino, n in tree(nodes):
        assert n.xattr_cnt == 0
        p = build / path.lstrip('/'); mode = n.mode
        typ = {stat.S_IFREG: 'f', stat.S_IFDIR: 'd', stat.S_IFLNK: 'l', stat.S_IFCHR: 'c', stat.S_IFBLK: 'b',
               stat.S_IFIFO: 'p'}[stat.S_IFMT(mode)]
        major = minor = 0
        if typ in 'cb':
            dev = int.from_bytes(n.data, 'little'); major = (dev >> 8) & 4095; minor = (dev & 255) | ((dev >> 12) & 0xfff00)
        if typ == 'l' and not p.is_symlink():
            p.symlink_to(n.data.decode())
        if typ in 'fdl':
            assert p.exists() or p.is_symlink(), path
        if typ == 'f' and ino in seen:
            p.unlink(); os.link(seen[ino], p)
        elif typ == 'f':
            seen[ino] = p
        if typ != 'l':
            lines.append(f'{path} {typ} {mode & 4095:o} {n.uid} {n.gid} {major} {minor} 0 0 -')
        manifest[path] = {'uid': n.uid, 'gid': n.gid, 'mode': mode, 'type': typ, 'ino': ino,
                          'atime': n.atime_sec, 'mtime': n.mtime_sec, 'ctime': n.ctime_sec}
    (work / 'device-table.txt').write_text('\n'.join(lines) + '\n')
    (work / 'metadata.json').write_text(json.dumps(manifest, indent=1))

    rebuilt = work / 'rebuilt.ubifs'
    subprocess.run(['mkfs.ubifs', '-r', str(build), '-m', '2048', '-e', str(LEB), '-c', '1024', '-x', 'lzo',
                    '-l', '5', '-j', '8388608', '-D', str(work / 'device-table.txt'), '-o', str(rebuilt)], check=True)

    # Restore original inode metadata (incl. symlinks, which the device table cannot express).
    _, rn = index(rebuilt)
    paths = {p: ino for p, ino, _ in tree(rn)}
    assert set(paths) == set(manifest), (set(paths) ^ set(manifest))
    lookup = {ino: manifest[p] for p, ino in paths.items()}
    img = bytearray(rebuilt.read_bytes()); i = 0; count = 0
    while (i := img.find(b'\x31\x18\x10\x06', i)) >= 0:
        length = struct.unpack_from('<I', img, i + 16)[0]
        if img[i + 20] == 0 and 160 <= length <= 4200:
            ino = struct.unpack_from('<I', img, i + 24)[0]
            if ino in lookup:
                m = lookup[ino]
                assert struct.unpack_from('<I', img, i + 4)[0] == zlib.crc32(img[i + 8:i + length]) ^ 0xffffffff
                for off, k in [(56, 'atime'), (64, 'ctime'), (72, 'mtime')]:
                    struct.pack_into('<Q', img, i + off, m[k])
                struct.pack_into('<III', img, i + 96, m['uid'], m['gid'], m['mode'])
                struct.pack_into('<I', img, i + 4, zlib.crc32(img[i + 8:i + length]) ^ 0xffffffff); count += 1
        i += 4
    assert count == len(lookup), (count, len(lookup))
    final = work / 'final.ubifs'; final.write_bytes(img)

    assert len(img) <= MAX_IMAGE, len(img)
    region = bytes(img) + b'\xff' * (MAX_IMAGE - len(img))
    fw = bytearray(base); fw[UBI[0]:UBI[0] + MAX_IMAGE] = region
    oldmd5 = hashlib.md5(base[UBI[0]:UBI[0] + MAX_IMAGE]).hexdigest().encode()
    newmd5 = hashlib.md5(region).hexdigest().encode()
    man = bytes(fw[MANIFEST[0]:MANIFEST[0] + MANIFEST[1]]); assert man.count(oldmd5) == 1
    fw[MANIFEST[0]:MANIFEST[0] + MANIFEST[1]] = man.replace(oldmd5, newmd5)
    name = f'H2-V2.3-Cassette-{label}-EXPERIMENTAL.upt'
    (work / name).write_bytes(fw)

    # ---- verification -------------------------------------------------------
    vu, vn = index(final)
    check = work / 'verify'; check.mkdir(); extract_files(vu, str(check))
    changed = []; files = 0; vpaths = set()
    for path, ino, n in tree(vn):
        vpaths.add(path); m = manifest[path]
        assert (n.uid, n.gid, n.mode, n.atime_sec, n.ctime_sec, n.mtime_sec) == \
               (m['uid'], m['gid'], m['mode'], m['atime'], m['ctime'], m['mtime']), path
        if stat.S_ISREG(n.mode):
            files += 1
            got = (check / path.lstrip('/')).read_bytes()
            assert got == (build / path.lstrip('/')).read_bytes(), path
            if got != (rootfs / path.lstrip('/')).read_bytes():
                changed.append(path)
        elif stat.S_ISLNK(n.mode):
            assert os.readlink(rootfs / path.lstrip('/')) == n.data.decode(), path
    assert vpaths == set(manifest)
    assert sorted(changed) == ['/usr/bin/hiby_player', '/usr/resource/product_config.ini'], changed
    assert len(fw) == len(base)
    for lo, hi in [(0, UBI[0]), (UBI[1], MANIFEST[0]), (MANIFEST[0] + MANIFEST[1], len(fw))]:
        assert fw[lo:hi] == base[lo:hi], (lo, hi)
    assert hashlib.md5(fw[UBI[0]:UBI[1]]).hexdigest().encode() in fw[MANIFEST[0]:MANIFEST[0] + MANIFEST[1]]
    crcs = 0; i = 0
    while (i := img.find(b'\x31\x18\x10\x06', i)) >= 0:
        n = struct.unpack_from('<I', img, i + 16)[0]
        if 24 <= n <= LEB and i + n <= len(img) and img[i + 20] < 14:
            assert struct.unpack_from('<I', img, i + 4)[0] == zlib.crc32(img[i + 8:i + n]) ^ 0xffffffff, hex(i); crcs += 1
        i += 4
    report = {'baseline': 'R12', 'baseline_sha256': R12_SHA, 'displayed_version': f'V2.3 {label}',
              'regular_files_compared': files, 'paths_with_metadata_verified': len(vpaths),
              'changed_files': sorted(changed), 'ubifs_node_crcs_verified': crcs, 'firmware_size': len(fw),
              'firmware_sha256': hashlib.sha256(fw).hexdigest(),
              'player_sha256': hashlib.sha256(new_player).hexdigest(),
              'kernel_uboot_other_extents_preserved': True, 'hardware_tested': False,
              # R19: the root file system must fit its slot in the package (whole LEBs)
              'rootfs_lebs_used': len(img) // LEB, 'rootfs_lebs_available': MAX_IMAGE // LEB,
              'rootfs_last_leb_free_bytes': len(img) - len(bytes(img).rstrip(b'\xff'))}
    (work / 'verification-results.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main(*sys.argv[1:5])
