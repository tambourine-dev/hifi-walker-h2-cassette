/* R13.2: opt-in diagnostics report.
 * If the SD card has a file named cassette-debug.txt in its root, every
 * "Update music library" overwrites it with:
 *   - a trace of the playlist import (each line, where R13 looked, whether the
 *     file was found by the existence check AND by actually opening it, and the
 *     result of the native add call);
 *   - read-only queries on the music database: table list, playlist tables,
 *     duplicated MEDIA_TABLE paths, and whether favorites still match the library.
 * Without that file nothing is written. Only SELECT statements are run.
 */
static const u16 dbg_path[]=u"a:\\cassette-debug.txt";
static void*dbg_f;
static int lib_rc=-1;static char lib_err[160];   /* R14 library tidy-up result (library.h) */
/* R15 (stats.h), last refresh before this scan */
/* R15.1: seconds taken by each step after a scan, and by the last statistics refresh (-1: not run) */
static int t_playlists=-1,t_tidy=-1,t_dates=-1,t_refresh=-1;
static int q_n,q_added,q_shown,q_played;   /* R17 play queue (queue.h): waiting, added, messages, played */
static int years_rc=-2,years_runs,ss_rows,ss_toggles,ys_tags,ys_years;static char years_err[120];   /* R18 (years.h, settings.h) */
static int ap_rows[3]={-2,-2,-2},ap_err,ap_opens;   /* R19 (autolists.h): rows last shown per mode, fallbacks, screens opened */
static int sm_opened,sm_trips;   /* R19.1 (songmenu.h): playlist song menus opened, trips to add-to-playlist */
static int years_get(void*db);
static int stats_rc=-1,stats_imported,stats_exported=-1,stats_lists,stats_written,stats_clock_rtc=-1,stats_clock_old,stats_clock_new;static char stats_err[160];
static void dbg_raw(const void*p,int n){if(dbg_f&&n>0)((int(*)(const void*,int,int,void*))0x4910e0)(p,1,n,dbg_f);}
static void dbg_s(const char*s){int n=0;if(!s){dbg_raw("(null)",6);return;}while(s[n])n++;dbg_raw(s,n);}
static void dbg_i(int v){char b[12];int n=11;b[n]=0;u32 u=v<0?-(u32)v:(u32)v;do{b[--n]='0'+u%10;u/=10;}while(u);if(v<0)b[--n]='-';dbg_s(b+n);}
static void dbg_w(const u16*s){
 u8 b[64];int n=0;
 for(;s&&*s;s++){
  u32 c=*s;
  if(c>=0xd800&&c<=0xdbff&&s[1]>=0xdc00&&s[1]<=0xdfff){c=0x10000+((c-0xd800)<<10)+(s[1]-0xdc00);s++;}
  if(n>58){dbg_raw(b,n);n=0;}
  if(c<0x80)b[n++]=c;
  else if(c<0x800){b[n++]=0xc0|c>>6;b[n++]=0x80|(c&63);}
  else if(c<0x10000){b[n++]=0xe0|c>>12;b[n++]=0x80|((c>>6)&63);b[n++]=0x80|(c&63);}
  else{b[n++]=0xf0|c>>18;b[n++]=0x80|((c>>12)&63);b[n++]=0x80|((c>>6)&63);b[n++]=0x80|(c&63);}
 }
 dbg_raw(b,n);
}
/* Existence check that does not use lfaccessW, to cross-check it. */
static int dbg_openable(const u16*p){void*f=((void*(*)(const u16*,const char*))0x491000)(p,"rb");if(!f)return 0;((int(*)(void*))0x491080)(f);return 1;}
static void dbg_open(void){
 dbg_f=0;
 if(!dbg_openable(dbg_path))return;
 dbg_f=((void*(*)(const u16*,const char*))0x491000)(dbg_path,"wb");
 dbg_s("H2 Cassette R19.1 diagnostics\n");
}
static void dbg_close(void){if(dbg_f)((int(*)(void*))0x491080)(dbg_f);dbg_f=0;}

static void*dbg_db(void){void**g=*(void***)0x789d50;return g?g[0]:0;}
#define DBG_MAX_ROWS 300
static void dbg_sql(const char*sql){
 if(!dbg_f)return;
 dbg_s("\n## ");dbg_s(sql);dbg_s("\n");
 void*db=dbg_db(),*st=0;
 if(!db){dbg_s("(no database)\n");return;}
 int rc=((int(*)(void*,const char*,int,void**,void*))0x593e80)(db,sql,-1,&st,0);
 if(rc||!st){dbg_s("prepare failed ");dbg_i(rc);dbg_s(": ");dbg_s(((const char*(*)(void*))0x560f80)(db));dbg_s("\n");return;}
 int cols=((int(*)(void*))0x52b7a0)(st),rows=0;
 for(int c=0;c<cols;c++){if(c)dbg_s("\t");dbg_s(((const char*(*)(void*,int))0x52b9c0)(st,c));}
 dbg_s("\n");
 while((rc=((int(*)(void*))0x57d360)(st))==100){
  if(++rows>DBG_MAX_ROWS){dbg_s("... (more rows)\n");break;}
  for(int c=0;c<cols;c++){if(c)dbg_s("\t");dbg_s(((const char*(*)(void*,int))0x546f00)(st,c));}
  dbg_s("\n");
 }
 if(rc!=100&&rc!=101){dbg_s("step error ");dbg_i(rc);dbg_s("\n");}
 ((int(*)(void*))0x55f420)(st);
}
static char dbg_tables[48][40];static int dbg_ntables;
static void dbg_list_tables(void){
 dbg_ntables=0;void*db=dbg_db(),*st=0;if(!db)return;
 if(((int(*)(void*,const char*,int,void**,void*))0x593e80)(db,"SELECT name FROM sqlite_master WHERE type='table' ORDER BY name",-1,&st,0)||!st)return;
 while(dbg_ntables<48&&((int(*)(void*))0x57d360)(st)==100){
  const char*n=((const char*(*)(void*,int))0x546f00)(st,0);int k=0;
  if(n){while(n[k]&&k<39){dbg_tables[dbg_ntables][k]=n[k];k++;}}
  dbg_tables[dbg_ntables][k]=0;if(k)dbg_ntables++;
 }
 ((int(*)(void*))0x55f420)(st);
}
static int dbg_ends(const char*s,const char*t){int a=0,b=0;while(s[a])a++;while(t[b])b++;if(b>a)return 0;for(int i=0;i<b;i++)if(s[a-b+i]!=t[i])return 0;return 1;}
static void dbg_report(void){
 if(!dbg_f)return;
 dbg_s("\nseconds after the scan: playlist files ");dbg_i(t_playlists);dbg_s(", tidy-up ");dbg_i(t_tidy);dbg_s(", file dates ");dbg_i(t_dates);dbg_s("; last statistics refresh ");dbg_i(t_refresh);dbg_s("\n");
 dbg_s("play queue: ");dbg_i(q_added);dbg_s(" added, ");dbg_i(q_played);dbg_s(" played, ");dbg_i(q_n);dbg_s(" waiting; ");dbg_i(q_shown);dbg_s(" messages shown\n");
 dbg_s("album years (R18.2, Settings): setting ");dbg_i(dbg_db()?years_get(dbg_db()):-1);dbg_s(", last run result ");dbg_i(years_rc);
 if(years_err[0]){dbg_s("  ");dbg_s(years_err);}dbg_s(", runs ");dbg_i(years_runs);dbg_s(", settings rows drawn ");dbg_i(ss_rows);
 dbg_s(", toggles ");dbg_i(ss_toggles);dbg_s("\n");
 dbg_s("automatic playlists (R19): rows last shown - Playlist ");dbg_i(ap_rows[0]);dbg_s(", Automatic Playlists ");dbg_i(ap_rows[1]);dbg_s(", Top Songs ");dbg_i(ap_rows[2]);dbg_s(" (-2 not opened yet); screens opened ");dbg_i(ap_opens);dbg_s(", stock fallbacks ");dbg_i(ap_err);dbg_s("\n");
 dbg_s("playlist song menu (R19.1): opened ");dbg_i(sm_opened);dbg_s(", add to playlist ");dbg_i(sm_trips);dbg_s("\n");
 dbg_s("year tags read by the scan (R18.1): ");dbg_i(ys_tags);dbg_s(", years stored ");dbg_i(ys_years);dbg_s("\n");
 dbg_sql("SELECT COUNT(*) AS songs,SUM(year>0) AS with_year,MIN(NULLIF(year,0)) AS first,MAX(year) AS last FROM main.MEDIA_TABLE");
 dbg_s("\n==== library tidy-up (R14) ====\nresult: ");dbg_i(lib_rc);if(lib_err[0]){dbg_s("  ");dbg_s(lib_err);}dbg_s("\n");
 dbg_sql("SELECT path,name,album FROM temp.c_del ORDER BY path");
 dbg_sql("SELECT old,new,COUNT(*) AS tracks FROM temp.c_ren GROUP BY old,new ORDER BY old,new");
 /* R18: every album name found in more than one album folder, with what decides a split (main artist, year) */
 dbg_sql("SELECT album,adir,total,top,main,yr FROM temp.c_g WHERE album IN (SELECT album FROM temp.c_g GROUP BY album HAVING COUNT(*)>1) ORDER BY album,adir");
 dbg_sql("SELECT album,mode FROM temp.c_split ORDER BY album");
 dbg_sql("SELECT kind,COUNT(*) AS albums FROM main.CASSETTE_ALBUM_ORIG GROUP BY kind");
 dbg_sql("SELECT c.tbl,c.old,m.path AS new FROM temp.c_fav c LEFT JOIN main.MEDIA_TABLE m ON m.rowid=c.newr ORDER BY c.tbl,c.old");
 dbg_sql("SELECT tbl,COUNT(*) AS missing FROM temp.c_miss GROUP BY tbl");
 dbg_s("\n==== listening stats (R15), last refresh ====\nresult: ");dbg_i(stats_rc);if(stats_err[0]){dbg_s("  ");dbg_s(stats_err);}
 dbg_s("\nimported listens: ");dbg_i(stats_imported);dbg_s("  exported to .scrobbler.log: ");dbg_i(stats_exported);
 dbg_s("\nauto-playlists: ");dbg_i(stats_lists);dbg_s("  rewritten: ");dbg_i(stats_written);
 dbg_s("\nclock now: ");{char b[20];format_datetime(now(),b);dbg_s(b);}
 if(stats_clock_new){char b[20];dbg_s("  set from set-clock.txt: ");format_datetime(stats_clock_new,b);dbg_s(b);dbg_s(" (was ");format_datetime(stats_clock_old,b);dbg_s(b);dbg_s(") RTC: ");dbg_i(stats_clock_rtc);}
 dbg_s("\n");
 dbg_sql("SELECT COUNT(*) AS listens, SUM(clock_ok) AS dated, SUM(sent=1) AS exported, MIN(ts), MAX(ts) FROM main.CASSETTE_LISTEN");
 dbg_sql("SELECT * FROM main.CASSETTE_STATE");
 dbg_sql("SELECT ts, dur, path, name, artist FROM main.CASSETTE_LISTEN ORDER BY rowid DESC LIMIT 10");
 dbg_sql("SELECT p.id, a.name, (SELECT COUNT(*) FROM main.PLAYLIST_TABLE x WHERE x.id=p.id) AS n FROM main.CASSETTE_AUTO a LEFT JOIN main.PLAYLIST_TABLE p ON substr(p.path,1,length(p.path))='data\\playlist\\'||a.name||'.m3u'");
 dbg_s("\n==== database ====\n");
 dbg_sql("SELECT type,name FROM sqlite_master WHERE type='table' ORDER BY name");
 dbg_sql("SELECT COUNT(*) AS rows,COUNT(DISTINCT path) AS paths FROM MEDIA_TABLE");
 dbg_sql("SELECT rowid,id,path,name FROM MEDIA_TABLE LIMIT 5");
 dbg_sql("SELECT path,COUNT(*) AS n FROM MEDIA_TABLE GROUP BY path HAVING COUNT(*)>1 ORDER BY n DESC LIMIT 60");
 dbg_sql("SELECT rowid,id,path,name,album,ck_id,cue_id,has_child_file,begin_time,end_time,size FROM MEDIA_TABLE "
         "WHERE path IN (SELECT path FROM MEDIA_TABLE GROUP BY path HAVING COUNT(*)>1) ORDER BY path,rowid LIMIT 80");
 dbg_sql("SELECT rowid,id,path,name,album,ck_id,cue_id FROM MEDIA_TABLE WHERE album LIKE '%Souvlaki%' ORDER BY ck_id,rowid");
 dbg_sql("SELECT c.id,c.path,c.name,(SELECT COUNT(*) FROM MEDIA_TABLE m WHERE m.id=c.id AND m.path=c.path) AS same_id_and_path,"
         "(SELECT COUNT(*) FROM MEDIA_TABLE m WHERE m.path=c.path) AS same_path,(SELECT COUNT(*) FROM MEDIA_TABLE m WHERE m.id=c.id) AS same_id "
         "FROM COLLECT_TABLE c LIMIT 60");
 dbg_sql("SELECT id,path,name,cn FROM PLAYLIST_TABLE ORDER BY id");
 dbg_sql("SELECT * FROM MANAGER_TABLE LIMIT 20");
 dbg_list_tables();
 for(int i=0;i<dbg_ntables;i++){
  const char*n=dbg_tables[i];
  if(dbg_ends(n,"_TABLE")||(n[0]=='s'&&n[1]=='q'&&n[2]=='l'))continue;
  char q[96];int k=0;const char*a="SELECT rowid,id,path,name,cue_id FROM \"";
  while(*a)q[k++]=*a++;for(int j=0;n[j]&&k<80;j++)q[k++]=n[j];a="\" LIMIT 40";while(*a)q[k++]=*a++;q[k]=0;
  dbg_sql(q);
 }
 dbg_s("\n==== end ====\n");
}
