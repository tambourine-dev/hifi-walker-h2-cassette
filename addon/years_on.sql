-- R18 "Album years" ON: every album whose tracks carry a year is shown as "Name (Year)" (the newest year
-- of its tracks). Runs after each library update while the setting is on, and when it is switched on.
-- Names that already end in their year (e.g. "Slowdive (1990)" from keeping same-name albums apart) stay.
-- Each change is recorded in CASSETTE_ALBUM_ORIG (kind Y), so switching off restores the names exactly.
-- The player stores text with a hidden trailing NUL (see library.sql): kept on the new names too.
CREATE TABLE IF NOT EXISTS main.CASSETTE_ALBUM_ORIG(new TEXT COLLATE NOCASE PRIMARY KEY, old TEXT, kind TEXT);
DROP TABLE IF EXISTS temp.y_r;
DROP TABLE IF EXISTS temp.y_ab;
CREATE TEMP TABLE y_r(old TEXT COLLATE NOCASE PRIMARY KEY, new TEXT, base TEXT, yr INT);
INSERT OR IGNORE INTO y_r SELECT album, NULL, substr(album,1,length(album)), MAX(year) FROM main.MEDIA_TABLE
  WHERE length(album)>0 AND year BETWEEN 1000 AND 2999 GROUP BY album;
DELETE FROM y_r WHERE base='Unknown Album' OR substr(base,-length(' ('||yr||')'))=' ('||yr||')';
UPDATE y_r SET new=base||' ('||yr||')'
  ||CASE WHEN length(CAST(old AS BLOB))>length(CAST(base AS BLOB)) THEN char(0) ELSE '' END;
INSERT OR REPLACE INTO main.CASSETTE_ALBUM_ORIG SELECT base||' ('||yr||')', base, 'Y' FROM y_r;
UPDATE main.MEDIA_TABLE SET album=(SELECT new FROM y_r WHERE y_r.old=MEDIA_TABLE.album) WHERE album IN (SELECT old FROM y_r);
UPDATE main.COLLECT_TABLE SET album=(SELECT new FROM y_r WHERE y_r.old=COLLECT_TABLE.album) WHERE album IN (SELECT old FROM y_r);
UPDATE main.COLLECT_OPERATE_TABLE SET album=(SELECT new FROM y_r WHERE y_r.old=COLLECT_OPERATE_TABLE.album) WHERE album IN (SELECT old FROM y_r);
UPDATE main.HISTORY_TABLE SET album=(SELECT new FROM y_r WHERE y_r.old=HISTORY_TABLE.album) WHERE album IN (SELECT old FROM y_r);
UPDATE main.ALBUM_TABLE SET album=(SELECT new FROM y_r WHERE y_r.old=ALBUM_TABLE.album) WHERE album IN (SELECT old FROM y_r);
-- The player lists ALBUM_TABLE in row order: restore the alphabetical order.
CREATE TEMP TABLE y_ab AS SELECT * FROM main.ALBUM_TABLE WHERE EXISTS (SELECT 1 FROM y_r);
DELETE FROM main.ALBUM_TABLE WHERE EXISTS (SELECT 1 FROM y_r);
INSERT INTO main.ALBUM_TABLE SELECT * FROM y_ab ORDER BY album COLLATE pinyin;
