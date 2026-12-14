/* R15: listening statistics, Last.fm log, auto-playlists and the clock (UI thread).
 *
 * stats_refresh() runs when the home screen is created (menu_on_create), never during a scan:
 *   1. imports new lines of /data/cassette-listens.log (written by listen.h) into CASSETTE_LISTEN;
 *   2. applies a:\set-clock.txt if present (sets the clock and the RTC, see sys.h). Listens recorded
 *      before the clock was ever set are moved by the same correction, so they land in the right month;
 *   3. if anything changed: runs stats.sql (verified with SQLite 3.12.2 by tests/test_stats.py), then
 *      appends new listens to a:\.scrobbler.log (Rockbox format, for Last.fm), rewrites
 *      a:\Listening stats.txt and refreshes the auto-playlists. A playlist is only rewritten when its
 *      tracks changed (or after a scan), and only playlists R15 created are ever touched.
 * stats_scan() runs on the scan thread after the R14 tidy-up and records each new file's date for
 * "Recently added".
 */
#include "stats_sql.h"
#define SQL_ROW 100
typedef void*(*Open)(const u16*,const char*);
static int stats_dirty=1,stats_scan_active; /* stats_rc, _imported, _exported, _lists, _written, _clock_*, stats_err: debug.h */
static int sq_prep(void*db,const char*sql,void**st){*st=0;return ((int(*)(void*,const char*,int,void**,void*))0x593e80)(db,sql,-1,st,0)||!*st;}
static int sq_step(void*st){return ((int(*)(void*))0x57d360)(st);}
static void sq_done(void*st){if(st)((int(*)(void*))0x55f420)(st);}
static const char*sq_text(void*st,int i){return (const char*)((const u8*(*)(void*,int))0x546f00)(st,i);}
static void sq_reset(void*st){((int(*)(void*))0x55f5a0)(st);} /* sqlite3_reset */
static int sq_int(void*st,int i){return ((int(*)(void*,int))0x52b860)(st,i);}
static int sq_bind_text(void*st,int i,const char*s){return ((int(*)(void*,int,const char*,int,int))0x53e440)(st,i,s,-1,-1);}
static int sq_bind_int(void*st,int i,int v){return ((int(*)(void*,int,int))0x53e600)(st,i,v);}
static int sq_exec(void*db,const char*sql){
 char*err=0;int rc=((int(*)(void*,const char*,void*,void*,char**))0x57e0c0)(db,sql,0,0,&err);
 if(rc&&stats_rc<=0){stats_rc=rc;int i=0;if(err)while(err[i]&&i<159){stats_err[i]=err[i];i++;}stats_err[i]=0;}
 if(err)((void(*)(void*))0x51d360)(err);
 return rc;
}
static int st_len(const char*s){int n=0;while(s[n])n++;return n;}
static int st_put(void*f,const char*s,int n){return ((int(*)(const void*,int,int,void*))0x4910e0)(s,1,n,f)==n;}
static int st_puts(void*f,const char*s){return st_put(f,s,st_len(s));}

/* ---- 1. import the listen log ------------------------------------------------------ */
static const u16 ls_log_path_ui[]=u"/data/cassette-listens.log";
static u8 st_buf[2048];
static int stats_import(void*db){
 sq_exec(db,"CREATE TABLE IF NOT EXISTS main.CASSETTE_LISTEN(ts INT, clock_ok INT, path TEXT COLLATE NOCASE,"
  " name TEXT COLLATE NOCASE, album TEXT COLLATE NOCASE, artist TEXT COLLATE NOCASE, genre TEXT COLLATE NOCASE,"
  " ck_id INT, dur INT, sent INT)");
 sq_exec(db,"CREATE TABLE IF NOT EXISTS main.CASSETTE_STATE(k TEXT PRIMARY KEY, v INT)");
 int pos=0;void*st;
 if(!sq_prep(db,"SELECT v FROM main.CASSETTE_STATE WHERE k='log'",&st)){if(sq_step(st)==SQL_ROW)pos=sq_int(st,0);}sq_done(st);
 void*f=((Open)0x491000)(ls_log_path_ui,"rb");if(!f)return 0;
 ((int(*)(void*,int,int))0x491160)(f,0,2);int size=((int(*)(void*))0x491140)(f);
 if(size<pos)pos=0;                                     /* log was reset */
 int added=0;
 if(size>pos&&!sq_prep(db,"INSERT INTO main.CASSETTE_LISTEN(ts,clock_ok,path,dur,sent) VALUES (?,?,?,?,0)",&st)){
  sq_exec(db,"begin transaction");
  ((int(*)(void*,int,int))0x491160)(f,pos,0);
  int have=0,done=pos;
  for(;;){
   int n=((int(*)(void*,int,int,void*))0x4910a0)(st_buf+have,1,(int)sizeof st_buf-1-have,f);
   if(n<=0)break;have+=n;
   int start=0;
   for(int i=0;i<have;i++){
    if(st_buf[i]!='\n')continue;
    st_buf[i]=0;u8*l=st_buf+start;int ts=0,dur=0;
    while(*l>='0'&&*l<='9')ts=ts*10+*l++-'0';
    if(*l=='\t'){l++;while(*l>='0'&&*l<='9')dur=dur*10+*l++-'0';}
    if(*l=='\t'&&l[1]){
     l++;
     sq_bind_int(st,1,ts);sq_bind_int(st,2,clock_ok(ts));sq_bind_text(st,3,(const char*)l);sq_bind_int(st,4,dur);
     if(sq_step(st)==101)added++;
     sq_reset(st);
    }
    done+=i+1-start;start=i+1;
   }
   for(int i=start;i<have;i++)st_buf[i-start]=st_buf[i];have-=start;
   if(have>=(int)sizeof st_buf-1)break;                  /* overlong line: stop, keep the rest for later */
  }
  sq_done(st);
  if(!sq_prep(db,"INSERT OR REPLACE INTO main.CASSETTE_STATE VALUES ('log',?)",&st)){sq_bind_int(st,1,done);sq_step(st);}sq_done(st);
  sq_exec(db,"commit");
 }
 ((int(*)(void*))0x491080)(f);
 return added;
}

/* ---- 2. clock -------------------------------------------------------------------- */
static const u16 clk_path[]=u"a:\\set-clock.txt",clk_done[]=u"a:\\set-clock-done.txt";
static int stats_clock(void*db){
 if(((int(*)(const u16*,int))0x4916a0)(clk_path,0)!=0)return 0;
 u8 b[80];int n=0;void*f=((Open)0x491000)(clk_path,"rb");
 if(f){n=((int(*)(void*,int,int,void*))0x4910a0)(b,1,79,f);((int(*)(void*))0x491080)(f);}
 if(n<0)n=0;b[n]=0;
 int t=parse_datetime(b),from_file=t>0;
 if(!from_file)t=file_mtime("a:\\set-clock.txt");
 int old=now();
 if(!clock_ok(t)){t=0;stats_clock_rtc=-2;}
 else{
  stats_clock_rtc=set_clock(t);
  if(!clock_ok(old)){                                    /* listens counted with the unset clock */
   void*st;int delta=t-old;
   if(!sq_prep(db,"UPDATE main.CASSETTE_LISTEN SET ts=ts+?1, clock_ok=1 WHERE clock_ok=0 AND ts+?1<=?2",&st)){sq_bind_int(st,1,delta);sq_bind_int(st,2,t+60);sq_step(st);}sq_done(st);
   if(!sq_prep(db,"UPDATE main.CASSETTE_LISTEN SET sent=0 WHERE sent=2 AND clock_ok=1 AND ifnull(artist,'')<>''",&st))sq_step(st);sq_done(st);
  }
 }
 stats_clock_old=old;stats_clock_new=t;
 /* Report the result next to the card's other files, then remove the request. */
 void*o=((Open)0x491000)(clk_done,"wb");
 if(o){char a[20],c[20];format_datetime(old,a);
  if(t){format_datetime(t,c);st_puts(o,"Clock set to ");st_puts(o,c);st_puts(o," (it was ");st_puts(o,a);st_puts(o,").\n");
   if(stats_clock_rtc>0)st_puts(o,"Saved in the player's real-time clock: it stays set while the player is off.\n");
   else st_puts(o,"Could not write the real-time clock: the time is lost when the player restarts.\n");
   if(!from_file)st_puts(o,"(set-clock.txt had no date in it, so its file date was used.)\n");}
  else st_puts(o,"set-clock.txt was not used: write a date like 2026-12-14 09:30 into it.\n");
  ((int(*)(void*))0x491080)(o);}
 ((int(*)(const u16*))0x491180)(clk_path);
 return t!=0;
}

/* ---- 3. exports ------------------------------------------------------------------ */
static const u16 scrob_path[]=u"a:\\.scrobbler.log",report_path[]=u"a:\\Listening stats.txt";
static void stats_scrobble(void*db){
 void*st;int n=0,ok=1;
 if(sq_prep(db,"SELECT line FROM temp.c_scrob ORDER BY rowid",&st))return;
 void*f=0;
 while(sq_step(st)==SQL_ROW){
  const char*l=sq_text(st,0);if(!l)continue;
  if(!f){int fresh=((int(*)(const u16*,int))0x4916a0)(scrob_path,0)!=0;
   f=((Open)0x491000)(scrob_path,"ab");if(!f){ok=0;break;}
   if(fresh){const char*h="#AUDIOSCROBBLER/1.1\n#TZ/UNKNOWN\n#CLIENT/HIFI WALKER H2 Cassette R17\n";ok=st_put(f,h,st_len(h));}}
  ok=ok&&st_put(f,l,st_len(l))&&st_put(f,"\n",1);n++;
 }
 sq_done(st);
 if(f&&((int(*)(void*))0x491080)(f))ok=0;
 if(n&&ok)sq_exec(db,"UPDATE main.CASSETTE_LISTEN SET sent=1 WHERE rowid IN (SELECT r FROM temp.c_scrob)");
 stats_exported=ok?n:-1;
}
static void stats_report(void*db){
 void*st;if(sq_prep(db,"SELECT line FROM temp.c_report ORDER BY seq",&st))return;
 void*f=((Open)0x491000)(report_path,"wb");
 if(f){while(sq_step(st)==SQL_ROW){const char*l=sq_text(st,0);if(l){st_put(f,l,st_len(l));st_put(f,"\n",1);}}((int(*)(void*))0x491080)(f);}
 sq_done(st);
}

/* ---- auto-playlists ---------------------------------------------------------------- */
int cassette_utf8_to_unicode(const u8*s,u16*d,int max);
static char st_sql[700];
static int st_cat(int at,const char*s){while(*s&&at<698)st_sql[at++]=*s++;st_sql[at]=0;return at;}
static int st_num(int at,int v){char t[12];int k=0;do{t[k++]=(char)('0'+v%10);v/=10;}while(v);while(k&&at<698)st_sql[at++]=t[--k];st_sql[at]=0;return at;}
static int stats_list_id(void*db,const char*name){
 static char key[300];int k=0;const char*pre="data\\playlist\\";while(*pre)key[k++]=*pre++;
 for(int i=0;name[i]&&k<290;i++)key[k++]=name[i];key[k++]='.';key[k++]='m';key[k++]='3';key[k++]='u';key[k]=0;
 void*st;int id=-1,ours=0;
 if(!sq_prep(db,"SELECT id, EXISTS (SELECT 1 FROM main.CASSETTE_AUTO WHERE name=?2) FROM main.PLAYLIST_TABLE WHERE substr(path,1,length(path))=?1",&st)){
  sq_bind_text(st,1,key);sq_bind_text(st,2,name);if(sq_step(st)==SQL_ROW){id=sq_int(st,0);ours=sq_int(st,1);}}
 sq_done(st);
 if(id>=0)return ours?id:-1;                               /* same name made by the user: leave it alone */
 u16 w[200];cassette_utf8_to_unicode((const u8*)name,w,199);w[199]=0;
 if(((int(*)(const u16*,const u16*))0x43a100)(pl_dir,w)!=0)return -1;
 if(!sq_prep(db,"INSERT OR IGNORE INTO main.CASSETTE_AUTO VALUES (?)",&st)){sq_bind_text(st,1,name);sq_step(st);}sq_done(st);
 if(!sq_prep(db,"SELECT id FROM main.PLAYLIST_TABLE WHERE substr(path,1,length(path))=?",&st)){sq_bind_text(st,1,key);if(sq_step(st)==SQL_ROW)id=sq_int(st,0);}
 sq_done(st);
 return id;
}
static void stats_playlists(void*db,int force){
 static char names[64][80];int n=0;void*st;
 if(!sq_prep(db,"SELECT list FROM temp.c_lists ORDER BY ord",&st)){
  while(n<64&&sq_step(st)==SQL_ROW){const char*l=sq_text(st,0);int k=0;if(l)while(l[k]&&k<79){names[n][k]=l[k];k++;}names[n][k]=0;if(k)n++;}}
 sq_done(st);
 static int ids[64];
 for(int i=0;i<n;i++)ids[i]=stats_list_id(db,names[i]);   /* native create, outside our transaction */
 sq_exec(db,"begin transaction");
 for(int i=0;i<n;i++){
  if(ids[i]<0)continue;
  if(!force){
   int a=st_cat(0,"SELECT (SELECT group_concat(path,'|') FROM (SELECT path FROM main.m3u_");a=st_num(a,ids[i]);
   st_cat(a," ORDER BY rowid)) IS (SELECT group_concat(path,'|') FROM (SELECT m.path AS path FROM temp.c_pl p JOIN main.MEDIA_TABLE m ON m.rowid=p.mr WHERE p.list=? ORDER BY p.rowid))");
   int same=0;if(!sq_prep(db,st_sql,&st)){sq_bind_text(st,1,names[i]);if(sq_step(st)==SQL_ROW)same=sq_int(st,0);}sq_done(st);
   if(same)continue;
   /* R15.2: only entries removed (e.g. a song left "Never played"): delete just those, instead of
      rewriting thousands of rows to the player's flash memory after every song */
   a=st_cat(0,"SELECT (SELECT group_concat(path,'|') FROM (SELECT path FROM main.m3u_");a=st_num(a,ids[i]);
   st_cat(a," WHERE path IN (SELECT m.path FROM temp.c_pl p JOIN main.MEDIA_TABLE m ON m.rowid=p.mr WHERE p.list=?1) ORDER BY rowid))"
          " IS (SELECT group_concat(path,'|') FROM (SELECT m.path AS path FROM temp.c_pl p JOIN main.MEDIA_TABLE m ON m.rowid=p.mr WHERE p.list=?1 ORDER BY p.rowid))");
   int sub=0;if(!sq_prep(db,st_sql,&st)){sq_bind_text(st,1,names[i]);if(sq_step(st)==SQL_ROW)sub=sq_int(st,0);}sq_done(st);
   if(sub){
    a=st_cat(0,"DELETE FROM main.m3u_");a=st_num(a,ids[i]);
    st_cat(a," WHERE path NOT IN (SELECT m.path FROM temp.c_pl p JOIN main.MEDIA_TABLE m ON m.rowid=p.mr WHERE p.list=?1)");
    if(!sq_prep(db,st_sql,&st)){sq_bind_text(st,1,names[i]);sq_step(st);stats_written++;}sq_done(st);
    continue;
   }
  }
  int a=st_cat(0,"DELETE FROM main.m3u_");st_num(a,ids[i]);sq_exec(db,st_sql);
  a=st_cat(0,"INSERT INTO main.m3u_");a=st_num(a,ids[i]);
  st_cat(a," SELECT m.* FROM temp.c_pl p JOIN main.MEDIA_TABLE m ON m.rowid=p.mr WHERE p.list=? ORDER BY p.rowid");
  if(!sq_prep(db,st_sql,&st)){sq_bind_text(st,1,names[i]);sq_step(st);stats_written++;}sq_done(st);
 }
 sq_exec(db,"commit");
 stats_lists=n;
}

void stats_refresh(void){
 if(stats_scan_active)return;
 void*db=dbg_db();if(!db)return;
 stats_rc=0;stats_err[0]=0;
 stats_imported=stats_import(db);
 int clock=stats_clock(db);
 if(!stats_imported&&!clock&&!stats_dirty)return;
 int force=stats_dirty>=2,t=now();
 stats_written=0;
 sq_exec(db,"CREATE TEMP TABLE IF NOT EXISTS c_opt(scan INT)");sq_exec(db,"DELETE FROM temp.c_opt");
 if(stats_dirty)sq_exec(db,"INSERT INTO temp.c_opt VALUES (1)");      /* after a scan or a restart */
 sq_exec(db,"begin transaction");
 if(sq_exec(db,stats_sql)){sq_exec(db,"rollback");return;}
 sq_exec(db,"commit");
 stats_scrobble(db);
 stats_report(db);
 stats_playlists(db,force);
 t_refresh=now()-t;
 stats_dirty=stats_exported<0;                              /* card missing: try again next time */
}

/* ---- scan thread: file dates for "Recently added" ------------------------------------ */
__attribute__((noinline)) static void stats_scan(void*db){
 if(!db)return;
 sq_exec(db,"CREATE TABLE IF NOT EXISTS main.CASSETTE_ADDED(path TEXT COLLATE NOCASE PRIMARY KEY, added INT)");
 sq_exec(db,"DROP TABLE IF EXISTS temp.c_newf");
 sq_exec(db,"CREATE TEMP TABLE c_newf AS SELECT DISTINCT substr(path,1,length(path)) AS path FROM main.MEDIA_TABLE"
            " WHERE has_child_file=0 AND substr(path,1,length(path)) NOT IN (SELECT path FROM main.CASSETTE_ADDED)");
 void*sel,*ins;
 if(sq_prep(db,"SELECT path FROM temp.c_newf",&sel))return;
 if(sq_prep(db,"INSERT OR IGNORE INTO main.CASSETTE_ADDED VALUES (?,?)",&ins)){sq_done(sel);return;}
 sq_exec(db,"begin transaction");
 int t0=now();
 while(sq_step(sel)==SQL_ROW){
  const char*p=sq_text(sel,0);if(!p)continue;int t=file_mtime(p);
  sq_bind_text(ins,1,p);sq_bind_int(ins,2,t?t:t0);sq_step(ins);sq_reset(ins);
 }
 sq_done(sel);sq_done(ins);
 sq_exec(db,"DELETE FROM main.CASSETTE_ADDED WHERE path NOT IN (SELECT substr(path,1,length(path)) FROM main.MEDIA_TABLE)"
            " AND EXISTS (SELECT 1 FROM main.MEDIA_TABLE)");
 sq_exec(db,"commit");
 sq_exec(db,"DROP TABLE IF EXISTS temp.c_newf");
}
