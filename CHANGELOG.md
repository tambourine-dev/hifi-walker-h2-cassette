# Changelog

Release notes for every version since R13, newest first. Sections such as "Install and check"
further down were written for the release they belong to; the current instructions are in README.md.

## R19.1 — menu icons, song menu in playlists

Built 2026-12-15 on R19. Confirmed on the player. It contains everything in R14 to R19.

- **Main menu icons fixed.** Since R13, each small icon in the main menu list was one row off (the
  folder was next to Music Library, the sliders next to File Explorer, and so on). Each item now
  has its own icon: Music Library ♪, File Explorer folder, Music Settings sliders, System Settings cogs.
- **Song menu inside a playlist**, the same as in the library song lists (R17):
  - **M** on a song opens **Add to queue** / **Add to List** / **Delete**. Play, Add to Favorites and
    Remove From Favorites left this menu: OK plays the song, and favourites are in the now-playing
    screen's M menu.
  - **Holding OK** on a song adds it to the queue ("Added to queue (n)").
  - **Add to List** opens the player's add-to-playlist screen. After adding, and on Back, you return
    to the playlist on the same song. This also works with "create new playlist" there.
  - **Delete** is the player's own: it asks first, then removes the song from the playlist.

Notes:
- After "create new playlist", the playlist list may come back on its first row. The stock firmware
  does the same from the library.
- cassette-debug.txt has a "playlist song menu" line.

## R19 — menu names and Automatic Playlists

Built 2026-12-15 on R18.2. Confirmed on the player, apart from the icons fixed in R19.1.

- **Main menu names:** Category → **Music Library**, Explorer → **File Explorer**, Settings →
  **Music Settings**, System Settings stays. The Music Library screen is titled "Music Library".
  These are English names; with another language the player's own translations stay.
- **Music Library → Automatic Playlists** (replaces the Recently Played row):
  - **Recently Played**: the player's own history list, as before;
  - **Recently Added**: the 100 newest files;
  - **Never Played**;
  - **Top Songs**: **All time**, then each year followed by its months, newest first
    (2027, December 2027 … January 2027, 2026, December 2026 …).
- **Playlist** now lists only your own playlists, and so does Add to playlist. The automatic
  playlists are the same as before. They have only moved and look a bit tidier on screen.
- Back goes one level up: Top Songs → Automatic Playlists → Music Library.

## R18.2 — "Album years" moved to Settings

Built 2026-12-15. Confirmed on the player.

The **Album years Off/On** row is now the last row of **Settings** (Music Settings since R19), right
after **Cassette animation**. System Settings is back to its original rows. The setting is kept.

## R18.1 — years in the library

Built 2026-12-15. Confirmed on the player.

The stock library scan never stores the year tag, so every song had year 0, same-name albums from
different years stayed one album, and Album years had nothing to show. R18.1 makes the scan read the
year the same way the playing screen does (`DATE=1990`, `DATE=2017-05-05`, or a number).

**After installing, run *Update music library* once** so every song gets its year.

## R18 — "Album years", prepare-card.py

Built 2026-12-15 on R17.

- **Album years** (R18.2: in Settings). When it's on, every album whose tracks have a year is listed
  as `Name (Year)`, e.g. `Souvlaki (1993)`, in Albums, the Artist view, Favourites and the playing
  screen. Switching it off restores the names exactly. The setting is applied again after every
  library update. Listening stats and `.scrobbler.log` always use the album name from the tags.
- **`prepare-card.py`** (macOS, Python 3): run `python3 prepare-card.py` with the SD card connected.
  It shows what it will do and asks before changing anything:
  1. writes `set-clock.txt` with the Mac's time (the player sets its clock from it);
  2. removes emoji and other characters beyond U+FFFF from **file and folder names** (tags are not
     touched, so titles still show them);
  3. updates `.m3u`/`.m3u8` entries pointing to renamed files;
  4. `--debug-report` also creates an empty `cassette-debug.txt`.

  Why: the player's Linux 3.10 exFAT driver turns each half of an emoji in a file name into `_`, so
  the player cannot open such a file. No change to the player program can fix that. Emoji inside
  tags display fine.
- More lines in cassette-debug.txt: album years, and albums with the same name in several folders.

## R17 — play queue

Built 2026-12-14 on R16.1. Confirmed on the player. It contains everything in R14 to R16.1.

In the library song lists (Artist → album / All tracks, Albums, Songs, Genres, Recent, Favourites):
- **M** on a song opens its menu, now **Add to queue** / **Add to playlist**. (Add/remove favourites
  left this menu: use the M menu on the now-playing screen.) The Favourites list keeps its own menu.
- **Holding** a song's button adds it to the queue directly. In the All songs list, holding M still
  opens the letter jump.
- A short message confirms it: "Added to queue (3)" = 3 songs waiting. Up to 50 songs.

Queued songs play after the current song, in the order you added them; then the list continues
where it was (in order, repeat, repeat one and shuffle all keep working as before).
**Previous** during a queued song goes back to the song that was playing before the queue.
The queue isn't kept when the player is switched off.

Notes:
- Nothing in the library or the player's lists changes; the queue lives in memory.
- cassette-debug.txt has a "play queue" line (added / played / waiting).
- If it misbehaves, reinstall R16.1 (H2-V2.3-Cassette-R16.1-EXPERIMENTAL), or use the recovery
  (player off, hold Volume Up, press Power).

## R16.1

Built 2026-12-14. Fixes R16's Artist → albums list after the first test on the player. Confirmed on the player.

## Fixed in R16.1
- **"All tracks" sometimes missing.** The player builds lists in one of two tables, depending on
  which one the music that's playing came from. R16 only handled one of them; R16.1 handles both.
- **The last album missing** (e.g. Stereolab showed only "All tracks"; SXTN was missing
  "Leben am Limit"). The player counts the rows before R16 added "All tracks", so the last row fell
  off. R16.1 counts again.
- **Back after playing a song went to the Album list** ("Albums/Souvlaki"). An album now opens as
  the artist's songs narrowed to that album (numbered tracks in track order, then others by title),
  so the player screen comes back to that list, and Back goes to the artist's albums.
- The Album list (Albums tab) is unchanged.

## R16

Built 2026-12-14 on R15.2.
It contains everything in R14, R15, R15.1 and R15.2.

## New in R16: Artist → "All tracks" and albums

Tapping an artist now opens a list with **All tracks** first, then that artist's albums:
- **All tracks** shows all the artist's songs, the list tapping an artist used to open.
- An **album** shows that artist's songs on that album (R16.1).
- **Back** from either goes back to the artist's albums; Back again goes to the Artist list, on the
  artist you came from.

The player's firmware already contains this albums-of-an-artist list (with its own row and title
style), but nothing opened it, and its album rows led to all of the artist's songs. R16 opens it,
adds the "All tracks" row and fixes where its rows and Back lead. No new screens or graphics.

Notes:
- The album list counts songs per album by the artist (the number shown next to an album), and
  tapping an album shows only that artist's songs on it (R16.1; in R16 a compilation showed all artists).
- Long-pressing an album in this list opens the player's usual options; that hasn't been tried yet.
  Use it with care until it has been tested.
- If tapping an artist misbehaves, reinstall R15.2 (H2-V2.3-Cassette-R15.2-EXPERIMENTAL), or use
  the recovery (player off, hold Volume Up, press Power).


Built 2026-12-14 on R15.1, which was tested on the player (albums, duplicates, playlists, listening stats work).
**R15.2's changes are tested in the emulator and on a copy of the real library, not yet on the player.**

## Changed in R15.2

R15.1 on the player: going back to the main menu after listening sometimes paused for a few seconds.
The player's own timing (in `cassette-debug.txt`) showed the statistics update took 3 s.
- "Recently added" is rebuilt only after a library scan or a restart (it doesn't change otherwise).
  It was the slowest part of every update.
- A playlist that only lost songs (e.g. "Never played" after you play something) now has just those entries
  deleted, instead of all ~2,300 rows being rewritten to the player's memory after every song.
- Result on a copy of this library: the update takes 12 ms on a Mac (34 ms before), roughly half a
  second on the player.


Built 2026-12-14 on R15. **Tested in the emulator and on a copy of the real library's tags, not yet on a player.**
It contains everything in R14 and R15. No screens were added or redesigned.

## Fixed in R15.1

R15 on the player: after "Update music library" the player stayed on "Processing Data" for 5–10
minutes and then restarted. The debug report showed the scan and all the R14/R15 steps had finished;
it was the statistics update that runs when the player goes back to the home screen.

- **Freeze after a scan.** Building "Recently added" looked every file up by its path in the player's
  library table, which has no index on paths. With 2,652 tracks that took 1.3 s on a Mac, minutes on
  the player, on the thread that draws the screen. A year of listening would have made the top-song
  playlists take over a minute on a Mac (hours on the player). All lookups now go through an indexed
  copy: the whole update takes about 0.1 s on a Mac with 2,652 tracks and 5,000 listens.
- **Hidden end-of-text character.** The player stores every piece of text with an invisible NUL
  character at the end. My R14/R15 code didn't expect it:
  - R14 treated every track as its own folder. Albums with guest artists were split per artist and
    all shown under the same name ("kleine Feuer" six times, "Call Me By Your Name" nine times), and
    duplicate removal sometimes kept the playlist-folder copy and hid the album's own track
    (Souvlaki lost Alison, Machine Gun, Sing, …). Now only real same-name albums are split (on this
    library: "Slowdive (1990)" and "Slowdive (2017)"), and the album folder's copy always wins.
    "Unknown Album" is never split.
  - R15 couldn't find its own playlists ("Never played" stayed empty), would not have filled in
    artist/album for listens (so nothing would have gone to Last.fm), and kept deleting the file
    dates for "Recently added".
- The debug report (`cassette-debug.txt`) now shows how many seconds each step after a scan took,
  and how long the last statistics update took.

After installing: run **Update music library** once. That rebuilds the library and fixes the albums
the R15 scan split. The first scan with R15.1 also reads every file's date once (a few extra seconds).

## New in R15

### Set the clock (needed for monthly and yearly stats)
The player's clock has never been set (it currently says December 2014). To set it:
1. With the card in the Mac, open Terminal and run:
   `date '+%Y-%m-%d %H:%M:%S' > /Volumes/<SD card>/set-clock.txt`
   (or create `set-clock.txt` at the top of the card containing e.g. `2026-12-14 09:30`).
2. Eject, put the card in the player and switch it on. As soon as the home screen appears, the player
   sets its clock and its built-in real-time clock, and deletes `set-clock.txt`.
3. `set-clock-done.txt` on the card then says what happened (the new and the old time, and whether
   the real-time clock accepted it). If it did, the time stays set while the player is off.

The time is your Mac's local time, frozen when you wrote the file, so it ends up a few minutes behind.
That doesn't matter for monthly statistics. Repeat this whenever the clock looks wrong (e.g. after
the battery ran completely flat). Listens counted before the clock was set are moved by the same
correction, so the ones from this session land in the right month.

### Listening stats: top songs, artists, albums and genres
Every song you listen to is counted: **half of the song or 4 minutes, whichever comes first**
(the Last.fm rule; songs under 30 seconds never count). This works with the screen off.
Skipping or seeking past parts doesn't count as listening, and playing a song again counts again.
Counting starts when R15 is installed.

When you go back to the home screen, the new listens are added and these are updated:
- **Playlists** (under Playlists, like your own):
  - `Top songs - December 2026`: the 25 most played songs of each month. Months from the past stay as a record.
  - `Top songs - 2026`: the same for each year.
  - `Most played`: the top 50 since install.
- **`Listening stats.txt`** at the top of the card: for each year and each month, the top 5 songs,
  artists, albums and genres with their counts, plus the totals since install.

Months and years only include listens made while the clock was set.

### More automatic playlists
- `Recently added`: the 100 newest files on the card (by file date), newest album first, in track order.
  It is updated after each "Update music library".
- `Never played`: every song in the library you haven't listened to since R15 was installed, in folder order.

R15 only ever changes playlists it created itself. If you already have a playlist with one of these
names, yours is left alone and the automatic one is skipped.

### Last.fm: `.scrobbler.log`
Every counted listen is also written to `.scrobbler.log` at the top of the card. This is the Rockbox
format, which Last.fm upload tools understand (e.g. the web uploader at https://openscrobbler.com or
"Rockbox scrobbler" tools; choose your time zone when asked, because the log uses the player's local
time, marked `#TZ/UNKNOWN`). After uploading, delete the file; the player starts a new one.
On a Mac the file is hidden: press Cmd+Shift+. in Finder to see it. Listens made before the clock
was set, and songs without an artist tag, are never written to it.

### Long files continue where you stopped
For files of **20 minutes or longer** (podcasts, audiobooks, DJ mixes), the player remembers the
position of the 32 most recent ones. Starting one of them again continues where you left it.
Positions in the first and last minute are not kept, so finished files start from the beginning.

### Where things are stored
- `/data/cassette-listens.log`: one line per listen, inside the player. This is the raw record; the
  statistics are rebuilt from it if needed.
- `/data/cassette-resume.cfg`: positions in long files.
- Music database: tables `CASSETTE_LISTEN`, `CASSETTE_ADDED`, `CASSETTE_AUTO`, `CASSETTE_STATE`.

### Known limits
- CUE-sheet albums (one file, many tracks) are counted per file, not per track.
- On-device screens for the stats (instead of playlists plus a text file), and a Date & time menu,
  are left for the UI phase, as agreed.

### Validation
- `tests/test_stats.py`: the statistics, report, Last.fm lines and playlist contents, executed by
  **SQLite 3.12.2** (the player's version) on the player's exact tables.
- `tests/test_r15.py` runs the compiled addon in the emulator:
  - **listen counting:** half and 4-minute rules, under 30 s, seeking, pause, repeat-one;
  - **resume:** saving, continuing with the native seek calls, finished files;
  - **clock:** clock and RTC calls, and the correction of earlier listens;
  - **Last.fm and the report:** header, appending only new listens, keeping lines while the card is missing;
  - **auto-playlists:** a playlist the user made with the same name is untouched;
  - **scan and refresh:** the file dates recorded at scan, and no refresh while a scan runs;
  - **the playback loop:** the player's own message loop running with the patch.

## Patch site added in R15
| Address | Stock | Now |
|---|---|---|
| 0x432850 | `jalr lg_delay` in the player message thread (a0 = 10) | `jal listen_delay` (calls lg_delay itself) |
The home-screen hook (R13 `menu_on_create`) and the scan hook (R13 `cassette_music_update`) also run R15's code.

## New in R14: library clean-up after every scan
Runs automatically at the end of **Update music library**, in one database transaction.
It only changes the player's library database, never files on the card. If anything fails,
the whole step is undone and the reason appears in the diagnostics report.

### Duplicate tracks hidden
A track with the same title, album and artist that also exists in **another album folder**
(e.g. the Souvlaki copies inside `Playlists/Now come step into the dream/`) appears only once.
The copy kept is the one whose folder holds the most tracks of that album, so Souvlaki shows the
files from `Artists/Slowdive/Souvlaki (1993)/`. Tracks are never merged within one album folder
(two different "Interlude"s stay); disc folders such as `CD1`/`Disc 2` count as one album folder.
CUE-sheet tracks and untagged files are never touched. Playlists, folder browsing and the files
themselves are unchanged. Album/artist/genre song counts are corrected.

### Different albums with the same name are kept apart
The player groups albums by name only. Now:
- same name, different main artist per folder → `Greatest Hits (ABBA)`, `Greatest Hits (Queen)`;
- same name and artist, different years → `Slowdive (1990)`, `Slowdive (2017)`.
Compilations (folders without one dominant artist) are never split. The album list stays alphabetical.

### Favorites and Recently played follow moved files
Entries whose file is no longer in the library (folders renamed or reorganized) are pointed to
the library track with the same title and the same file name, or the same album and artist.
Entries without a clear match stay as they are. Their order is kept.

### Emoji and other characters above U+FFFF in file names and tags
The stock text converters garbled them in both directions, so files such as
`13 - DEUTSCHLAND 🇩🇪 (MIT IKKIMEL).flac` could not be opened, scanned correctly or imported.
The three converters are replaced. They're verified to give byte-identical results to the stock
code for all other text (≈5,000 random cases).

### Diagnostics report
`cassette-debug.txt` (opt-in, see R13.2) now also lists the hidden duplicates, the renamed albums
and the re-linked favorites.

### Validation
- `tests/test_library.py` runs the clean-up SQL with **SQLite 3.12.2, the player's version**
  (built from the official 2016 source as `.toolchain/sqlrun`), on a database with the player's
  exact table definitions, modeled on the device report. This caught one statement that newer
  SQLite accepts but 3.12 rejects. A 5,000-track library takes ~0.3 s on a Mac.
- `tests/test_unicode.py` compares the new converters with the stock ones in the emulator.
- `tests/test_playlists.py` checks that the clean-up runs once per successful scan with exactly
  the verified SQL, and rolls back on errors.

## New in R13.3: the real playlist-import bug
The R13.2 report from the device showed `create result: 2` for every card playlist.
The playlists already existed, and R13 had skipped them as if they were the user's own.

**Cause:** R13 keeps a list of the playlists it imported (`/data/cassette-playlists.cfg`)
so that later scans may replace them. The player's write function returns the number of
**bytes** written. R13 compared it with the number of **characters**, which is half as many
for UTF-16 names, so it thought every save failed and never kept the list. The first R13 scan
created the Antra playlists empty (the path problem R13.1 fixed). Every later scan then
skipped them as "not ours", so R13.1's fix never ran.

**Fix:**
- The save now checks bytes, so the list is kept.
- A playlist with the same name as a card playlist file that has **no entries** is taken over
  and filled. That repairs playlists left empty by R13–R13.2. A non-empty playlist with the same
  name, whether yours or one R13 filled before (e.g. *Fontaines D.C. - Romance*), is left alone.
  To have it follow its file again, delete it on the player once and rescan.

The test model had the same wrong assumption about the write function. It now models the
player's real behavior, and a test reproduces the exact state found on the device.

The diagnostics report from R13.2 is kept (opt-in via `cassette-debug.txt`).

### What the report also showed (no firmware change)
- **Duplicate album tracks:** these are not duplicate database entries. The folder
  `Playlists/Now come step into the dream/` holds its own copies of Souvlaki tracks
  (`40 - Alison.flac`, …), tagged with album *Souvlaki*. The album view groups by album name, so
  those copies show up inside the album.
- **Favorites:** the favorites point to old paths (`a:\Music\Slowdive\…`, `a:\Music\Public (Soulseek)\…`)
  that no longer exist on the card after the library was reorganized.

## New in R13.2: diagnostics report (opt-in)
Create an empty file named `cassette-debug.txt` in the **root of the SD card**.
Every **Update music library** then overwrites it with a report:
- every playlist line: where it was looked for, whether the existence check found it,
  whether the file can actually be opened (cross-check), and the native add result;
- read-only database queries: tables, song and path counts, duplicated paths with their
  IDs, Souvlaki rows, favorites vs. library, and each playlist's stored entries.

Without that file nothing is written. Only `SELECT` queries are run, and nothing is changed.
Delete the file to switch it off.

## New in R13.1

### Fix: imported playlists were empty ("no files found")
Some tools, such as Antra, write each entry relative to the folder **above** the
playlist, but save the `.m3u` **inside** the album folder:

```
Playlists/Now come step into the dream/Now come step into the dream.m3u
    Now come step into the dream/01 - little bugs.flac
```

R13 read entries only relative to the playlist's own folder, found nothing, and
created an empty playlist. R13.1 tries, in order, and takes the first file that exists:
1. the standard location (relative to the playlist's folder, or absolute as written);
2. for relative entries, each folder above the playlist, up to the card root
   (the folder that worked is tried first for the following lines);
3. the bare file name in the playlist's folder.

Playlists that already worked in R13 resolve exactly as before.

### Robustness
The import's record buffer is now explicitly aligned. In R13 it was aligned
only by chance; any change to the addon's variables could have moved it to an
odd address, which the MIPS CPU rejects.

## New in R13

### Main menu as a list
The home screen is now a vertical list in the same style as the Settings list:
the theme's list background, focus bar and gold focus text, the theme's small
icons, and the localized names from `main_menu.ini`. Works with all three themes.

- Up/down buttons and the wheel move the focus; OK opens the item; Play still
  jumps to Now Playing. All of this is the stock navigation code. Only the
  presentation changed.
- The selected item is remembered when you come back, as in stock.
- If the list images can't be loaded, the stock carousel is shown instead.

Preview, rendered from the real theme images and the emulated layout: `docs/main-menu-preview.png`

### Playlists (.m3u / .m3u8) found by the music scan
**Update music library** now also imports every `.m3u` / `.m3u8` file on the SD
card into **Playlists**, named after the file.

- Entry formats: relative to the playlist file (`Music/a.flac`, `../a.flac`),
  card-absolute (`/Music/a.flac`, `E:\Music\a.flac`), and player paths
  (`/mnt/sd_0/…`, `TF1:\…`). Forward and backslashes both work.
- Encodings: UTF-8 (with or without BOM), UTF-16 with BOM, and Latin-1/Windows-1252.
- Skipped: `#EXTM3U`/`#EXTINF` lines, URLs, blank lines, and files that don't exist.
- Ignored: hidden folders, `._` macOS files, and folders more than 10 levels deep.
- Re-scanning keeps playlists in sync: edited files are re-imported, and deleted
  files remove their playlist. Only playlists R13 imported are ever changed
  (tracked in `/data/cassette-playlists.cfg`). A playlist you made on the player
  with the same name is left alone, and that file is skipped.
- Nothing is removed if the card is missing or the scan is cancelled.
- Limits: 128 playlists, 3,000 entries per playlist, 4,000 folders walked.

### Stock bug fixed: playlists sharing contents
Stock gives a new playlist the ID *number of playlists + 1*. After you delete a
playlist that isn't the newest, the next new playlist reuses an existing ID,
and the two playlists share their song list. R13 uses *highest ID + 1*. This
applies to playlists made on the player, by HiBy Link and by the import. The
test suite shows the stock behavior colliding and R13 not.

## Install and check

For the USB-C H2 V2.3 firmware family only. Keep `H2-V2.3-Cassette-R12-EXPERIMENTAL.upt`
for rollback. Charge the battery above 50 % before any update.

**Recovery (confirmed on an H2 V2.3, 2026-12-13).** If R15 does not start or keeps
restarting, the Firmware Update menu is not reachable, because it lives in the
player app. Instead:
1. Copy the R12 `.upt` to the SD card root as `update.upt`.
2. Switch the player off, hold **Volume Up (+)** and press **Power**.
3. The stock updater starts and re-flashes R12.

This works because the updater is a separate recovery system in flash that no
`.upt` overwrites, and R15 changes only the system files.

After updating:
1. System Settings → About shows **V2.3 R15**.
2. Set the clock (see "Set the clock" above): `set-clock-done.txt` appears on the card and
   says the real-time clock was saved. Switch off and on: files the player writes (e.g. the
   stats file) now have today's date on the Mac.
3. Run **Update music library** (R14 + R15): Souvlaki shows 10 tracks; Slowdive (1990) and
   Slowdive (2017) are separate albums; favorites play again; your playlists still work;
   `Recently added` and `Never played` appear under Playlists.
4. Listen to a few songs (more than half of each), with the screen off for some of them. Go back to the
   home screen: `Top songs - December 2026`, `Top songs - 2026` and `Most played` appear,
   and `Listening stats.txt` and `.scrobbler.log` are on the card.
5. Play a file of 20+ minutes for a while, play something else, then the long file again: it continues.
6. Recheck: the home-screen list, cassette playback screen, seek preview, screen-off buttons.

If something is off, create an empty `cassette-debug.txt` on the card and run
**Update music library**; the file then contains a report (R15 adds a "listening stats" section).

Please report anything odd, especially: the list text alignment, how long the
scan takes with many folders, and playlists whose paths were not recognized.

## Validation (no physical device)
- `tests/test_menu.py`: runs the **native** launcher code (constructor, on_create, key,
  wheel and OK handlers, redraw, on_destroy, stock row text helper) with the
  addon. It checks geometry, focus sync over 23 key/wheel steps, OK targets,
  zero leaked views or images, two live launchers at once, and fallbacks.
- `tests/test_playlists.py`: runs the **native** scan worker and the native playlist
  create, add and remove code against a model SD card. It covers encodings, path
  forms, re-scan sync, a missing card, a failed scan, a cancelled scan, a corrupt
  registry, the ID fix (the negative control without the fix shows the reuse), and
  (R13.1) the Antra layout using the paths of the user's real playlists, which R13 imports empty.
- R11's own 10 regression tests pass unchanged against the R15 player.
- The image builder re-extracts the final `.upt` and compares all 1,596 files and
  2,128 paths with their metadata, verifies every UBIFS node CRC, and checks that
  kernel, bootloader and other package bytes are untouched. Only `hiby_player`
  and `product_config.ini` differ from R12. The tests also pass against the
  player extracted from the final `.upt`.

The framework, file system and database are modeled at their API boundaries.
This is not a full player emulator.

## Rebuild
Needs Python 3 with `pyelftools capstone unicorn==2.1.4 ziglang==0.16.0 Pillow ubi_reader==0.8.16`, plus Docker.
```sh
python tools/stock.py <R12 rootfs>/usr/bin/hiby_player tools/r11-patches.json build/hiby_player.stock
PYTHON=python tools/build_addon.sh
python tools/patch_player.py build/hiby_player.stock build/cassette.elf build/hiby_player --json build/patches.json
python tests/run_tests.py <R12 package>/source/r11-source
tools/docker-build.sh <path>/H2-V2.3-Cassette-R12-EXPERIMENTAL.upt R15
```
`tools/stock.py` rebuilds the stock V2.3 player from R12's player by undoing R11's
declared patches. Re-applying R11's patches reproduces R12's player byte-for-byte.

## Patch sites added in R13
| Address | Stock | Now |
|---|---|---|
| 0x444bac/b0 | launcher on_create 0x4451e0 | `menu_on_create` |
| 0x444bb8/bc | launcher on_destroy 0x444c60 | `menu_on_destroy` |
| 0x444ef8, 0x445b50 | `bal` redraw 0x444d80 | `jal menu_redraw` |
| 0x4c12a0 | `jalr lg_music_update` | `jal cassette_music_update` |
| 0x43a20c | `jalr lg_get_record_count_in_table` | `jal playlist_max_id` |

Source: `addon/menu.h`, `addon/playlists.h` (the rest of `addon/` is unchanged from R11).
