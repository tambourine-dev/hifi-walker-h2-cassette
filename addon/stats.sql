-- R15 listening statistics. Executed on the UI thread (addon/stats.h) after new listens were
-- imported into CASSETTE_LISTEN, after a library scan, or after the clock was set; tools/gen_library_sql.py
-- turns it into addon/stats_sql.h. Must run on SQLite 3.12.2 (no window functions, no row values,
-- no outer columns in a subquery's ORDER BY). Produces temp tables that the C code reads:
--   c_scrob(r, line)        Last.fm lines (Rockbox .scrobbler.log format) for listens not yet exported
--   c_report(seq, line)     the text report "Listening stats.txt"
--   c_lists(list, ord)      auto-playlists to (re)write, c_pl(list, pos, mr) their tracks (MEDIA_TABLE rowid)
-- "now" comes from temp.c_now if the caller filled it (tests), else from the system clock.

CREATE TABLE IF NOT EXISTS main.CASSETTE_LISTEN(ts INT, clock_ok INT, path TEXT COLLATE NOCASE,
  name TEXT COLLATE NOCASE, album TEXT COLLATE NOCASE, artist TEXT COLLATE NOCASE, genre TEXT COLLATE NOCASE,
  ck_id INT, dur INT, sent INT);
CREATE TABLE IF NOT EXISTS main.CASSETTE_ADDED(path TEXT COLLATE NOCASE PRIMARY KEY, added INT);
CREATE TABLE IF NOT EXISTS main.CASSETTE_AUTO(name TEXT COLLATE NOCASE PRIMARY KEY);
-- R18: album names the firmware changed (kind S: same-name albums kept apart, Y: "Album years" setting),
-- new -> the name in the tags. Stats ignore the year suffix; the Last.fm log gets the name in the tags.
CREATE TABLE IF NOT EXISTS main.CASSETTE_ALBUM_ORIG(new TEXT COLLATE NOCASE PRIMARY KEY, old TEXT, kind TEXT);
CREATE TEMP TABLE IF NOT EXISTS c_now(t INT);
-- c_opt(scan): 1 after a library scan or a restart (filled by stats.h; tests fill it). "Recently added" only
-- changes then, so it is rebuilt only then (R15.2: it was the slowest part of every refresh).
CREATE TEMP TABLE IF NOT EXISTS c_opt(scan INT);
INSERT INTO c_now SELECT CAST(strftime('%s','now') AS INT) WHERE NOT EXISTS (SELECT 1 FROM c_now);

DROP TABLE IF EXISTS temp.c_scrob;
DROP TABLE IF EXISTS temp.c_l;
DROP TABLE IF EXISTS temp.c_s;
DROP TABLE IF EXISTS temp.c_top;
DROP TABLE IF EXISTS temp.c_per;
DROP TABLE IF EXISTS temp.c_report;
DROP TABLE IF EXISTS temp.c_pl;
DROP TABLE IF EXISTS temp.c_lists;
DROP TABLE IF EXISTS temp.c_np;
DROP TABLE IF EXISTS temp.c_mp;

-- R15.1: MEDIA_TABLE has no index on path or title, so every lookup by path or title scanned the whole
-- library (minutes on the player with a year of listens). c_mp is an indexed copy of what the lookups need,
-- in the order the old lookups preferred (cue_id, rowid).
-- Text is stored without the hidden NUL the player appends (see library.sql), so it matches listen paths and prints whole.
CREATE TEMP TABLE c_mp(path TEXT COLLATE NOCASE, name TEXT COLLATE NOCASE, artist TEXT COLLATE NOCASE, child INT, r INT,
  album TEXT COLLATE NOCASE, genre TEXT COLLATE NOCASE, ck_id INT);
INSERT INTO c_mp SELECT substr(path,1,length(path)), substr(name,1,length(name)), ifnull(substr(artist,1,length(artist)),''),
  has_child_file, rowid, ifnull((SELECT o.old FROM main.CASSETTE_ALBUM_ORIG o WHERE o.kind='Y' AND o.new=substr(album,1,length(album))),
  substr(album,1,length(album))), substr(genre,1,length(genre)), ck_id
  FROM main.MEDIA_TABLE ORDER BY cue_id, rowid;
CREATE INDEX temp.c_mp_p ON c_mp(path);
CREATE INDEX temp.c_mp_n ON c_mp(name, artist);

-- 1. Tags of new listens, from the library at the time of listening (they stay if the file moves later).
UPDATE main.CASSETTE_LISTEN SET
  name=(SELECT c.name FROM c_mp c WHERE c.path=CASSETTE_LISTEN.path ORDER BY c.rowid LIMIT 1),
  album=(SELECT c.album FROM c_mp c WHERE c.path=CASSETTE_LISTEN.path ORDER BY c.rowid LIMIT 1),
  artist=(SELECT c.artist FROM c_mp c WHERE c.path=CASSETTE_LISTEN.path ORDER BY c.rowid LIMIT 1),
  genre=(SELECT c.genre FROM c_mp c WHERE c.path=CASSETTE_LISTEN.path ORDER BY c.rowid LIMIT 1),
  ck_id=(SELECT c.ck_id FROM c_mp c WHERE c.path=CASSETTE_LISTEN.path ORDER BY c.rowid LIMIT 1)
  WHERE name IS NULL AND path IN (SELECT path FROM c_mp);
-- Not in the library (played from folder browsing before a scan): file name without extension.
UPDATE main.CASSETTE_LISTEN SET
  name=substr(path,length(rtrim(path,replace(path,'\','')))+1), album='', artist='', genre='', ck_id=0
  WHERE name IS NULL;
UPDATE main.CASSETTE_LISTEN SET name=substr(rtrim(name,replace(name,'.','')),1,length(rtrim(name,replace(name,'.','')))-1)
  WHERE album='' AND artist='' AND path LIKE '%' || name AND instr(name,'.')>0;

-- 2. Last.fm export. Rockbox format, one line per listen: artist, album, title, track number,
--    length in seconds, L (listened), start time (player clock, local time), MusicBrainz id (empty).
--    Listens without a set clock or without an artist are never exported (sent=2).
UPDATE main.CASSETTE_LISTEN SET sent=2 WHERE sent=0 AND (clock_ok=0 OR ifnull(artist,'')='');
CREATE TEMP TABLE c_scrob AS
  SELECT rowid AS r,
    replace(artist,char(9),' ')||char(9)||replace(ifnull((SELECT o.old FROM main.CASSETTE_ALBUM_ORIG o WHERE o.new=CASSETTE_LISTEN.album),ifnull(album,'')),char(9),' ')||char(9)||replace(name,char(9),' ')||char(9)||
    CASE WHEN ck_id>0 THEN ck_id ELSE '' END||char(9)||(dur/1000)||char(9)||'L'||char(9)||ts||char(9) AS line
  FROM main.CASSETTE_LISTEN WHERE sent=0 ORDER BY ts, rowid;

-- 3. Counts per period: months ('2026-12'), years ('2026') and 'all' (since R15 was installed).
--    Months and years use only listens with a set clock; 'all' uses every listen.
CREATE TEMP TABLE c_l AS
  SELECT ts, clock_ok, name, ifnull(album,'') AS album, ifnull(artist,'') AS artist, ifnull(genre,'') AS genre, path,
    strftime('%Y-%m',ts,'unixepoch') AS mon, strftime('%Y',ts,'unixepoch') AS yr
  FROM main.CASSETTE_LISTEN;
-- c_s(p, kind, k1, k2, n, last): kind S = song (title, artist), A = artist, B = album (album, artist), G = genre.
CREATE TEMP TABLE c_s(p TEXT, kind TEXT, k1 TEXT COLLATE NOCASE, k2 TEXT COLLATE NOCASE, n INT, last INT);
INSERT INTO c_s SELECT mon, 'S', name, artist, COUNT(*), MAX(ts) FROM c_l WHERE clock_ok=1 GROUP BY mon, name, artist;
INSERT INTO c_s SELECT yr,  'S', name, artist, COUNT(*), MAX(ts) FROM c_l WHERE clock_ok=1 GROUP BY yr, name, artist;
INSERT INTO c_s SELECT 'all','S', name, artist, COUNT(*), MAX(ts) FROM c_l GROUP BY name, artist;
INSERT INTO c_s SELECT mon, 'A', artist, '', COUNT(*), MAX(ts) FROM c_l WHERE clock_ok=1 AND artist<>'' GROUP BY mon, artist;
INSERT INTO c_s SELECT yr,  'A', artist, '', COUNT(*), MAX(ts) FROM c_l WHERE clock_ok=1 AND artist<>'' GROUP BY yr, artist;
INSERT INTO c_s SELECT 'all','A', artist, '', COUNT(*), MAX(ts) FROM c_l WHERE artist<>'' GROUP BY artist;
INSERT INTO c_s SELECT mon, 'B', album, MAX(artist), COUNT(*), MAX(ts) FROM c_l WHERE clock_ok=1 AND album<>'' GROUP BY mon, album;
INSERT INTO c_s SELECT yr,  'B', album, MAX(artist), COUNT(*), MAX(ts) FROM c_l WHERE clock_ok=1 AND album<>'' GROUP BY yr, album;
INSERT INTO c_s SELECT 'all','B', album, MAX(artist), COUNT(*), MAX(ts) FROM c_l WHERE album<>'' GROUP BY album;
INSERT INTO c_s SELECT mon, 'G', genre, '', COUNT(*), MAX(ts) FROM c_l WHERE clock_ok=1 AND genre<>'' GROUP BY mon, genre;
INSERT INTO c_s SELECT yr,  'G', genre, '', COUNT(*), MAX(ts) FROM c_l WHERE clock_ok=1 AND genre<>'' GROUP BY yr, genre;
INSERT INTO c_s SELECT 'all','G', genre, '', COUNT(*), MAX(ts) FROM c_l WHERE genre<>'' GROUP BY genre;
CREATE INDEX temp.c_s_k ON c_s(p, kind, n, last);
CREATE INDEX temp.c_l_ts ON c_l(ts);
-- Top 25 songs and top 5 of everything else per period, ranked by listens, then most recent listen.
CREATE TEMP TABLE c_top(p TEXT, kind TEXT, k1 TEXT COLLATE NOCASE, k2 TEXT COLLATE NOCASE, n INT, last INT, pos INT);
@TOP S 50
@TOP A 5
@TOP B 5
@TOP G 5

-- 4. Text report: each year (newest first), followed by its months, then "Since install".
CREATE TEMP TABLE c_per AS
  SELECT DISTINCT p, CASE WHEN p='all' THEN 'X' WHEN length(p)=4 THEN 'Y' ELSE 'M' END AS kind FROM c_s;
CREATE TEMP TABLE c_report(seq INTEGER PRIMARY KEY, line TEXT);
INSERT INTO c_report(line) SELECT 'H2 Cassette listening stats, updated '||strftime('%Y-%m-%d %H:%M',(SELECT t FROM c_now),'unixepoch');
INSERT INTO c_report(line) SELECT 'Counted since R15 was installed. A listen is half of a song or 4 minutes, whichever comes first.';
INSERT INTO c_report(line) SELECT 'Months and years need the player''s clock to be set (see set-clock.txt in the README).';
INSERT INTO c_report(line)
  SELECT line FROM (
    -- (year, period kind: year 0 / month 1 / since install 2, period, category, position, text)
    SELECT CASE WHEN p.kind='X' THEN '0000' ELSE substr(p.p,1,4) END AS y, CASE p.kind WHEN 'Y' THEN 0 WHEN 'M' THEN 1 ELSE 2 END AS yk,
      p.p AS pp, 0 AS sk, 0 AS pos,
      char(10)||'== '||CASE p.kind WHEN 'X' THEN 'Since install' WHEN 'Y' THEN p.p ELSE
        CASE substr(p.p,6,2) WHEN '01' THEN 'January' WHEN '02' THEN 'February' WHEN '03' THEN 'March' WHEN '04' THEN 'April'
          WHEN '05' THEN 'May' WHEN '06' THEN 'June' WHEN '07' THEN 'July' WHEN '08' THEN 'August' WHEN '09' THEN 'September'
          WHEN '10' THEN 'October' WHEN '11' THEN 'November' ELSE 'December' END||' '||substr(p.p,1,4) END
      ||' ('||(SELECT SUM(n) FROM c_s s WHERE s.p=p.p AND s.kind='S')
      ||CASE WHEN (SELECT SUM(n) FROM c_s s WHERE s.p=p.p AND s.kind='S')=1 THEN ' listen) ==' ELSE ' listens) ==' END AS line
    FROM c_per p
    UNION ALL
    SELECT CASE WHEN p.kind='X' THEN '0000' ELSE substr(p.p,1,4) END, CASE p.kind WHEN 'Y' THEN 0 WHEN 'M' THEN 1 ELSE 2 END, p.p,
      c.sk, 0, c.title
    FROM c_per p JOIN (SELECT 'S' AS kind, 1 AS sk, 'Top songs' AS title UNION ALL SELECT 'A', 2, 'Top artists'
                       UNION ALL SELECT 'B', 3, 'Top albums' UNION ALL SELECT 'G', 4, 'Top genres') c
      ON EXISTS (SELECT 1 FROM c_top t WHERE t.p=p.p AND t.kind=c.kind)
    UNION ALL
    SELECT CASE WHEN p.kind='X' THEN '0000' ELSE substr(p.p,1,4) END, CASE p.kind WHEN 'Y' THEN 0 WHEN 'M' THEN 1 ELSE 2 END, p.p,
      CASE t.kind WHEN 'S' THEN 1 WHEN 'A' THEN 2 WHEN 'B' THEN 3 ELSE 4 END, t.pos,
      '  '||t.pos||'. '||t.k1||CASE WHEN t.k2<>'' THEN ' - '||t.k2 ELSE '' END||' ('||t.n||')'
    FROM c_per p JOIN c_top t ON t.p=p.p AND t.pos<=5
  ) ORDER BY y DESC, yk, pp DESC, sk, pos;

-- 5. Auto-playlists. c_pl(list, pos, mr): mr is the MEDIA_TABLE row to play; playlists keep c_pl's row order.
CREATE TEMP TABLE c_pl(list TEXT, pos INT, mr INT);
-- Top songs per month and year (up to 25) and "Most played" (up to 50, since install). A song is found
-- in the library by title and artist, preferring the file that was played last.
INSERT INTO c_pl
  SELECT CASE WHEN t.p='all' THEN 'Most played' ELSE 'Top songs - '||CASE WHEN length(t.p)=4 THEN t.p ELSE
      CASE substr(t.p,6,2) WHEN '01' THEN 'January' WHEN '02' THEN 'February' WHEN '03' THEN 'March' WHEN '04' THEN 'April'
        WHEN '05' THEN 'May' WHEN '06' THEN 'June' WHEN '07' THEN 'July' WHEN '08' THEN 'August' WHEN '09' THEN 'September'
        WHEN '10' THEN 'October' WHEN '11' THEN 'November' ELSE 'December' END||' '||substr(t.p,1,4) END END,
    t.pos,
    ifnull((SELECT c.r FROM c_mp c WHERE c.path=(SELECT l.path FROM c_l l WHERE l.ts=t.last AND l.name=t.k1 AND l.artist=t.k2 LIMIT 1)
             AND c.name=t.k1 ORDER BY c.rowid LIMIT 1),
           (SELECT c.r FROM c_mp c WHERE c.name=t.k1 AND c.artist=t.k2 AND c.child=0 ORDER BY c.r LIMIT 1))
  FROM c_top t WHERE t.kind='S' AND t.pos<=CASE WHEN t.p='all' THEN 50 ELSE 25 END ORDER BY t.p, t.pos;
DELETE FROM c_pl WHERE mr IS NULL;
-- Never played: every library track (not CUE) whose title and artist were never listened to, in folder order.
CREATE TEMP TABLE c_np AS SELECT DISTINCT name, artist FROM c_l;
CREATE INDEX temp.c_np_k ON c_np(name, artist);
INSERT INTO c_pl SELECT 'Never played', 0, m.r FROM c_mp m
  WHERE m.child=0 AND NOT EXISTS (SELECT 1 FROM c_np n WHERE n.name=m.name AND n.artist=m.artist)
  ORDER BY m.path;
-- Recently added: the 100 newest files (file date on the card), newest folder first, tracks in folder order.
-- R15.1: look each library file up in CASSETTE_ADDED by its primary key (MEDIA_TABLE has no index on path),
-- and rank folders among the 100 chosen files only; the R15 version took minutes on the player.
DROP TABLE IF EXISTS temp.c_ra;
CREATE TEMP TABLE c_ra AS SELECT r, path, added, rtrim(path,replace(path,'\','')) AS dir FROM (
  SELECT m.r AS r, m.path AS path, a.added AS added
  FROM c_mp m CROSS JOIN main.CASSETTE_ADDED a ON a.path=m.path
  WHERE m.child=0 AND EXISTS (SELECT 1 FROM c_opt WHERE scan=1)
  ORDER BY a.added DESC, m.path LIMIT 100);
INSERT INTO c_pl SELECT 'Recently added', 0, r FROM c_ra x
  ORDER BY (SELECT MAX(y.added) FROM c_ra y WHERE y.dir=x.dir) DESC, x.dir, x.path;
CREATE INDEX temp.c_pl_l ON c_pl(list);
CREATE TEMP TABLE c_lists AS SELECT list, MIN(rowid) AS ord FROM c_pl GROUP BY list;
DELETE FROM c_now;
