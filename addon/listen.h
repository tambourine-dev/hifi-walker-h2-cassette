/* R15: listen counting and resume for long files. Runs on the player's own message thread
 * (lg_music_playing_running 0x432760), which loops every 10 ms whether the screen is on or off:
 * patch_player.py replaces its `jalr lg_delay` (0x432850) with `jal listen_delay`.
 *
 * Every ~0.5 s: current path (get_param 2), position and length (get_param 5), state (0 = playing).
 * Only time actually played counts: jumps (seeking) are not added. A listen is recorded once per
 * play when the played time reaches half the track or 4 minutes (Last.fm's rule; tracks shorter
 * than 30 s never count). Restarting the same track (repeat one, "previous") is a new play.
 *
 * A listen is one appended line in /data/cassette-listens.log: "start time \t length ms \t path\n".
 * No database work happens on this thread; stats.h imports the log on the UI thread.
 *
 * Resume: for files of 20 minutes or more, the position is remembered per file (32 most recent,
 * /data/cassette-resume.cfg) when leaving the track, when pausing and every minute. Starting such a
 * file again continues there, using the same calls as the native seek message (0x432904).
 * Positions in the first or last minute are not kept. */
#define LS_PERIOD 50            /* x 10 ms */
#define LS_LONG (20*60*1000)
#define RS_MAX 32
static u16 ls_path[260];
static int ls_cnt,ls_acc,ls_last,ls_total,ls_counted,ls_start,ls_state=-1,ls_since_save;
typedef struct{u16 path[260];int pos;}Resume;
static Resume rs[RS_MAX];static int rs_n=-1,rs_pending=-1;
static const u16 ls_log_path[]=u"/data/cassette-listens.log",rs_path[]=u"/data/cassette-resume.cfg",rs_temp[]=u"/data/cassette-resume.tmp";
static u8 ls_line[1100];
int cassette_unicode_to_utf8(const u16*s,u8*d);

static void ls_append(void){
 int n=0;char t[12];
 int v=ls_start;int k=0;if(v<0)v=0;do{t[k++]=(char)('0'+v%10);v/=10;}while(v);while(k)ls_line[n++]=(u8)t[--k];ls_line[n++]='\t';
 v=ls_total;k=0;if(v<0)v=0;do{t[k++]=(char)('0'+v%10);v/=10;}while(v);while(k)ls_line[n++]=(u8)t[--k];ls_line[n++]='\t';
 n+=cassette_unicode_to_utf8(ls_path,ls_line+n);
 for(int i=0;i<n;i++)if(ls_line[i]=='\n'||ls_line[i]=='\r')ls_line[i]=' ';
 ls_line[n++]='\n';
 void*f=((void*(*)(const u16*,const char*))0x491000)(ls_log_path,"ab");if(!f)return;
 ((int(*)(const void*,int,int,void*))0x4910e0)(ls_line,1,n,f);
 ((int(*)(void*))0x491080)(f);
}

/* ---- resume ---------------------------------------------------------------------- */
static void rs_load(void){
 rs_n=0;void*f=((void*(*)(const u16*,const char*))0x491000)(rs_path,"rb");if(!f)return;
 u8 h[6];
 if(((int(*)(void*,int,int,void*))0x4910a0)(h,1,6,f)==6&&h[0]=='H'&&h[1]=='2'&&h[2]=='R'&&h[3]=='S'&&h[4]==1){
  int n=h[5]>RS_MAX?RS_MAX:h[5];
  for(int i=0;i<n;i++){u8 l;int pos;
   if(((int(*)(void*,int,int,void*))0x4910a0)(&l,1,1,f)!=1||!l||((int(*)(void*,int,int,void*))0x4910a0)(rs[rs_n].path,1,2*l,f)!=2*l||((int(*)(void*,int,int,void*))0x4910a0)(&pos,1,4,f)!=4)break;
   rs[rs_n].path[l]=0;rs[rs_n].pos=pos;rs_n++;}
 }
 ((int(*)(void*))0x491080)(f);
}
static void rs_save(void){
 void*f=((void*(*)(const u16*,const char*))0x491000)(rs_temp,"wb");if(!f)return;
 u8 h[6]={'H','2','R','S',1,(u8)rs_n};int ok=((int(*)(const void*,int,int,void*))0x4910e0)(h,1,6,f)==6;
 for(int i=0;ok&&i<rs_n;i++){int l=0;while(rs[i].path[l]&&l<255)l++;u8 b=(u8)l;
  ok=((int(*)(const void*,int,int,void*))0x4910e0)(&b,1,1,f)==1&&((int(*)(const void*,int,int,void*))0x4910e0)(rs[i].path,1,2*l,f)==2*l
     &&((int(*)(const void*,int,int,void*))0x4910e0)(&rs[i].pos,1,4,f)==4;}
 if(((int(*)(void*))0x491080)(f))ok=0;
 if(ok)((int(*)(const u16*,const u16*))0x491300)(rs_temp,rs_path);
}
static int rs_find(const u16*p){for(int i=0;i<rs_n;i++){int k=0;while(rs[i].path[k]&&rs[i].path[k]==p[k])k++;if(rs[i].path[k]==p[k])return i;}return -1;}
/* Remember (pos>0) or forget (pos<=0) a position; the newest entry goes first. */
static void rs_put(const u16*p,int pos){
 if(rs_n<0)rs_load();
 int i=rs_find(p);
 if(pos<=0){if(i<0)return;for(int j=i;j<rs_n-1;j++)rs[j]=rs[j+1];rs_n--;rs_save();return;}
 if(i>=0&&rs[i].pos==pos)return;
 if(i<0)i=rs_n<RS_MAX?rs_n++:RS_MAX-1;
 for(;i>0;i--)rs[i]=rs[i-1];
 int k=0;while(p[k]&&k<259){rs[0].path[k]=p[k];k++;}rs[0].path[k]=0;rs[0].pos=pos;
 rs_save();
}
static void rs_keep(void){ /* the current long track's position (ls_last) */
 if(ls_total<LS_LONG||!ls_path[0])return;
 rs_put(ls_path,ls_last>=60000&&ls_last<ls_total-60000?ls_last:0);ls_since_save=0;
}

/* ---- tick ----------------------------------------------------------------------- */
static void listen_step(void){
 typedef int(*GP)(int,void*,void*);
 u16 path[260];path[0]=0;((GP)0x430080)(2,path,0);path[259]=0;
 int el=0,tot=0;((GP)0x430080)(5,&el,&tot);
 int st=((int(*)(void))0x430cc0)();
 int same=1;for(int i=0;i<260;i++){if(path[i]!=ls_path[i]){same=0;break;}if(!path[i])break;}
 if(!same){
  rs_keep();
  for(int i=0;i<260;i++){ls_path[i]=path[i];if(!path[i])break;}
  ls_acc=0;ls_counted=0;ls_last=el;ls_total=tot;ls_start=now();ls_since_save=0;rs_pending=-1;
  if(path[0]){if(rs_n<0)rs_load();int i=rs_find(path);if(i>=0)rs_pending=rs[i].pos;}
 }
 if(!path[0]){ls_state=st;return;}
 if(tot>0)ls_total=tot;
 if(rs_pending>0&&st==0&&ls_total>=LS_LONG){
  if(el<5000&&rs_pending<ls_total-60000){
   ((int(*)(int,int,int))0x42fac0)(0x12,0,0);((int(*)(int))0x431640)(rs_pending);((int(*)(void))0x430de0)();
   el=rs_pending;
  }
  rs_pending=-1;ls_last=el;
 }
 if(st==0){
  int d=el-ls_last;
  if(el<3000&&ls_last>el+5000){ls_acc=0;ls_counted=0;ls_start=now();} /* same track again */
  else if(d>0&&d<=3000)ls_acc+=d;                                       /* normal play; seeks don't count */
  ls_since_save+=LS_PERIOD*10;
 }
 ls_last=el;
 if(!ls_counted&&ls_total>=30000&&(2*ls_acc>=ls_total||ls_acc>=240000)){ls_counted=1;ls_append();}
 if(ls_total>=LS_LONG&&((st!=0&&ls_state==0)||ls_since_save>=60000))rs_keep();
 ls_state=st;
}
/* Replaces `jalr lg_delay` (a0 = 10) in the player thread loop. */
void listen_delay(int ms){
 if(++ls_cnt>=LS_PERIOD){ls_cnt=0;listen_step();}
 ((void(*)(int))0x48a100)(ms);
}
