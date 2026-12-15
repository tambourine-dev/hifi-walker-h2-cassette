# HIFI WALKER H2 — Cassette QoL firmware (R19.1)

Quality-of-life update for the **HIFI WALKER H2 (USB-C), firmware V2.3**, built on the
community **Cassette R11/R12** firmware by [u/Valkavalhalla on Reddit](https://www.reddit.com/r/DigitalAudioPlayer/s/fQuTXNSWDR).

Everything happens on the player itself. There are no new apps, accounts or cloud services.
The original Cassette features are all kept.

> **Unofficial and experimental.** Not affiliated with or endorsed by HIFI WALKER or HiBy.
> Flashing firmware is at your own risk. The recovery procedure below has worked every time
> so far, but keep a copy of an older version on hand.

## What's new

### Browsing
- **Main menu as a list.** The home screen is a vertical list in the Settings style, with the
  theme's icons and focus bar. Works with all three themes. The items are named **Music Library**,
  **File Explorer**, **Music Settings** and **System Settings** (English; other languages keep the
  player's own names).
- **Music Library → Automatic Playlists** (in place of Recently Played): **Recently Played** (the
  player's history), **Recently Added**, **Never Played** and **Top Songs** (All time, then each year
  followed by its months, newest first).
- **Artist → "All tracks" + albums.** Opening an artist shows **All tracks** first, then that
  artist's albums. An album shows that artist's songs in track order. **Back** returns to the albums,
  then to the artist list, each time on the row you came from.
- **Play queue.** In the library song lists and inside playlists:
  - **M** on a song opens **Add to queue** / **Add to List** (inside a playlist also **Delete**);
  - **holding** OK on a song queues it straight away.
  - Queued songs (up to 50) play next, in the order you added them, then the list continues where it
    was. In order, repeat, repeat one and shuffle all keep working.
  - **Previous** during a queued song goes back to the song before the queue.

### Playlists
- **`.m3u` / `.m3u8` import.** *Update music library* imports every playlist file on the SD card
  (relative and absolute paths, UTF-8/UTF-16/Latin-1), and keeps them in sync on later scans.
- **Automatic playlists** (under Music Library → Automatic Playlists; **Playlist** lists only your own):
  - Recently Added: the 100 newest files;
  - Never Played;
  - Top Songs: All time, each year and each month.
- **Stock bug fixed:** after you delete a playlist, a new one no longer shares its song list with
  another playlist.

### Library clean-up (after every scan)
- **Duplicate tracks hidden.** A track that also sits in another album folder (e.g. copies in a
  playlist folder) appears once.
- **Same-name albums kept apart**, e.g. `Greatest Hits (ABBA)` / `Greatest Hits (Queen)` and
  `Slowdive (1990)` / `Slowdive (2017)`.
- **Favourites and Recently played follow moved files** after you reorganise folders.
- **Album years** (Music Settings → *Album years*, off by default): albums are listed as
  `Name (Year)`, e.g. `Souvlaki (1993)`. The library scan now stores each song's year.
- **Emoji in tags** (characters above U+FFFF) display, scan and import correctly. Emoji in **file
  names** can't be opened by the player's exFAT driver: `prepare-card.py` removes them from the names
  (see below).

### Listening stats and Last.fm
- **Listens are counted:** half a song or 4 minutes, as Last.fm counts them. This also works with the screen off.
- **`Listening stats.txt`** on the card lists the top songs, artists, albums and genres per month,
  per year and overall.
- **`.scrobbler.log`** (Rockbox format) can be uploaded to Last.fm, e.g. with openscrobbler.com.
- **Set the clock** with a `set-clock.txt` file. The player's clock is never set at the factory, and
  monthly stats need it. `prepare-card.py` writes it for you on a Mac. See
  [CHANGELOG.md](CHANGELOG.md#set-the-clock-needed-for-monthly-and-yearly-stats).

### Playback
- **Long files continue where you stopped.** The player remembers your position in files of 20
  minutes or more (podcasts, audiobooks, mixes), for the 32 most recent.

### Diagnostics
- Create an empty `cassette-debug.txt` on the card and run *Update music library*. The file then
  holds a report: scan timings, playlist import, library clean-up, years, stats, automatic
  playlists and the play queue.

The full details of every release are in [CHANGELOG.md](CHANGELOG.md).

## Install

**Only for the USB-C H2 with firmware V2.3.** Charge the battery above 50 % first.

1. Download `H2-V2.3-Cassette-R19.1-EXPERIMENTAL.upt` from the
   [latest release](../../releases/latest) (also in [`firmware/`](firmware)). Check it against
   `firmware/SHA256SUMS.txt`.
2. Copy it to the top of the SD card and rename it to **`update.upt`**.
3. Put the card in the player and run the firmware update: *System Settings → Firmware update*,
   or switch the player off, hold **Volume Up (+)** and press **Power**.
4. Afterwards, *System Settings → About* shows **V2.3 R19.1**.
5. Run *Update music library* once, so the library clean-up, the years and the automatic playlists
   are created.

### Preparing the card on a Mac (optional)
`prepare-card.py` (Python 3, no extra packages) sets the player's clock file, removes emoji from
file and folder names (and fixes playlists that point to them), and can create the diagnostics file.
Run `python3 prepare-card.py` with the card connected. It shows what it will do and asks first.

**Recovery / going back.** The updater is a separate recovery system that no `.upt` overwrites.
If the player doesn't start properly, copy an older `.upt` (e.g. the original Cassette R12) to the
card as `update.upt`, switch the player off, hold **Volume Up (+)** and press **Power**.

## Files the firmware writes
| Where | What |
|---|---|
| SD card | `Listening stats.txt`, `.scrobbler.log`, `set-clock-done.txt`, `cassette-debug.txt` (if you created it) |
| `/data` in the player | `cassette-listens.log` (one line per listen), `cassette-resume.cfg`, `cassette-playlists.cfg` |
| Music database | tables `CASSETTE_LISTEN`, `CASSETTE_ADDED`, `CASSETTE_AUTO`, `CASSETTE_STATE`, `CASSETTE_ALBUM_ORIG` (album names from the tags, for Album years) |

Your music files are never changed.

## How it works
The player app (`/usr/bin/hiby_player`, MIPS32) is patched in place. A small add-on written in C
(`addon/`) is loaded at `0x900000`, and individual instructions in the player are redirected to it.
`tools/patch_player.py` lists every patch site and checks the original instruction before changing it.
Everything else in the firmware image is byte-identical to Cassette R12, which the image builder verifies.

| Folder | Contents |
|---|---|
| `addon/` | the add-on (menu, playlists, library clean-up, stats, artist view, queue, album years, automatic playlists, song menu, …) |
| `tools/` | add-on build, player patcher, image builder (Docker), R11 regression runner |
| `tests/` | emulator tests: the player's own code runs in Unicorn with the add-on, against models of the file system, database and UI |
| `toolchain/` | `sqlrun`, a SQLite 3.12.2 test driver (the player's SQLite version) |
| `firmware/` | the R19.1 update file and its checksum |
| `prepare-card.py` | the Mac card helper (clock, emoji file names, diagnostics) |
| `validation/` | test and image-verification output for this build |

### Build from source
Needs Python 3 with `pyelftools capstone unicorn==2.1.4 ziglang==0.16.0 Pillow ubi_reader==0.8.16`,
plus Docker. You also need the original **Cassette R12** update file and its `source/r11-source`,
from the original author's repository.
```sh
python tools/stock.py <R12 rootfs>/usr/bin/hiby_player tools/r11-patches.json build/hiby_player.stock
PYTHON=python tools/build_addon.sh
python tools/patch_player.py build/hiby_player.stock build/cassette.elf build/hiby_player --json build/patches.json
python tests/run_tests.py <R12 package>/source/r11-source        # needs toolchain/sqlrun, see toolchain/README.md
tools/docker-build.sh <path>/H2-V2.3-Cassette-R12-EXPERIMENTAL.upt R19.1
```

## Credits and licence
- **Cassette R11/R12:** u/Valkavalhalla. This project is built on their firmware
  and add-on code.
- **DejaVu fonts:** see `FONT-LICENSE.txt`.
- The stock firmware inside the `.upt` belongs to HIFI WALKER / HiBy.

There's no licence for this code yet, because the original Cassette release has none.
