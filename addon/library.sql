-- R14 library tidy-up (addon/library.h runs this after every successful "Update music library").
-- One transaction on the player's own database connection. Written for SQLite 3.12.2 (the
-- player's version): no window functions, no row values, no UPSERT.
-- Only plain files are considered (has_child_file=0, cue_id=-1); CUE tracks are never touched.
-- Nothing is ever deleted from the card. Temp tables c_* stay until the next run so the
-- diagnostics report can show what was changed.
DROP TABLE IF EXISTS temp.c_t;
DROP TABLE IF EXISTS temp.c_dir;
DROP TABLE IF EXISTS temp.c_score;
DROP TABLE IF EXISTS temp.c_del;
DROP TABLE IF EXISTS temp.c_cnt;
DROP TABLE IF EXISTS temp.c_m;
DROP TABLE IF EXISTS temp.c_g;
DROP TABLE IF EXISTS temp.c_split;
DROP TABLE IF EXISTS temp.c_ren;
DROP TABLE IF EXISTS temp.c_newalb;
DROP TABLE IF EXISTS temp.c_ab;
DROP TABLE IF EXISTS temp.c_miss;
DROP TABLE IF EXISTS temp.c_cand;
DROP TABLE IF EXISTS temp.c_fav;

-- Every plain track with its folder (dir, with trailing '\') and its album folder (adir):
-- a disc subfolder such as "CD1" or "Disc 2" counts as its parent folder.
CREATE TEMP TABLE c_t(r INTEGER PRIMARY KEY, path TEXT COLLATE NOCASE, name TEXT COLLATE NOCASE,
  album TEXT COLLATE NOCASE, artist TEXT COLLATE NOCASE, genre TEXT COLLATE NOCASE, year INT,
  dir TEXT COLLATE NOCASE, adir TEXT COLLATE NOCASE, base TEXT COLLATE NOCASE);
-- R15.1: text the player writes ends in a hidden NUL character (it binds strings with their terminator).
-- rtrim() stops reading its character list at that NUL, so folders are computed from substr(x,1,length(x)),
-- which is the text before the NUL (length() and substr() stop there).
INSERT INTO c_t(r,path,name,album,artist,genre,year,dir)
  SELECT rowid,path,name,album,artist,genre,year,
    rtrim(substr(path,1,length(path)),replace(substr(path,1,length(path)),'\',''))
  FROM main.MEDIA_TABLE WHERE has_child_file=0 AND cue_id=-1;
UPDATE c_t SET base=substr(path,length(dir)+1);
CREATE TEMP TABLE c_dir(dir TEXT COLLATE NOCASE PRIMARY KEY, adir TEXT COLLATE NOCASE);
INSERT OR IGNORE INTO c_dir
  SELECT dir, CASE WHEN length(p)>length(par) AND length(p)-length(par)<=8
                    AND substr(p,-1) BETWEEN '0' AND '9'
                    AND (substr(p,length(par)+1) LIKE 'cd%' OR substr(p,length(par)+1) LIKE 'disc%'
                         OR substr(p,length(par)+1) LIKE 'disk%')
                   THEN par ELSE dir END
  FROM (SELECT dir, p, rtrim(p,replace(p,'\','')) AS par
        FROM (SELECT DISTINCT dir, substr(dir,1,length(dir)-1) AS p FROM c_t));
UPDATE c_t SET adir=(SELECT adir FROM c_dir WHERE c_dir.dir=c_t.dir);
CREATE INDEX temp.c_t_key ON c_t(name,album);
CREATE INDEX temp.c_t_path ON c_t(path);
CREATE INDEX temp.c_t_aa ON c_t(album,adir);

-- 1. Duplicate tracks: same title, album and artist in DIFFERENT album folders (for example a
--    copy inside a playlist folder). Keep the copy whose album folder holds the most tracks of
--    that album (ties: the oldest library row). Tracks in the same album folder are never touched.
CREATE TEMP TABLE c_score(adir TEXT COLLATE NOCASE, album TEXT COLLATE NOCASE, n INT, PRIMARY KEY(adir,album));
INSERT INTO c_score SELECT adir, album, COUNT(*) FROM c_t WHERE album IS NOT NULL GROUP BY adir, album;
CREATE TEMP TABLE c_del(r INTEGER PRIMARY KEY, path TEXT, name TEXT, album TEXT, artist TEXT, genre TEXT);
INSERT INTO c_del
  SELECT d.r, d.path, d.name, d.album, d.artist, d.genre
  FROM c_t d JOIN c_score s ON s.adir=d.adir AND s.album=d.album
  WHERE length(d.name)>0 AND length(d.album)>0 AND EXISTS (
    SELECT 1 FROM c_t o JOIN c_score so ON so.adir=o.adir AND so.album=o.album
    WHERE o.name=d.name AND o.album=d.album AND o.artist IS d.artist AND o.adir<>d.adir
      AND (so.n>s.n OR (so.n=s.n AND o.r<d.r)));
-- Song counts shown for albums/artists/genres (cn) are corrected only where cn equalled the
-- number of library rows before, i.e. where cn is known to be that count.
CREATE TEMP TABLE c_cnt(kind INT, val TEXT COLLATE NOCASE, before INT, PRIMARY KEY(kind,val));
INSERT OR IGNORE INTO c_cnt SELECT 1, album, (SELECT COUNT(*) FROM main.MEDIA_TABLE x WHERE x.album=c_del.album) FROM c_del;
INSERT OR IGNORE INTO c_cnt SELECT 2, artist, (SELECT COUNT(*) FROM main.MEDIA_TABLE x WHERE x.artist=c_del.artist) FROM c_del;
INSERT OR IGNORE INTO c_cnt SELECT 3, genre, (SELECT COUNT(*) FROM main.MEDIA_TABLE x WHERE x.genre=c_del.genre) FROM c_del;
DELETE FROM main.MEDIA_TABLE WHERE rowid IN (SELECT r FROM c_del);
UPDATE main.ALBUM_TABLE SET cn=(SELECT COUNT(*) FROM main.MEDIA_TABLE x WHERE x.album=ALBUM_TABLE.album)
  WHERE EXISTS (SELECT 1 FROM c_cnt c WHERE c.kind=1 AND c.val=ALBUM_TABLE.album AND c.before=ALBUM_TABLE.cn);
UPDATE main.ARTIST_TABLE SET cn=(SELECT COUNT(*) FROM main.MEDIA_TABLE x WHERE x.artist=ARTIST_TABLE.artist)
  WHERE EXISTS (SELECT 1 FROM c_cnt c WHERE c.kind=2 AND c.val=ARTIST_TABLE.artist AND c.before=ARTIST_TABLE.cn);
UPDATE main.GENRE_TABLE SET cn=(SELECT COUNT(*) FROM main.MEDIA_TABLE x WHERE x.genre=GENRE_TABLE.genre)
  WHERE EXISTS (SELECT 1 FROM c_cnt c WHERE c.kind=3 AND c.val=GENRE_TABLE.genre AND c.before=GENRE_TABLE.cn);

-- 2. Different albums with the same name. Per album folder: its main artist (most tracks) and
--    year. An album name is split when its folders have different main artists (each folder
--    dominated by one artist, so compilations are never split) -> "Name (Artist)", otherwise
--    when they have different, known years -> "Name (Year)".
CREATE TEMP TABLE c_m(album TEXT COLLATE NOCASE, adir TEXT COLLATE NOCASE, artist TEXT COLLATE NOCASE, n INT);
INSERT INTO c_m SELECT album, adir, artist, COUNT(*) FROM c_t
  WHERE r NOT IN (SELECT r FROM c_del) AND length(album)>0 AND substr(album,1,length(album))<>'Unknown Album' GROUP BY album, adir, artist;
CREATE TEMP TABLE c_g(album TEXT COLLATE NOCASE, adir TEXT COLLATE NOCASE, total INT, top INT,
  main TEXT COLLATE NOCASE, yr INT, PRIMARY KEY(album,adir));
CREATE INDEX temp.c_m_aa ON c_m(album,adir);
INSERT INTO c_g SELECT album, adir, SUM(n), MAX(n), NULL, NULL FROM c_m GROUP BY album, adir;
UPDATE c_g SET
  main=(SELECT artist FROM c_m WHERE c_m.album=c_g.album AND c_m.adir=c_g.adir ORDER BY n DESC, artist LIMIT 1),
  yr=(SELECT MAX(ifnull(year,0)) FROM c_t WHERE c_t.album=c_g.album AND c_t.adir=c_g.adir AND c_t.r NOT IN (SELECT r FROM c_del));
CREATE TEMP TABLE c_split(album TEXT COLLATE NOCASE PRIMARY KEY, mode INT);
INSERT INTO c_split SELECT album, 1 FROM c_g GROUP BY album
  HAVING COUNT(*)>1 AND COUNT(DISTINCT main)>1 AND MIN(top*2>=total)=1 AND MIN(length(ifnull(main,''))>0)=1;
INSERT OR IGNORE INTO c_split SELECT album, 2 FROM c_g GROUP BY album
  HAVING COUNT(*)>1 AND COUNT(DISTINCT main)=1 AND COUNT(DISTINCT yr)>1 AND MIN(ifnull(yr,0)>0)=1;
CREATE TEMP TABLE c_ren(r INTEGER PRIMARY KEY, old TEXT COLLATE NOCASE, new TEXT COLLATE NOCASE);
INSERT INTO c_ren
  SELECT t.r, t.album, CASE s.mode WHEN 1 THEN substr(g.album,1,length(g.album))||' ('||substr(g.main,1,length(g.main))||')'
    ELSE substr(g.album,1,length(g.album))||' ('||g.yr||')' END
    -- keep the hidden NUL at the end, as the player's own queries bind names with it
    ||CASE WHEN length(CAST(g.album AS BLOB))>length(CAST(substr(g.album,1,length(g.album)) AS BLOB)) THEN char(0) ELSE '' END
  FROM c_t t JOIN c_split s ON s.album=t.album JOIN c_g g ON g.album=t.album AND g.adir=t.adir
  WHERE t.r NOT IN (SELECT r FROM c_del);
UPDATE main.MEDIA_TABLE SET album=(SELECT new FROM c_ren WHERE c_ren.r=MEDIA_TABLE.rowid)
  WHERE rowid IN (SELECT r FROM c_ren);
-- R18: remember the name in the tags, for the Last.fm log (stats.sql).
CREATE TABLE IF NOT EXISTS main.CASSETTE_ALBUM_ORIG(new TEXT COLLATE NOCASE PRIMARY KEY, old TEXT, kind TEXT);
INSERT OR REPLACE INTO main.CASSETTE_ALBUM_ORIG
  SELECT substr(new,1,length(new)), substr(MIN(old),1,length(MIN(old))), 'S' FROM c_ren GROUP BY new;
-- Album list: add the new names (index letter copied from the old entry), drop old names that
-- no longer have tracks, and restore the list's alphabetical order (the player lists
-- ALBUM_TABLE in row order, which its own scan builds with ORDER BY album COLLATE pinyin).
CREATE TEMP TABLE c_newalb(album TEXT COLLATE NOCASE PRIMARY KEY, old TEXT, id INT, n INT);
INSERT INTO c_newalb(album,old,n) SELECT new, MIN(old), COUNT(*) FROM c_ren GROUP BY new;
UPDATE c_newalb SET id=(SELECT ifnull(MAX(id),0) FROM main.ALBUM_TABLE)
  + (SELECT COUNT(*) FROM c_newalb z WHERE z.album<c_newalb.album) + 1;
INSERT OR IGNORE INTO main.ALBUM_TABLE(id,album,character,cn)
  SELECT id, album, (SELECT character FROM main.ALBUM_TABLE a WHERE a.album=c_newalb.old), n FROM c_newalb;
DELETE FROM main.ALBUM_TABLE WHERE album IN (SELECT old FROM c_ren)
  AND NOT EXISTS (SELECT 1 FROM main.MEDIA_TABLE x WHERE x.album=ALBUM_TABLE.album);
CREATE TEMP TABLE c_ab AS SELECT * FROM main.ALBUM_TABLE WHERE EXISTS (SELECT 1 FROM c_ren);
DELETE FROM main.ALBUM_TABLE WHERE EXISTS (SELECT 1 FROM c_ren);
INSERT INTO main.ALBUM_TABLE SELECT * FROM c_ab ORDER BY album COLLATE pinyin;

-- 3. Favorites and Recently played whose file is no longer in the library (moved or renamed
--    folders): point them at the library track with the same title and either the same file
--    name or the same album and artist. Same file name wins, then same album, then same artist.
--    Entries without a match stay as they are.
CREATE TEMP TABLE c_miss(tbl INT, old TEXT COLLATE NOCASE, cue INT, name TEXT COLLATE NOCASE,
  album TEXT COLLATE NOCASE, artist TEXT COLLATE NOCASE, base TEXT COLLATE NOCASE);
@MISSING COLLECT_TABLE 1
@MISSING COLLECT_OPERATE_TABLE 2
@MISSING HISTORY_TABLE 3
CREATE TEMP TABLE c_cand(tbl INT, old TEXT COLLATE NOCASE, cue INT, r INT, score INT);
INSERT INTO c_cand SELECT f.tbl, f.old, f.cue, m.r, (m.base=f.base)*4 + (m.album=f.album)*2 + (m.artist IS f.artist)
  FROM c_miss f JOIN c_t m ON m.name=f.name AND m.r NOT IN (SELECT r FROM c_del)
   AND ((m.artist IS f.artist AND m.album=f.album) OR m.base=f.base);
CREATE INDEX temp.c_cand_k ON c_cand(tbl,old,cue,score,r);
CREATE TEMP TABLE c_fav(tbl INT, old TEXT COLLATE NOCASE, cue INT, newr INT, PRIMARY KEY(tbl,old,cue));
INSERT OR IGNORE INTO c_fav SELECT tbl, old, cue,
    (SELECT r FROM c_cand z WHERE z.tbl=c.tbl AND z.old=c.old AND z.cue=c.cue ORDER BY score DESC, r LIMIT 1)
  FROM c_cand c GROUP BY tbl, old, cue;
@RELINK COLLECT_TABLE 1
@RELINK COLLECT_OPERATE_TABLE 2
@RELINK HISTORY_TABLE 3
