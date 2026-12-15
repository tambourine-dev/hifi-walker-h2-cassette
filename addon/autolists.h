/* R19: Music Library -> "Automatic Playlists".
 *
 * Music Library (lg_activity_music_category) has eight fixed rows from music_category.ini; row 3
 * ("Recently Played") becomes "Automatic Playlists". That opens the stock Playlist screen
 * (lg_activity_m3ufile) in a second mode, and its "Top Songs" row opens it in a third:
 *   ap_nav 0  Playlist            the user's playlists only (R15's auto-playlists are hidden; also in
 *                                 "Add to playlist" and in the Playlist row's count)
 *   ap_nav 1  Automatic Playlists Recently Played (the stock history list), Recently Added,
 *                                 Never Played, Top Songs
 *   ap_nav 2  Top Songs           All time ("Most played"), then each year followed by its months,
 *                                 newest first: 2027, December 2027 ... January 2027, 2026, ...
 * The player replaces the screen on every change (lg_start_activity2), so the mode is global: it is set
 * where a screen is opened (Music Library rows, the rows here, Back) and read when the list loads.
 * Add mode (act+0x134: "m3ufile::add", ...) always shows mode 0.
 *
 * Rows: lg_search_m3ufile fills the list with items {id, path, name}, 0x964 bytes; ap_search
 * builds them with our SQL instead of "SELECT * FROM PLAYLIST_TABLE". The song list finds a
 * playlist by its stored name (in_extern_protocol), so names stay; only the text shown (the second
 * list at act+0x110, text at +8) is replaced after loading. "Recently Played" and "Top Songs" are
 * rows with ids AP_ID_RECENT / AP_ID_TOP that ap_key handles itself.
 * Patch sites: patch_player.py r19_lists.
 */
#define AP_ID_RECENT (-2)
#define AP_ID_TOP    (-3)
#define AP_MAX 200
#define AP_S_CATEGORY ((const char*)0x6af2d4)       /* "lg_activity_category" */
#define AP_S_M3UFILE  ((const char*)0x6afbcc)       /* "lg_activity_m3ufile" */
#define AP_S_MUSICCAT ((const char*)0x6afbe0)       /* "lg_activity_music_category" */
#define AP_W_EMPTY    ((const u16*)0x6aa558)        /* L"" */
#define AP_W_PLAYLIST ((const u16*)0x6afa44)        /* L"playlist" */
#define AP_W_CAT_M3U  ((const u16*)0x6af54c)        /* L"category::m3ufile" */
#define AP_W_RECENT   ((const u16*)0x6af490)        /* L"recent" */
static int ap_nav;                 /* mode of the Playlist screen opened next / now */
static int ap_cur;                 /* mode of the list being loaded (only inside ap_load) */
static int ap_top_row=3;           /* row of "Top Songs" in Automatic Playlists (focus after Back) */
static u16 ap_disp[AP_MAX][40];static int ap_n;
static u8 ap_item[0x964];
static const u16 ap_t_auto[]=u"Automatic Playlists",ap_t_top[]=u"Top Songs",ap_t_lib[]=u"Music Library";

/* Join of PLAYLIST_TABLE with R15's names; the path is "data\playlist\<name>.m3u" (stats_list_id). */
#define AP_JOIN " FROM main.CASSETTE_AUTO a JOIN main.PLAYLIST_TABLE p ON substr(p.path,1,length(p.path))='data\\playlist\\'||a.name||'.m3u'"
static const char ap_sql_mine[]="SELECT p.id,p.path,p.name,NULL FROM main.PLAYLIST_TABLE p WHERE NOT EXISTS (SELECT 1 FROM main.CASSETTE_AUTO a"
 " WHERE substr(p.path,1,length(p.path))='data\\playlist\\'||a.name||'.m3u') ORDER BY p.rowid";
static const char ap_sql_auto[]="SELECT p.id,p.path,p.name,CASE a.name WHEN 'Recently added' THEN 'Recently Added' ELSE 'Never Played' END"
 AP_JOIN " WHERE a.name IN ('Recently added','Never played') ORDER BY a.name='Never played'";
static const char ap_sql_top[]="SELECT p.id,p.path,p.name,CASE WHEN a.name='Most played' THEN 'All time' ELSE substr(a.name,13) END"
 AP_JOIN " WHERE a.name='Most played' OR a.name LIKE 'Top songs - %'"
 " ORDER BY a.name<>'Most played',CAST(substr(a.name,-4) AS INT) DESC,length(a.name)<>16,"
 "instr('January February March April May June July August September October November December',substr(a.name,13,length(a.name)-17)) DESC";

static void ap_wcpy(u16*d,const u16*s,int max){int i=0;if(s)while(s[i]&&i<max-1){d[i]=s[i];i++;}d[i]=0;}
static int ap_weq(const u16*a,const u16*b){if(!a||!b)return 0;while(*a&&*a==*b){a++;b++;}return *a==*b;}
static void ap_ctx(int k,const void*v){((int(*)(int,const void*))0x421120)(k,v);}
static void ap_start(const char*from,const char*to){((int(*)(const char*,const char*))0x45e0e0)(from,to);}
static void ap_title(const u16*t){((int(*)(int,const void*))0x45c920)(2,t);}
static void*ap_get(void*list,int i){return list?((void*(*)(void*,int))field(list,0x2c))(list,i):0;}
static int ap_list_n(void*list){return list?((int(*)(void*))field(list,0x30))(list):0;}
static void*ap_view_data(void*view){return ((void*(*)(void*))0x47d100)(view);}
static void ap_ini(const char*ini,const char*key,u16*out){
 for(int i=0;i<0x104;i++)out[i]=0;((int(*)(const char*,const char*,u16*,int))0x44f3e0)(ini,key,out,0x104);out[0x103]=0;
}
static const u16*ap_col16(void*st,int i){return ((const u16*(*)(void*,int))0x545360)(st,i);}

/* One row: the list copies the item. disp is what the screen shows (for ap_load). */
static void ap_add(void*list,int id,const u16*path,const u16*name,const u16*disp){
 for(int i=0;i<0x964;i++)ap_item[i]=0;
 *(int*)ap_item=id;ap_wcpy((u16*)(ap_item+4),path,0x104);ap_wcpy((u16*)(ap_item+0x20c),name,0x104);
 ((int(*)(void*,void*))field(list,0x18))(list,ap_item);
 if(ap_n<AP_MAX)ap_wcpy(ap_disp[ap_n],disp?disp:name,40);
 ap_n++;
}
/* Rows of one query; -1 if it cannot run (CASSETTE_AUTO is made by R15's first auto-playlist run). */
static int ap_query(void*db,const char*sql,void*list){
 void*st;if(sq_prep(db,sql,&st)){sq_done(st);return -1;}
 int n=0;while(sq_step(st)==SQL_ROW){ap_add(list,sq_int(st,0),ap_col16(st,1),ap_col16(st,2),ap_col16(st,3));n++;}
 sq_done(st);return n;
}
static int ap_count(const char*sql){
 void*db=dbg_db(),*st;if(!db)return -1;
 int n=-1;if(!sq_prep(db,sql,&st)&&sq_step(st)==SQL_ROW)n=sq_int(st,0);sq_done(st);return n;
}
static int ap_tops(void){return ap_count("SELECT COUNT(*)" AP_JOIN " WHERE a.name='Most played' OR a.name LIKE 'Top songs - %'");}

/* Replaces lg_search_m3ufile(dir, list) where playlists are listed to the user (patch_player.py). */
int ap_search(const u16*dir,void*list){
 int(*stock)(const u16*,void*)=(int(*)(const u16*,void*))0x438680;
 void*db=dbg_db();
 int k=0;while(pl_dir[k]&&dir&&dir[k]==pl_dir[k])k++;
 if(!db||!list||pl_dir[k])return stock(dir,list);   /* a folder of .m3u files: stock */
 int mode=ap_cur,n=0;ap_n=0;
 if(mode==1){
  u16 t[0x104];ap_ini("music_category.ini","recent",t);if(!t[0])ap_wcpy(t,u"Recently Played",0x104);
  ap_add(list,AP_ID_RECENT,AP_W_EMPTY,u"Recently Played",t);
  int r=ap_query(db,ap_sql_auto,list);
  ap_top_row=ap_n;ap_add(list,AP_ID_TOP,AP_W_EMPTY,ap_t_top,ap_t_top);
  n=ap_n;ap_rows[1]=r<0?-1:n;
 }else{
  n=ap_query(db,mode==2?ap_sql_top:ap_sql_mine,list);
  if(n<0){ap_err++;return stock(dir,list);}
  ap_rows[mode==2?2:0]=n;
 }
 /* what lg_select_from_music_db(0xa6) records about the last list query */
 u8*g=*(u8**)0x789d50;if(g){*(int*)(g+0x4e4)=0xa6;*(int*)(g+0x4e0)=0xe;}
 return n;
}

/* Replaces `bal 0x43d0a0` (list loader) in the Playlist screen's on_create. */
int ap_load(void*act){
 int mode=act&&!*(int*)((u8*)act+0x134)?ap_nav:0;
 ap_cur=mode;ap_n=0;
 int r=((int(*)(void*))0x43d0a0)(act);
 ap_cur=0;
 if(mode&&r>0){
  void*l=field(act,0x110);int n=ap_list_n(l);
  for(int i=0;i<n&&i<ap_n&&i<AP_MAX;i++){u8*it=ap_get(l,i);if(it)ap_wcpy((u16*)(it+8),ap_disp[i],0x104);}
 }
 return r;
}
/* Replaces `bal 0x43e080` (title) in the Playlist screen's on_create; a0 = activity. */
void ap_screen_title(void*act){
 ((void(*)(void))0x43e080)();
 if(!act||*(int*)((u8*)act+0x134))return;
 if(ap_nav==1)ap_title(ap_t_auto);else if(ap_nav==2)ap_title(ap_t_top);
}

/* Context the Music Library sets before opening the Playlist screen (0x45a090), focus on `row`. */
static void ap_open_lists(int mode,int row,const char*from){
 ap_nav=mode;
 ap_ctx(0x15,AP_W_EMPTY);ap_ctx(2,AP_W_PLAYLIST);ap_ctx(1,AP_W_CAT_M3U);ap_ctx(3,AP_W_CAT_M3U);
 ap_ctx(5,(void*)row);ap_ctx(6,0);
 ap_title(mode==2?ap_t_top:ap_t_auto);
 ap_start(from,AP_S_M3UFILE);ap_opens++;
}
/* Recently Played: what the Music Library's row did (0x45a074 + 0x459f30). */
static void ap_open_recent(void){
 u16 t[0x104];ap_ini("music_category.ini","recent",t);if(t[0])ap_title(t);
 ap_ctx(0x15,AP_W_EMPTY);ap_ctx(2,AP_W_RECENT);ap_ctx(1,AP_W_RECENT);ap_ctx(5,0);ap_ctx(6,0);
 ap_start(AP_S_MUSICCAT,AP_S_CATEGORY);ap_opens++;
}

/* Playlist screen key listener (stock 0x43e760). */
int ap_key(void*view,int*ev){
 int(*stock)(void*,int*)=(int(*)(void*,int*))0x43e760;
 void*act=view?ap_view_data(view):0;int mode=ap_nav;
 if(!act||!ev||!mode||*(int*)((u8*)act+0x134)||!field(act,0x108))return stock(view,ev);
 void*pop=field(act,0xfc);int plain=!pop||(*(int*)((u8*)pop+0x4c)&2);
 if(ev[1]!=2||!plain)return stock(view,ev);
 if(ev[2]==0x20){                                   /* Back */
  if(mode==2)ap_open_lists(1,ap_top_row,AP_S_M3UFILE);
  else{ap_nav=0;ap_ctx(0x15,AP_W_EMPTY);ap_ctx(1,AP_W_RECENT);ap_ctx(5,0);ap_ctx(6,0);ap_start(AP_S_M3UFILE,AP_S_MUSICCAT);}
  return 1;
 }
 if(ev[2]!=0x10&&ev[2]!=0x800)return stock(view,ev);
 void*lv=field(act,0x108);int row=((int(*)(void*))field(lv,0x9c))(lv);
 int*it=ap_get(field(act,0x10c),row);if(!it)return stock(view,ev);
 if(*it!=AP_ID_RECENT&&*it!=AP_ID_TOP)return stock(view,ev);   /* a real playlist: stock (open, menu) */
 if(ev[2]==0x800)return 1;                          /* no Delete/Rename menu for these two rows */
 if(*it==AP_ID_RECENT)ap_open_recent();
 else if(ap_tops()>0)ap_open_lists(2,0,AP_S_M3UFILE);
 else ((int(*)(void*,int))0x442460)(act,1);         /* lg_m3ulist_dialog_create: nothing found */
 return 1;
}

/* Back from Recently Played (lg_activity_category list type 1; stock went to the Music Library). */
void ap_recent_back(void){ap_open_lists(1,0,AP_S_CATEGORY);}

/* ---- Music Library ------------------------------------------------------------------------ */
/* Replaces `jalr lg_get_text_to_list` in on_create: row 3 is "Automatic Playlists". */
int ml_texts(const char*ini,const char**keys,int n,void*list){
 int r=((int(*)(const char*,const char**,int,void*))0x421d80)(ini,keys,n,list);
 u16*t=ap_get(list,3);if(t)ap_wcpy(t,ap_t_auto,0x104);
 return r;
}
/* Replaces `bal 0x459220` (number shown in a row; checked before OK): Playlist counts only the
 * user's playlists, Automatic Playlists its rows. */
int ml_count(int row){
 if(row==2){int n=ap_count("SELECT COUNT(*) FROM main.PLAYLIST_TABLE p WHERE NOT EXISTS (SELECT 1 FROM main.CASSETTE_AUTO a"
   " WHERE substr(p.path,1,length(p.path))='data\\playlist\\'||a.name||'.m3u')");if(n>=0)return n;}
 if(row==3){int n=ap_count("SELECT COUNT(*)" AP_JOIN " WHERE a.name IN ('Recently added','Never played')");return 2+(n>0?n:0);}
 return ((int(*)(int))0x459220)(row);
}
/* Replaces `bal 0x4598c0` (title from music_category.ini) in on_create. */
void ml_title(void){
 u16 t[0x104];ap_ini("music_category.ini","title",t);
 if(ap_weq(t,u"Music Classification"))ap_wcpy(t,ap_t_lib,0x104);
 ap_title(t);
}
/* Music Library key listener (stock 0x459e20): OK on row 3 opens Automatic Playlists. */
int ml_key(void*view,int*ev){
 int(*stock)(void*,int*)=(int(*)(void*,int*))0x459e20;
 void*act=view?ap_view_data(view):0;
 if(act&&ev&&field(act,0x100)&&field(act,0xfc)&&ev[1]>=2&&ev[1]<=4&&(ev[2]==0x10||ev[2]==0x800)){
  void*lv=field(act,0xfc);int row=((int(*)(void*))field(lv,0x9c))(lv);
  if(row==3){ap_open_lists(1,0,AP_S_CATEGORY);return 1;}
  if(row==2)ap_nav=0;
 }
 return stock(view,ev);
}
