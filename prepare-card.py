#!/usr/bin/env python3
"""Prepare the SD card for the HIFI WALKER H2 Cassette firmware. Run it on the Mac (or Linux/Windows)
with the player's SD card connected:

    python3 prepare-card.py                 # finds the card, shows what it would do, asks before changing anything
    python3 prepare-card.py /Volumes/HIFI   # name the card yourself
    python3 prepare-card.py --yes           # don't ask

What it does:
 1. Clock: writes set-clock.txt with this computer's current time. When the player starts with the
    card inside, it sets its clock from that file (needed for monthly/yearly listening stats).
 2. File names with emoji: the player's SD card driver (Linux 3.10 exFAT) can't read characters
    beyond U+FFFF, such as emoji and flags, in file and folder names. Those files can't be played or
    found. The script lists them and removes those characters from the names, e.g.
    "13 - DEUTSCHLAND 🇩🇪 (MIT IKKIMEL).flac" -> "13 - DEUTSCHLAND (MIT IKKIMEL).flac".
    Tags are not touched, so the player still shows the emoji in titles.
 3. Playlists: .m3u/.m3u8 files that refer to renamed files or folders are updated to the new names.
 4. Optional (--debug-report): creates an empty cassette-debug.txt, so the next "Update music
    library" writes a diagnostics report to the card.

Nothing is changed before you confirm. Only Python 3's standard library is needed.
"""
import argparse, datetime, os, re, sys, unicodedata
from pathlib import Path

INVISIBLE = '️︎‍⃣'          # emoji variation selectors, zero-width joiner, keycap
PLAYLIST_EXT = ('.m3u', '.m3u8')


def unreadable(name):
    """True if the player's exFAT driver can't represent this name (characters beyond U+FFFF)."""
    return any(ord(c) > 0xFFFF for c in name)


def clean_name(name):
    """The name without characters beyond U+FFFF (and the invisible joiners that belong to them)."""
    s = ''.join(c for c in name if ord(c) <= 0xFFFF and c not in INVISIBLE)
    stem, dot, ext = s.rpartition('.') if '.' in s.lstrip('.') else (s, '', '')
    if not dot:
        stem, ext = s, ''
    stem = re.sub(r'\s+', ' ', stem)
    stem = re.sub(r'\(\s+', '(', stem)
    stem = re.sub(r'\s+\)', ')', stem)
    stem = re.sub(r'\(\s*\)', '', stem)            # "( )" left over from "(🇩🇪)"
    stem = re.sub(r'\s+', ' ', stem).strip(' -_')
    if not stem:
        stem = 'untitled'
    return stem + (dot + ext if dot else '')


def unique(parent, new, taken):
    stem, dot, ext = new.rpartition('.') if '.' in new else (new, '', '')
    if not dot:
        stem, ext = new, ''
    cand, i = new, 2
    while cand.lower() in taken:
        cand = f'{stem} ({i}){dot}{ext}'
        i += 1
    return cand


def find_cards():
    vols = Path('/Volumes')
    if not vols.is_dir():
        return []
    out = []
    for v in vols.iterdir():
        if v.name == 'Macintosh HD' or not v.is_dir():
            continue
        if any((v / n).exists() for n in ('version.ini', 'update.upt', 'Music', 'H2 User Manual(EN).pdf')):
            out.append(v)
    return out


def walk(card):
    """All non-hidden files and folders below the card root, deepest first."""
    items = []
    for root, dirs, files in os.walk(card):
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        for n in dirs + files:
            if not n.startswith('.'):
                items.append(Path(root) / n)
    items.sort(key=lambda p: len(p.parts), reverse=True)
    return items


def read_text(p):
    raw = p.read_bytes()
    for bom, enc in ((b'\xef\xbb\xbf', 'utf-8-sig'), (b'\xff\xfe', 'utf-16'), (b'\xfe\xff', 'utf-16')):
        if raw.startswith(bom):
            return raw.decode(enc), enc
    try:
        return raw.decode('utf-8'), 'utf-8'
    except UnicodeDecodeError:
        return raw.decode('cp1252', errors='replace'), 'cp1252'


def fix_playlist_text(text, renames):
    """Replace renamed path components in playlist entries; comment lines (#...) are kept as they are."""
    nfc = {unicodedata.normalize('NFC', o): n for o, n in renames.items()}
    changed = 0
    out = []
    for line in text.splitlines(keepends=True):
        body = line.rstrip('\r\n')
        end = line[len(body):]
        if body.strip() and not body.lstrip().startswith('#'):
            parts = re.split(r'([/\\])', body)
            new = [nfc.get(unicodedata.normalize('NFC', x), x) for x in parts]
            if new != parts:
                body = ''.join(new)
                changed += 1
        out.append(body + end)
    return ''.join(out), changed


def main():
    ap = argparse.ArgumentParser(description='Prepare the SD card for the H2 Cassette firmware.')
    ap.add_argument('card', nargs='?', help='the card, e.g. /Volumes/HIFI (found automatically if left out)')
    ap.add_argument('--yes', action='store_true', help="don't ask before changing anything")
    ap.add_argument('--no-clock', action='store_true', help="don't write set-clock.txt")
    ap.add_argument('--no-rename', action='store_true', help="don't rename files with emoji")
    ap.add_argument('--debug-report', action='store_true', help='create an empty cassette-debug.txt')
    a = ap.parse_args()

    if a.card:
        card = Path(a.card)
    else:
        cards = find_cards()
        if len(cards) != 1:
            print('Found ' + (', '.join(map(str, cards)) if cards else 'no card') +
                  '. Name the card: python3 prepare-card.py /Volumes/<card name>')
            return 2
        card = cards[0]
    if not card.is_dir():
        print(f'{card} is not a folder.')
        return 2
    print(f'Card: {card}\n')

    # Plan the renames (deepest first, so a folder is renamed after everything inside it).
    renames, plan = {}, []
    if not a.no_rename:
        for p in walk(card):
            if unreadable(p.name):
                plan.append(p)
    planned = []                                   # (old path at rename time, new name)
    taken_by_dir = {}
    for p in plan:
        taken = taken_by_dir.setdefault(p.parent, {n.lower() for n in os.listdir(p.parent)})
        new = unique(p.parent, clean_name(p.name), taken - {p.name.lower()})
        taken.discard(p.name.lower()); taken.add(new.lower())
        planned.append((p, new))
        renames[p.name] = new

    playlists = []
    if renames:
        for p in walk(card):
            if p.suffix.lower() in PLAYLIST_EXT and p.is_file():
                text, enc = read_text(p)
                new_text, n = fix_playlist_text(text, renames)
                if n:
                    playlists.append((p, enc, new_text, n))

    stamp = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    print('Planned changes:')
    if not a.no_clock:
        print(f'  - set the clock: write set-clock.txt ({stamp}, the time when you confirm)')
    if a.debug_report:
        print('  - create cassette-debug.txt (a diagnostics report after the next library update)')
    if a.no_rename:
        pass
    elif planned:
        print(f'  - rename {len(planned)} file(s)/folder(s) whose names the player cannot read:')
        for p, new in planned:
            print(f'      {p.relative_to(card)}\n        -> {new}')
    else:
        print('  - no file or folder names with emoji found')
    for p, enc, _, n in playlists:
        print(f'  - update {n} entr{"y" if n == 1 else "ies"} in playlist {p.relative_to(card)}')
    if a.no_clock and not planned and not a.debug_report:
        print('\nNothing to do.')
        return 0

    if not a.yes:
        if input('\nApply these changes? [y/N] ').strip().lower() not in ('y', 'yes', 'j', 'ja'):
            print('Nothing changed.')
            return 1

    for p, new in planned:
        p.rename(p.with_name(new))
    for p, enc, new_text, _ in playlists:
        # the playlist itself may live in a renamed folder
        q = p
        for old, new in renames.items():
            q = Path(*[new if part == old else part for part in q.parts])
        data = new_text.encode('utf-16') if enc == 'utf-16' else new_text.encode(enc)
        q.write_bytes(data)
    if a.debug_report:
        (card / 'cassette-debug.txt').touch()
    if not a.no_clock:
        stamp = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        (card / 'set-clock.txt').write_text(stamp + '\n')
    print('\nDone. Next:')
    print('  1. Eject the card and put it in the player, then switch the player on'
          + (' (it sets its clock from set-clock.txt; set-clock-done.txt confirms it).' if not a.no_clock else '.'))
    print('  2. Run "Update music library" so renamed files and edited playlists are picked up.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
