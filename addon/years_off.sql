-- R18 "Album years" OFF: give every album the firmware renamed for the setting (CASSETTE_ALBUM_ORIG kind Y)
-- its name from the tags again. Also runs after each library update while the setting is off (then the
-- fresh library has nothing to restore and only the old records are dropped).
CREATE TABLE IF NOT EXISTS main.CASSETTE_ALBUM_ORIG(new TEXT COLLATE NOCASE PRIMARY KEY, old TEXT, kind TEXT);
DROP TABLE IF EXISTS temp.y_b;
DROP TABLE IF EXISTS temp.y_ab;
CREATE TEMP TABLE y_b(cur TEXT COLLATE NOCASE PRIMARY KEY, old TEXT);
INSERT OR IGNORE INTO y_b
  SELECT m.album, o.old||CASE WHEN length(CAST(m.album AS BLOB))>length(CAST(substr(m.album,1,length(m.album)) AS BLOB))
                         THEN char(0) ELSE '' END
  FROM (SELECT album FROM main.MEDIA_TABLE UNION SELECT album FROM main.ALBUM_TABLE
        UNION SELECT album FROM main.COLLECT_TABLE UNION SELECT album FROM main.COLLECT_OPERATE_TABLE
        UNION SELECT album FROM main.HISTORY_TABLE) m
  JOIN main.CASSETTE_ALBUM_ORIG o ON o.kind='Y' AND o.new=substr(m.album,1,length(m.album));
UPDATE main.MEDIA_TABLE SET album=(SELECT old FROM y_b WHERE y_b.cur=MEDIA_TABLE.album) WHERE album IN (SELECT cur FROM y_b);
UPDATE main.COLLECT_TABLE SET album=(SELECT old FROM y_b WHERE y_b.cur=COLLECT_TABLE.album) WHERE album IN (SELECT cur FROM y_b);
UPDATE main.COLLECT_OPERATE_TABLE SET album=(SELECT old FROM y_b WHERE y_b.cur=COLLECT_OPERATE_TABLE.album) WHERE album IN (SELECT cur FROM y_b);
UPDATE main.HISTORY_TABLE SET album=(SELECT old FROM y_b WHERE y_b.cur=HISTORY_TABLE.album) WHERE album IN (SELECT cur FROM y_b);
UPDATE main.ALBUM_TABLE SET album=(SELECT old FROM y_b WHERE y_b.cur=ALBUM_TABLE.album) WHERE album IN (SELECT cur FROM y_b);
CREATE TEMP TABLE y_ab AS SELECT * FROM main.ALBUM_TABLE WHERE EXISTS (SELECT 1 FROM y_b);
DELETE FROM main.ALBUM_TABLE WHERE EXISTS (SELECT 1 FROM y_b);
INSERT INTO main.ALBUM_TABLE SELECT * FROM y_ab ORDER BY album COLLATE pinyin;
DELETE FROM main.CASSETTE_ALBUM_ORIG WHERE kind='Y';
