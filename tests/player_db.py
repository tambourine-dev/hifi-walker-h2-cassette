"""The player's exact table definitions (strings from hiby_player) and the SQLite 3.12.2 runner."""
import os, sqlite3, subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SQLRUN = next((p for p in (Path(os.environ['SQLRUN']) if os.environ.get('SQLRUN') else None, ROOT / 'toolchain/sqlrun',
                            ROOT.parent / '.toolchain/sqlrun') if p and p.exists()), ROOT / 'toolchain/sqlrun')
COLS = ('id INT,path TEXT COLLATE NOCASE,name TEXT COLLATE NOCASE,album TEXT COLLATE NOCASE,artist TEXT COLLATE NOCASE,'
        'genre TEXT COLLATE NOCASE,year INT,ck_id INT,has_child_file INT,begin_time INT,end_time INT,cue_id INT,'
        'character TEXT COLLATE NOCASE,size INT8,sample_rate INT,sample_bit INT,bit INT,channel INT,format INT,'
        'quality TEXT COLLATE NOCASE,PRIMARY KEY(id, path, cue_id)')
SCHEMA = [f'CREATE TABLE IF NOT EXISTS {t}({COLS})' for t in ('MEDIA_TABLE', 'COLLECT_TABLE', 'COLLECT_OPERATE_TABLE', 'HISTORY_TABLE')] + [
    'CREATE TABLE IF NOT EXISTS ALBUM_TABLE(id INT, album TEXT COLLATE NOCASE,character TEXT COLLATE NOCASE, cn INT, PRIMARY KEY(album))',
    'CREATE TABLE IF NOT EXISTS ARTIST_TABLE(id INT, artist TEXT COLLATE NOCASE,character TEXT COLLATE NOCASE, cn INT, PRIMARY KEY(artist))',
    'CREATE TABLE IF NOT EXISTS GENRE_TABLE( id INT,genre TEXT COLLATE NOCASE,character TEXT COLLATE NOCASE, cn INT, PRIMARY KEY(genre))',
    'CREATE TABLE IF NOT EXISTS PLAYLIST_TABLE(id INT,path TEXT COLLATE NOCASE,name TEXT COLLATE NOCASE,character TEXT COLLATE NOCASE,cn INT, PRIMARY KEY(path))']



def run_sql(db, sql):
    """Run SQL with SQLite 3.12.2 (the player's version) in one transaction; returns stderr (timings)."""
    script = Path(db).parent / 'script.sql'
    script.write_text('begin transaction;\n' + sql + 'commit;\n')
    r = subprocess.run([str(SQLRUN), str(db), str(script)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith('3.12.2 ok'), r.stdout
    return r.stderr
