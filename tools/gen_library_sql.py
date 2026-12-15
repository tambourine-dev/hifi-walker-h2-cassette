"""Expand addon/library.sql into the C string addon/library_sql.h (and return it for tests).

@RELINK TABLE k  ->  UPDATE OR IGNORE that re-points rows of TABLE (same 20 columns as
MEDIA_TABLE) to the library row chosen in temp.c_fav for tbl=k, keeping their row order.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COLS = ['id', 'album', 'artist', 'genre', 'year', 'ck_id', 'size', 'sample_rate', 'sample_bit',
        'bit', 'channel', 'format', 'quality', 'path']


def relink(table, k):
    m = f"c.tbl={k} AND c.old={table}.path AND c.cue={table}.cue_id"
    sets = ',\n  '.join(f"{c}=(SELECT m.{c} FROM c_fav c CROSS JOIN main.MEDIA_TABLE m ON m.rowid=c.newr WHERE {m})" for c in COLS)
    return f"UPDATE OR IGNORE main.{table} SET\n  {sets}\n  WHERE EXISTS (SELECT 1 FROM c_fav c WHERE {m} AND c.newr IS NOT NULL);"


def missing(table, k):
    """Rows of TABLE (favorites / recently played) whose file is no longer a library track
    (c_del rows count as gone, so entries for hidden duplicate copies move to the kept copy)."""
    return (f"INSERT INTO c_miss SELECT {k}, f.path, f.cue_id, f.name, f.album, f.artist,\n"
            f"  substr(f.path,length(rtrim(substr(f.path,1,length(f.path)),replace(substr(f.path,1,length(f.path)),'\\','')))+1)\n"
            f"  FROM main.{table} f WHERE f.cue_id=-1\n"
            f"   AND NOT EXISTS (SELECT 1 FROM c_t x WHERE x.path=f.path AND x.r NOT IN (SELECT r FROM c_del));")


def top(kind, limit):
    """stats.sql: the LIMIT best rows of one kind per period, with their rank. SQLite 3.12 has no window
    functions: rows are copied into c_rk sorted (period, rank order), so a row's rank is its seq minus the
    first seq of its period. One sort instead of a correlated count per row (R15.1: that was slow)."""
    return (f"DROP TABLE IF EXISTS temp.c_rk;\n"
            f"CREATE TEMP TABLE c_rk(seq INTEGER PRIMARY KEY, p TEXT, k1 TEXT COLLATE NOCASE, k2 TEXT COLLATE NOCASE, n INT, last INT);\n"
            f"INSERT INTO c_rk(p, k1, k2, n, last) SELECT p, k1, k2, n, last FROM c_s WHERE kind='{kind}'\n"
            f"  ORDER BY p, n DESC, last DESC, rowid;\n"
            f"INSERT INTO c_top SELECT r.p, '{kind}', r.k1, r.k2, r.n, r.last, r.seq-f.f+1\n"
            f"  FROM c_rk r JOIN (SELECT p, MIN(seq) AS f FROM c_rk GROUP BY p) f ON f.p=r.p WHERE r.seq-f.f<{limit};")


def expand(src=None, name='library'):
    out = []
    for line in (src or (ROOT / f'addon/{name}.sql').read_text()).splitlines():
        s = line.strip()
        if not s or s.startswith('--'): continue
        if s.startswith('@TOP'):
            _, k, n = s.split(); out.append(top(k, int(n))); continue
        if s.startswith('@MISSING'):
            _, t, k = s.split(); out.append(missing(t, int(k))); continue
        if s.startswith('@RELINK'):
            _, t, k = s.split(); out.append(relink(t, int(k))); continue
        assert '--' not in s, f'inline comment not supported: {s}'
        out.append(s)
    return '\n'.join(out) + '\n'


def main():
    for name in ('library', 'stats', 'years_on', 'years_off'):
        sql = expand(name=name)
        c = sql.replace('\\', '\\\\').replace('"', '\\"')
        lines = ''.join(f'"{l}\\n"\n' for l in c.splitlines())
        (ROOT / f'addon/{name}_sql.h').write_text(f'/* Generated from addon/{name}.sql by tools/gen_library_sql.py. Do not edit. */\n'
                                                 f'static const char {name}_sql[]=\n{lines};\n')
        print(f'{name}_sql.h:', len(sql), 'bytes of SQL')


if __name__ == '__main__':
    main()
