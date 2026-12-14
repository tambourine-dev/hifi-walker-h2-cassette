/* R16: Artist -> "All tracks" + the artist's albums.
 *
 * The player already contains a list of an artist's albums (list type 9, "all_album_in_an_artist",
 * in lg_activity_category) that nothing opens. R16 opens it when an artist is tapped, puts an
 * "All tracks" row first, and completes its navigation:
 *  - tap an artist (type 7)          -> the artist's albums (type 9) instead of all songs (type 8)
 *  - "All tracks" (first row)        -> all songs of the artist (type 8), as tapping an artist did before
 *  - tap an album                    -> the artist's songs (type 8) narrowed to that album, in album
 *                                       order (R16.1; R16 used the Album list's song list, so the
 *                                       title and Back after playing went to "Albums")
 *  - Back from those song lists      -> the artist's albums again (stock: the Artist list)
 *  - Back from the albums            -> the Artist list (stock behaviour of type 9)
 * The lists are shown from PREP_TABLE or PLAY_TABLE (the player alternates; flag 0xaa / 0xab), and the
 * player keeps a count of their rows (lg_set_prep_play_count 7 / 8): both are handled (R16.1; R16 only
 * handled PREP_TABLE and didn't recount, so "All tracks" was sometimes missing and the last album cut).
 * Context fields (lg_context_update/get): 1 list type (wide string), 3 and 4 names (copied wide
 * strings; the artist name stays in 4), 5 the list row to focus after Back, 6 a number set to 0.
 * The row positions are kept on the player's index stack (push on the way in, pop on Back).
 * Patch sites: patch_player.py r16_artist.
 */
#define R16_CTX_UPDATE 0x421120
#define R16_CTX_GET    0x4215a0
#define R16_PUSH_INDEX 0x421b20
#define R16_POP_INDEX  0x421b80
#define R16_START2     0x45e0e0
#define R16_IN_PROTO   0x422260
#define R16_INSERT_DB  0x50a400   /* lg_insert_into_music_db */
#define R16_SQL_FLAG   0x507800   /* lg_get_music_db_sql_flag */
#define R16_FLAG_PREP  0xaa       /* "SELECT * FROM PREP_TABLE limit ? offset ?" */
#define R16_FLAG_PLAY  0xab       /* "SELECT * FROM PLAY_TABLE limit ? offset ?" */
#define R16_RECOUNT    0x506ec0   /* lg_set_prep_play_count(7: PREP_TABLE, 8: PLAY_TABLE) */
/* the player's own strings (wide, except the activity name) */
#define R16_S_CATEGORY  ((const char*)0x6af2d4)   /* "lg_activity_category" (0x6b0000-0xd2c) */
#define R16_S_ALBUM     ((const u16*)0x6aec10)    /* L"album"     (-0x13f0) */
#define R16_S_AN_ALBUM  ((const u16*)0x6af4b4)    /* L"an_album"  (-0xb4c) */
#define R16_S_ARTIST    ((const u16*)0x6b1be8)    /* L"artist" */
#define R16_S_AN_ARTIST ((const u16*)0x6af4e0)    /* L"an_artist" (-0xb20) */
#define R16_S_ARTIST_ALBUMS ((const u16*)0x6b1bc8) /* L"all_album_in_an_artist" */

static const u16 r16_all_tracks[]=u"All tracks";
/* Set by a tap in an artist's albums: the artist, and the album (empty for "All tracks"). */
static int r16_from_albums;
static u16 r16_artist[260],r16_album[260];

static void r16_upd(int k,const void*v){((int(*)(int,const void*))R16_CTX_UPDATE)(k,v);}
static const u16*r16_get(int k){return ((const u16*(*)(int))R16_CTX_GET)(k);}
static int r16_weq(const u16*a,const u16*b){if(!a||!b)return 0;while(*a&&*a==*b){a++;b++;}return *a==*b;}
static void r16_wcpy(u16*d,const u16*s){int i=0;if(s)while(s[i]&&i<259){d[i]=s[i];i++;}d[i]=0;}
static void r16_open(void){((int(*)(const char*,const char*))R16_START2)(R16_S_CATEGORY,R16_S_CATEGORY);}
/* The table the list is shown from, and the matching row-count slot; 0 if neither. */
static const char*r16_table(int*count){
 int f=((int(*)(void))R16_SQL_FLAG)();
 if(f==R16_FLAG_PREP){*count=7;return "PREP_TABLE";}
 if(f==R16_FLAG_PLAY){*count=8;return "PLAY_TABLE";}
 return 0;
}
static void r16_recount(int c){((int(*)(int))R16_RECOUNT)(c);}

/* Replaces `jalr lg_insert_into_music_db` in the type 9 loader (0x4560f0). The player fills the list
 * table with one row per album (id, path=name=album, ck_id=number of songs) in list order, so
 * "All tracks" is put in front by copying the rows behind it. */
int r16_albums_load(int op,int a1,void*rec,int a3,int a5){
 int r=((int(*)(int,int,void*,int,int))R16_INSERT_DB)(op,a1,rec,a3,a5);
 r16_from_albums=0;                                  /* a fresh albums list: nothing tapped yet */
 int c;const char*t=r16_table(&c);void*db=dbg_db();
 if(!t||!db)return r;
 sq_exec(db,"SAVEPOINT r16");
 sq_exec(db,"DROP TABLE IF EXISTS temp.r16_rows");
 int a=st_cat(0,"CREATE TEMP TABLE r16_rows AS SELECT * FROM main.");a=st_cat(a,t);st_cat(a," ORDER BY rowid");sq_exec(db,st_sql);
 a=st_cat(0,"DELETE FROM main.");st_cat(a,t);sq_exec(db,st_sql);
 a=st_cat(0,"INSERT INTO main.");a=st_cat(a,t);
 st_cat(a," VALUES (-1,'','All tracks',0,0,0,0,(SELECT ifnull(SUM(ck_id),0) FROM temp.r16_rows),0,0,0,0,'A',0,0,0,0,0,0,0)");
 sq_exec(db,st_sql);
 a=st_cat(0,"INSERT INTO main.");a=st_cat(a,t);st_cat(a," SELECT * FROM temp.r16_rows ORDER BY rowid");sq_exec(db,st_sql);
 sq_exec(db,"DROP TABLE IF EXISTS temp.r16_rows");
 sq_exec(db,"RELEASE r16");
 r16_recount(c);
 return r;
}

/* Replaces `jalr lg_insert_into_music_db` in the type 8 loader (0x455ca8): the player fills the list
 * table with all songs of the artist (field 4). If an album of that artist was tapped, keep only that
 * album: numbered tracks by track number, then other tracks by title, then CUE/other files by path. Also runs when the list is shown again after the player screen. */
int r16_artist_load(int op,int a1,void*rec,int a3,int a5){
 int r=((int(*)(int,int,void*,int,int))R16_INSERT_DB)(op,a1,rec,a3,a5);
 if(!r16_from_albums||!r16_album[0]||!r16_weq(r16_get(4),r16_artist)||!r16_weq(r16_get(3),r16_album))return r;
 int c;const char*t=r16_table(&c);void*db=dbg_db();
 if(!t||!db)return r;
 static u8 album8[800];cassette_unicode_to_utf8(r16_album,album8);
 sq_exec(db,"SAVEPOINT r16");
 sq_exec(db,"DROP TABLE IF EXISTS temp.r16_rows");
 int a=st_cat(0,"CREATE TEMP TABLE r16_rows AS SELECT * FROM main.");a=st_cat(a,t);
 st_cat(a," WHERE substr(album,1,length(album))=? ORDER BY CASE WHEN has_child_file=0 AND ck_id>0 THEN 0"
          " WHEN has_child_file=0 THEN 1 WHEN has_child_file=2 THEN 2 ELSE 3 END, ck_id,"
          " CASE WHEN has_child_file=0 AND ck_id=0 THEN name ELSE '' END COLLATE NOCASE, path, cue_id");
 void*st;int ok=0;
 if(!sq_prep(db,st_sql,&st)){sq_bind_text(st,1,(const char*)album8);ok=sq_step(st)==101;}sq_done(st);
 if(ok){
  a=st_cat(0,"DELETE FROM main.");st_cat(a,t);sq_exec(db,st_sql);
  a=st_cat(0,"INSERT INTO main.");a=st_cat(a,t);st_cat(a," SELECT * FROM temp.r16_rows ORDER BY rowid");sq_exec(db,st_sql);
 }
 sq_exec(db,"DROP TABLE IF EXISTS temp.r16_rows");
 sq_exec(db,"RELEASE r16");
 if(ok)r16_recount(c);
 return r;
}

/* Tap in the artist's albums (type 9). Called from 0x4571d0 with the stock handler's registers:
 * the activity, the row, the row's item (name at +0x20c) and the address of the saved row. */
void r16_album_tap(void*act,int row,u8*item,int*saved_row){
 (void)act;
 const u16*name=(const u16*)(item+0x20c);
 ((void(*)(const u16*))R16_IN_PROTO)(name);                       /* as the stock handlers do */
 ((int(*)(int*))R16_PUSH_INDEX)(saved_row);
 r16_wcpy(r16_artist,r16_get(4));
 if(row==0&&r16_weq(name,r16_all_tracks)){r16_album[0]=0;r16_upd(3,r16_artist);}
 else{r16_wcpy(r16_album,name);r16_upd(3,r16_album);}
 r16_from_albums=1;
 r16_upd(1,R16_S_AN_ARTIST);                                       /* the artist's songs (field 4) */
 r16_upd(5,0);r16_upd(6,(const void*)0);
 r16_open();
}

/* Back from an artist's songs (type 8). Replaces the stock branch at 0x4563b8, which goes to the
 * Artist list: if the list was opened from that artist's albums, go back there instead. */
void r16_back(int type){
 (void)type;
 int ours=r16_from_albums&&r16_weq(r16_get(4),r16_artist)
  &&r16_weq(r16_get(3),r16_album[0]?r16_album:r16_artist);   /* the list opened from the albums */
 int row=((int(*)(void))R16_POP_INDEX)();
 r16_upd(5,(const void*)(long)row);
 r16_from_albums=0;r16_album[0]=0;
 if(ours){r16_upd(1,R16_S_ARTIST_ALBUMS);r16_upd(3,r16_artist);}  /* the type 9 loader reads field 3 */
 else r16_upd(1,R16_S_ARTIST);
 r16_open();
}
