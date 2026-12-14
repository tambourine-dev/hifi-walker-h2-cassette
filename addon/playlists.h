/* R13: import .m3u / .m3u8 playlists from the SD card during "Update music
 * library", so they appear under Playlists like playlists made on the player.
 *
 * Stock behaviour: the playlist screen lists database playlists keyed
 * "data\playlist\<name>.m3u" (PLAYLIST_TABLE + one m3u_<id> table each).
 * The library scan (worker 0x4c1220 -> lg_music_update 0x50f320) never looks
 * at playlist files; only a boot-time migration (lg_check_m3u_data) imports
 * files placed in the internal /data/playlist folder.
 *
 * R13 wraps the scan call. After a successful scan, still on the scan thread
 * and before the "done" flag is raised, it walks a:\ (the SD card) with the
 * native directory API, and for each playlist file:
 *   - creates the database playlist with native lg_m3ufile_create3_v2,
 *   - resolves each entry to the player's path form (a:\dir\file.flac),
 *     skipping comments, URLs and files that do not exist,
 *   - adds entries with native lg_add_music_to_m3ulist2, using the same
 *     record fields as the stock importer (tags are read natively).
 * Supported entry forms: relative to the playlist (Music/x.flac, ../x.flac),
 * relative to a folder above the playlist (R13.1, see pl_locate),
 * card-absolute (/Music/x.flac, E:\Music\x.flac), player paths
 * (/mnt/sd_0/..., TF1:\..., TF2:\..., OTG:\...). '/' and '\' both work.
 * Encodings: UTF-8 (with or without BOM), UTF-16LE with BOM, and Latin-1 /
 * Windows-1252 bytes when a line is not valid UTF-8.
 *
 * Re-scans keep imported playlists in sync with the files. The names R13
 * created are recorded in /data/cassette-playlists.cfg; only those are ever
 * replaced or removed. A playlist made on the player with the same name is
 * left untouched and the file is skipped. Stale imports are removed only
 * after a complete walk, so a missing card or a cancelled scan removes nothing.
 *
 * Also fixed here: stock assigns a new playlist id as COUNT(*)+1. After a
 * playlist other than the last one is deleted, that id is still in use and
 * two playlists share one m3u_<id> table. playlist_max_id replaces the count
 * in lg_m3ufile_create3_v2 with MAX(id) (never less than the count), which
 * also fixes playlists created on the player and by HiBy Link.
 */
#define PL_MAX_DEPTH 10
#define PL_MAX_DIRS 4000
#define PL_MAX_LISTS 128
#define PL_NAME 64
#define PL_MAX_ENTRIES 3000
#define PL_LINE 1024
static int stats_dirty,stats_scan_active;static void stats_scan(void*db); /* R15, defined in stats.h */
static const u16 pl_dir[]=u"data\\playlist\\",pl_ext[]=u".m3u";
static const u16 pl_reg_path[]=u"/data/cassette-playlists.cfg",pl_reg_temp[]=u"/data/cassette-playlists.tmp";
static u16 pl_old[PL_MAX_LISTS][PL_NAME],pl_new[PL_MAX_LISTS][PL_NAME];
static int pl_old_n,pl_new_n,pl_dirs,pl_incomplete,pl_rel,pl_base;
static u32 pl_find[PL_MAX_DEPTH][144];
static u16 pl_cur[260],pl_key[260],pl_entry[260];
/* R13.1: pl_rec is written as u16/int fields; force alignment (R13 was aligned only by luck). */
static u8 pl_rec[0x964] __attribute__((aligned(8))),pl_raw[PL_LINE+2] __attribute__((aligned(4))),pl_chunk[2048] __attribute__((aligned(4)));
static u16 pl_line[PL_LINE+1];

static int wlen(const u16*s){int n=0;while(s[n])n++;return n;}
static int wsame(const u16*a,const u16*b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
static u16 pl_lower(u16 c){return c>='A'&&c<='Z'?c+32:c;}
static int pl_prefix(const u16*s,const char*p){while(*p){if(pl_lower(*s++)!=(u8)*p++)return 0;}return 1;}
static int pl_exit(void){return ((int(*)(void))0x4c1200)()!=0;}
static int pl_exists(const u16*p){return ((int(*)(const u16*,int))0x4916a0)(p,0)==0;}

/* ---- registry of playlists created by R13 ---------------------------------- */
static void pl_registry_load(void){
 pl_old_n=0;void*f=file_open(pl_reg_path);if(!f)return;
 u8 h[6];
 if(file_read(f,h,6)&&h[0]=='H'&&h[1]=='2'&&h[2]=='P'&&h[3]=='L'&&h[4]==1){
  int n=h[5];if(n>PL_MAX_LISTS)n=PL_MAX_LISTS;
  for(int i=0;i<n;i++){u8 l;if(!file_read(f,&l,1)||!l||l>=PL_NAME||!file_read(f,pl_old[pl_old_n],l*2))break;pl_old[pl_old_n][l]=0;pl_old_n++;}
 }
 file_close(f);
}
static void pl_registry_save(void){
 void*f=((void*(*)(const u16*,const char*))0x491000)(pl_reg_temp,"wb");if(!f)return;
 u8 h[6]={'H','2','P','L',1,(u8)pl_new_n};int ok=((int(*)(const void*,int,int,void*))0x4910e0)(h,1,6,f)==6;
 for(int i=0;ok&&i<pl_new_n;i++){u8 l=(u8)wlen(pl_new[i]);ok=((int(*)(const void*,int,int,void*))0x4910e0)(&l,1,1,f)==1&&((int(*)(const void*,int,int,void*))0x4910e0)(pl_new[i],2,l,f)==2*l;} /* R13.3: lfwrite returns bytes */
 if(((int(*)(void*))0x491080)(f))ok=0;
 if(ok)((int(*)(const u16*,const u16*))0x491300)(pl_reg_temp,pl_reg_path);
}
static int pl_in(u16 list[][PL_NAME],int n,const u16*name){for(int i=0;i<n;i++)if(wsame(list[i],name))return 1;return 0;}
static void pl_make_key(const u16*name){int n=0;for(int i=0;pl_dir[i];i++)pl_key[n++]=pl_dir[i];for(int i=0;name[i];i++)pl_key[n++]=name[i];for(int i=0;pl_ext[i];i++)pl_key[n++]=pl_ext[i];pl_key[n]=0;}
static void pl_remove(const u16*name){pl_make_key(name);((int(*)(const u16*))0x43a2c0)(pl_key);}

/* R13.3: R13-R13.2 never managed to save the registry (see pl_registry_save), so the
 * playlists they created look like the user's own and were skipped on every later scan.
 * A playlist with the same name as a card playlist file that has NO entries is taken over:
 * it was created empty by that bug (or by the user and never filled), so nothing is lost. */
static int pl_is_empty(const u16*key){
 void*db=dbg_db(),*st=0;int id=-1,n=-1;
 if(!db||((int(*)(void*,const char*,int,void**,void*))0x593e80)(db,"SELECT id FROM PLAYLIST_TABLE WHERE path=?",-1,&st,0)||!st)return 0;
 ((int(*)(void*,int,const void*,int,int))0x53e380)(st,1,key,-1,-1);           /* bind_text16, SQLITE_TRANSIENT */
 if(((int(*)(void*))0x57d360)(st)==100)id=((int(*)(void*,int))0x52b860)(st,0);
 ((int(*)(void*))0x55f420)(st);
 if(id<0)return 0;
 char q[48];const char*a="SELECT COUNT(*) FROM m3u_";int k=0;while(*a)q[k++]=*a++;
 char d[12];int m=0;do{d[m++]='0'+id%10;id/=10;}while(id);while(m)q[k++]=d[--m];q[k]=0;
 st=0;if(((int(*)(void*,const char*,int,void**,void*))0x593e80)(db,q,-1,&st,0)||!st)return 0;
 if(((int(*)(void*))0x57d360)(st)==100)n=((int(*)(void*,int))0x52b860)(st,0);
 ((int(*)(void*))0x55f420)(st);
 return n==0;
}

/* ---- text decoding ------------------------------------------------------------ */
/* UTF-8 with per-byte Latin-1 fallback (Windows-1252 bytes keep their Latin-1 meaning). */
static int pl_decode(const u8*s,int len,u16*out,int cap){
 int n=0,i=0;
 while(i<len&&n<cap-2){
  u32 c=s[i];int more=0;u32 min=0;
  if(c>=0xc2&&c<=0xdf){c&=31;more=1;min=0x80;}
  else if(c>=0xe0&&c<=0xef){c&=15;more=2;min=0x800;}
  else if(c>=0xf0&&c<=0xf4){c&=7;more=3;min=0x10000;}
  int ok=c<128||more;
  if(more){
   if(i+more>=len)ok=0;
   for(int j=1;ok&&j<=more;j++){if((s[i+j]&0xc0)!=0x80)ok=0;else c=(c<<6)|(s[i+j]&63);}
   if(ok&&(c<min||c>0x10ffff||(c>=0xd800&&c<=0xdfff)))ok=0;
  }
  if(!ok){out[n++]=s[i++];continue;}
  i+=more+1;
  if(c>=0x10000){c-=0x10000;out[n++]=0xd800+(c>>10);out[n++]=0xdc00+(c&1023);}else out[n++]=(u16)c;
 }
 out[n]=0;return n;
}

/* ---- path resolution ---------------------------------------------------------- */
/* m3u: full path of the playlist file (a:\dir\list.m3u); dirlen: chars up to and incl. its last '\'. */
static int pl_resolve(const u16*in,const u16*m3u,int dirlen,u16*out){
 while(*in==' '||*in=='\t')in++;
 int n=wlen(in);while(n&&(in[n-1]==' '||in[n-1]=='\t'||in[n-1]=='\r'))n--;
 if(!n||in[0]=='#'||n>=259)return 0;
 for(int i=0;i+2<n;i++)if(in[i]==':'&&(in[i+1]=='/'||in[i+1]=='\\')&&(in[i+2]=='/'||in[i+2]=='\\')&&i>1)return 0; /* URL */
 u16 t[260];for(int i=0;i<n;i++)t[i]=in[i]=='/'?'\\':in[i];t[n]=0;
 u16 drive=m3u[0];const u16*rest=0;pl_rel=0;
 if(pl_prefix(t,"tf1:")){drive='a';rest=t+4;}
 else if(pl_prefix(t,"tf2:")){drive='b';rest=t+4;}
 else if(pl_prefix(t,"otg:")){drive='c';rest=t+4;}
 else if(pl_prefix(t,"\\mnt\\sd_0\\")){drive='a';rest=t+9;}
 else if(pl_prefix(t,"\\mnt\\sd_1\\")){drive='b';rest=t+9;}
 else if(pl_prefix(t,"\\mnt\\udisk_0\\")){drive='c';rest=t+12;}
 else if(((t[0]|32)>='a'&&(t[0]|32)<='z')&&t[1]==':'){rest=t+2;}
 else if(t[0]=='\\')rest=t;
 u16 raw[520];int r=0;
 if(rest){raw[r++]=drive;raw[r++]=':';raw[r++]='\\';while(*rest=='\\')rest++;while(*rest&&r<518)raw[r++]=*rest++;}
 else{pl_rel=1;for(int i=0;i<dirlen&&r<518;i++)raw[r++]=m3u[i];for(int i=0;t[i]&&r<518;i++)raw[r++]=t[i];}
 raw[r]=0;
 /* Normalise: keep "x:\", collapse "\\", drop ".", resolve "..". */
 int o=3;out[0]=raw[0];out[1]=':';out[2]='\\';
 int seg[130],depth=0;
 for(int i=3;i<r;){
  while(i<r&&raw[i]=='\\')i++;
  int s=i;while(i<r&&raw[i]!='\\')i++;int len=i-s;
  if(!len||(len==1&&raw[s]=='.'))continue;
  if(len==2&&raw[s]=='.'&&raw[s+1]=='.'){if(depth){o=seg[--depth];}continue;}
  if(depth>=130||o+len+1>=259)return 0;
  seg[depth++]=o;if(o>3)out[o++]='\\';
  for(int k=0;k<len;k++)out[o++]=raw[s+k];
 }
 out[o]=0;
 return o>3&&out[o-1]!='\\';
}

/* ---- import one file ---------------------------------------------------------- */
static int pl_add_entry(const u16*path,int index){
 for(int i=0;i<0x964;i++)pl_rec[i]=0;
 u16*p=(u16*)(pl_rec+4),*nm=(u16*)(pl_rec+0x20c);
 int n=0;while(path[n]&&n<0x103){p[n]=path[n];n++;}p[n]=0;
 const u16*base=path;for(int i=0;path[i];i++)if(path[i]=='\\')base=path+i+1;
 n=0;while(base[n]&&n<0x103){nm[n]=base[n];n++;}nm[n]=0;
 *(int*)(pl_rec+0x418)=0;*(int*)(pl_rec+0x420)=-1;*(int*)(pl_rec+0x424)=-1;*(int*)(pl_rec+0x428)=index;
 return ((int(*)(void*,const u16*))0x439480)(pl_rec,pl_key);
}
/* R13.1: find an entry's file. Tools such as Antra write entries relative to the folder
 * ABOVE the playlist ("Album/01.flac" inside Album/Album.m3u), so the standard resolution
 * points one folder too deep. Order, first existing file wins:
 *   1. standard: relative to the playlist's folder (or absolute as written);
 *   2. relative entries only: the parent folder that worked for an earlier line, then
 *      each parent folder up to the card root;
 *   3. the bare file name in the playlist's folder.
 * Leaves the result in pl_entry. */
static int pl_locate(const u16*line,const u16*m3u,int dirlen){
 if(!pl_resolve(line,m3u,dirlen,pl_entry))return 0;
 if(pl_exists(pl_entry))return 1;
 if(!pl_rel)return 0;
 if(pl_base&&pl_resolve(line,m3u,pl_base,pl_entry)&&pl_exists(pl_entry))return 1;
 for(int p=dirlen-2;p>=2;p--){
  if(m3u[p]!='\\'||p+1==pl_base)continue;
  if(pl_resolve(line,m3u,p+1,pl_entry)&&pl_exists(pl_entry)){pl_base=p+1;return 1;}
 }
 const u16*b=line;for(int i=0;line[i];i++)if(line[i]=='/'||line[i]=='\\')b=line+i+1;
 return b!=line&&pl_resolve(b,m3u,dirlen,pl_entry)&&pl_exists(pl_entry);
}
static int pl_process_line(const u8*raw,int len,int utf16,const u16*m3u,int dirlen,int index){
 int n;
 if(utf16){n=0;for(int i=0;i+1<len&&n<PL_LINE;i+=2)pl_line[n++]=raw[i]|raw[i+1]<<8;pl_line[n]=0;}
 else pl_decode(raw,len,pl_line,PL_LINE+1);
 if(!pl_locate(pl_line,m3u,dirlen)){
  if(dbg_f&&pl_resolve(pl_line,m3u,dirlen,pl_entry)){
   dbg_s("  line: ");dbg_w(pl_line);dbg_s("\n    NOT FOUND. standard path: ");dbg_w(pl_entry);
   dbg_s("\n    open() finds it: ");dbg_s(dbg_openable(pl_entry)?"YES":"no");dbg_s("\n");
  }
  return index;
 }
 int r=pl_add_entry(pl_entry,index);
 if(dbg_f){dbg_s("  line: ");dbg_w(pl_line);dbg_s("\n    found: ");dbg_w(pl_entry);dbg_s("\n    add result: ");dbg_i(r);dbg_s("\n");}
 return index+1;
}
static void pl_fill(const u16*m3u,int dirlen){
 void*f=file_open(m3u);if(!f)return;
 pl_base=0;
 int got,len=0,first=1,utf16=0,half=0,count=0,overflow=0;u8 lo=0;
 while(count<PL_MAX_ENTRIES&&(got=((int(*)(void*,int,int,void*))0x4910a0)(pl_chunk,1,sizeof(pl_chunk),f))>0){
  int i=0;
  if(first){first=0;
   if(got>=3&&pl_chunk[0]==0xef&&pl_chunk[1]==0xbb&&pl_chunk[2]==0xbf)i=3;
   else if(got>=2&&pl_chunk[0]==0xff&&pl_chunk[1]==0xfe){i=2;utf16=1;}
  }
  for(;i<got&&count<PL_MAX_ENTRIES;i++){
   u8 c=pl_chunk[i];
   if(utf16){
    if(!half){lo=c;half=1;continue;}
    half=0;
    if(lo=='\n'&&c==0){if(!overflow)count=pl_process_line(pl_raw,len,1,m3u,dirlen,count);len=overflow=0;continue;}
    if(len+2<=PL_LINE){pl_raw[len++]=lo;pl_raw[len++]=c;}else overflow=1;
    continue;
   }
   if(c=='\n'){if(!overflow)count=pl_process_line(pl_raw,len,0,m3u,dirlen,count);len=overflow=0;continue;}
   if(len<PL_LINE)pl_raw[len++]=c;else overflow=1;
  }
  if(pl_exit())break;
 }
 if(len&&!overflow&&count<PL_MAX_ENTRIES)count=pl_process_line(pl_raw,len,utf16,m3u,dirlen,count);
 file_close(f);
}
static int pl_is_list(const u16*name){
 const u16*e=0;for(int i=0;name[i];i++)if(name[i]=='.')e=name+i;
 return e&&e!=name&&(ext_is(e+1,"m3u")||ext_is(e+1,"m3u8"));
}
static void pl_import(int dirlen,const u16*file){
 if(pl_new_n>=PL_MAX_LISTS)return;
 u16 name[PL_NAME];int n=0;
 const u16*dot=0;for(int i=0;file[i];i++)if(file[i]=='.')dot=file+i;
 while(file+n<dot&&n<PL_NAME-1){name[n]=file[n];n++;}
 if(n&&name[n-1]>=0xd800&&name[n-1]<=0xdbff)n--;
 name[n]=0;if(!n||pl_in(pl_new,pl_new_n,name))return;
 if(pl_in(pl_old,pl_old_n,name))pl_remove(name);
 int cr=((int(*)(const u16*,const u16*))0x43a100)(pl_dir,name),adopted=0;
 if(cr!=0){pl_make_key(name);if(pl_is_empty(pl_key)){pl_remove(name);adopted=1;cr=((int(*)(const u16*,const u16*))0x43a100)(pl_dir,name);}}
 if(dbg_f){dbg_s("\nPLAYLIST ");dbg_w(pl_cur);dbg_s("\n  name: ");dbg_w(name);dbg_s(adopted?"  (empty existing playlist taken over)":"");dbg_s("  create result: ");dbg_i(cr);dbg_s("\n");}
 if(cr!=0)return; /* player's own playlist or DB error */
 for(int i=0;i<=n;i++)pl_new[pl_new_n][i]=name[i];pl_new_n++;
 pl_make_key(name);
 pl_fill(pl_cur,dirlen);
}

/* ---- directory walk ----------------------------------------------------------- */
static void pl_walk(int depth){
 if(depth>=PL_MAX_DEPTH)return;
 if(++pl_dirs>PL_MAX_DIRS||pl_exit()){pl_incomplete=1;return;}
 int base=wlen(pl_cur);if(base+2>=259)return;
 u32*f=pl_find[depth];
 pl_cur[base]='*';pl_cur[base+1]=0;
 int ok=((int(*)(const u16*,void*,int))0x4914c0)(pl_cur,f,0)>=0;
 pl_cur[base]=0;
 if(!ok){if(!depth)pl_incomplete=1;return;}
 do{
  const u16*name=(const u16*)((u8*)f+0x1a);u32 attr=f[4];
  int n=wlen(name);
  if(name[0]=='.'||(attr&6)||base+n+2>=259)continue;
  for(int i=0;i<=n;i++)pl_cur[base+i]=name[i];
  if(attr&0x10){pl_cur[base+n]='\\';pl_cur[base+n+1]=0;pl_walk(depth+1);}
  else if(pl_is_list(name))pl_import(base,name);
  pl_cur[base]=0;
 }while(!pl_incomplete&&((int(*)(void*))0x491400)(f)==0);
 ((int(*)(void*))0x4915e0)(f);
}

void playlists_import(void){
 pl_registry_load();pl_new_n=pl_dirs=pl_incomplete=0;
 pl_cur[0]='a';pl_cur[1]=':';pl_cur[2]='\\';pl_cur[3]=0;
 pl_walk(0);
 for(int i=0;i<pl_old_n;i++){
  if(pl_in(pl_new,pl_new_n,pl_old[i]))continue;
  if(pl_incomplete){if(pl_new_n<PL_MAX_LISTS){int k=0;do{pl_new[pl_new_n][k]=pl_old[i][k];}while(pl_old[i][k++]);pl_new_n++;}}
  else pl_remove(pl_old[i]);
 }
 pl_registry_save();
}

/* Replaces `jalr lg_music_update` in the scan worker (0x4c12a0). */
int cassette_music_update(void){
 stats_scan_active=1;
 int r=((int(*)(void))0x50f320)();
 dbg_open();
 if(dbg_f){dbg_s("scan result: ");dbg_i(r);dbg_s("\n");}
 int t=now();
 if(r==0&&!pl_exit()){playlists_import();t_playlists=now()-t;t=now();}
 if(r==0&&!pl_exit()){library_tidy();t_tidy=now()-t;t=now();}
 if(r==0&&!pl_exit()){stats_scan(dbg_db());stats_dirty=2;t_dates=now()-t;} /* R15: file dates; rewrite the auto-playlists */
 dbg_report();dbg_close();
 stats_scan_active=0;
 return r;
}

/* Replaces lg_get_record_count_in_table(PLAYLIST_TABLE) in lg_m3ufile_create3_v2 (0x43a20c). */
int playlist_max_id(int table){
 int count=((int(*)(int))0x50b500)(table),max=-1;
 void**g=*(void***)0x789d50;void*db=g?g[0]:0;void*st=0;
 if(db&&((int(*)(void*,const char*,int,void**,void*))0x593e80)(db,"SELECT MAX(id) FROM PLAYLIST_TABLE",-1,&st,0)==0&&st){
  if(((int(*)(void*))0x57d360)(st)==100)max=((int(*)(void*,int))0x52b860)(st,0);
  ((int(*)(void*))0x55f420)(st);
 }
 return max>count?max:count;
}
