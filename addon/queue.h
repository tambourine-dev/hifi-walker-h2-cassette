/* R17: play queue.
 *
 * Adding (library song lists, lg_activity_category):
 *  - M (short press) on a song opens the song menu; R17 makes it "Add to queue" / "Add to playlist"
 *    (stock: Add to playlist / Add to favourites / Remove from favourites; favourites stay in the
 *    now-playing screen's menu and in the Favourites list).
 *  - A long press on a song adds it to the queue directly (except holding M in the All songs list,
 *    which keeps the letter jump).
 *  A short message confirms it ("Added to queue" with the number of queued songs).
 * The song's record (the player's track record, 0x964 bytes, as the list gives it) is copied into
 * the queue; nothing in the player's tables changes.
 *
 * Playing: queued songs play after the current song, in the order added, then the list continues
 * where it was. lg_music_player_next asks 0x42f440 for the next list position and then opens the
 * position's record (0x4321a0, through the list's get method). With songs queued, R17 keeps the
 * list position and hands 0x4321a0 the queued record instead, so the list position, shuffle order
 * and repeat mode stay the player's own. Previous while a queued song plays goes back to the song
 * that was playing before the queue.
 * Patch sites: patch_player.py r17_queue.
 */
#define Q_REC        0x964        /* the player's track record */
#define Q_MAX        50
#define Q_PLAYER     ((u8*)0x7827f0)   /* global_music_player */
#define Q_NEXT_INDEX 0x42f440     /* next/prev list position (player, a1 = 1 next / 0 prev) */
#define Q_PLAY_POS   0x4321a0     /* open the record at the list position */
#define Q_COMMON_DLG 0x4821a0     /* lg_common_dialog_create(activity, menu, 0) */
#define Q_FAST_DLG   0x45a820     /* lg_fast_choose_dialog_create(activity): letter jump */
#define Q_MENU_CB    0x456780     /* the song menu's choice handler (0: add to playlist) */
#define Q_CREATE     0x45ed20     /* lg_create_object */
#define Q_DESTROY    0x45ee00     /* lg_destroy_object */
#define Q_TIMEOUT    0x47e2c0     /* lg_dialog_set_timeout */
#define Q_MSG_KEY    0x45af60     /* the message dialogs' own handlers (lg_collect_dialog_create) */
#define Q_MSG_DONE   0x45b440

static u8 q_recs[Q_MAX][Q_REC] __attribute__((aligned(8)));   /* records hold 16/32-bit fields */
static int q_head;              /* queued songs: q_recs[(q_head+i)%Q_MAX], i < q_n (q_n: debug.h) */
static u8 q_cur[Q_REC] __attribute__((aligned(8)));   /* the queued song being opened / playing */
static int q_pending;           /* next: the list position was kept, open the queued song */
static int q_playing;           /* a queued song is playing (q_cur) */
static u16 q_msg[64];

/* ---------------------------------------------------------------- adding */
static int q_song_list(int type){return type==0||type==1||type==2||type==4||type==6||type==8;}
static u8*q_selected(void*act){
 void*list=field(act,0xfc),*data=field(act,0x100);
 if(!list||!data)return 0;
 int i=((int(*)(void*))field(list,0x9c))(list);
 return ((u8*(*)(void*,int))field(data,0x2c))(data,i);
}
static int q_msg_init(void*dlg){
 ((void(*)(void*,int))field(dlg,0x68))(dlg,1);
 ((void(*)(void*,const u16*,int,int))field(dlg,0x64))(dlg,q_msg,0,0);
 ((void(*)(void*,int))Q_TIMEOUT)(dlg,2000);
 return 0;
}
/* A short message, the way lg_collect_dialog_create shows "Added to favourites". */
static void q_message(void*act,const char*text,int num){
 int n=0;while(*text&&n<50)q_msg[n++]=(u8)*text++;
 if(num>=0){q_msg[n++]=' ';q_msg[n++]='(';char t[8];int k=0;do{t[k++]=(char)('0'+num%10);num/=10;}while(num);while(k)q_msg[n++]=t[--k];q_msg[n++]=')';}
 q_msg[n]=0;
 void*d=((void*(*)(int,const char*))Q_CREATE)(8,(const char*)0x6af840);   /* "lg_dialog_msg" */
 if(!d)return;
 ((void(*)(void*,void*,void*))field(d,0x6c))(d,(void*)q_msg_init,(void*)Q_MSG_KEY);
 if(((int(*)(void*,void*,int,int,int,int))field(d,0x58))(d,act,0,0,0x140,0x140)){((void(*)(void*))Q_DESTROY)(d);return;}
 ((void(*)(void*,void*))field(d,0x70))(d,(void*)Q_MSG_DONE);
 q_shown++;
}
static void q_add_rec(void*act,u8*r){
 if(!r||!*(u16*)(r+4))return;                       /* no song (or an empty path) */
 void(*lock)(void)=field(Q_PLAYER,0x44),(*unlock)(void)=field(Q_PLAYER,0x48);
 if(lock)lock();                                     /* the player thread takes songs out under it */
 int full=q_n>=Q_MAX;
 if(!full){memcpy(q_recs[(q_head+q_n)%Q_MAX],r,Q_REC);q_n++;q_added++;}
 int n=q_n;
 if(unlock)unlock();
 if(full)q_message(act,"Queue is full",Q_MAX);else q_message(act,"Added to queue",n);
}
static void q_add(void*act){q_add_rec(act,q_selected(act));}

/* Replaces the song menu's choice handler: 0 = Add to queue, 1 = Add to playlist (the stock 0). */
int q_menu_choice(void*act,int i){
 if(i==0){if(act)q_add(act);return 0;}
 return ((int(*)(void*,int))Q_MENU_CB)(act,i-1);
}
/* Replaces `jalr lg_common_dialog_create` for the song menu (0x4574dc): turn the activity's song
 * menu (+0x184: count, three 64-character texts, activity, choice handler) into
 * Add to queue / Add to playlist before showing it. The Favourites list's own menu (+0x188) is kept. */
int q_menu_open(void*act,u8*menu,int a2){
 if(act&&menu&&menu==field(act,0x184)&&*(void**)(menu+0x288)!=(void*)q_menu_choice){
  memcpy(menu+0x84,menu+4,0x80);                    /* "Add to playlist" (the player's own text) */
  static const char t[]="Add to queue";u16*d=(u16*)(menu+4);int k=0;while(t[k]){d[k]=(u8)t[k];k++;}d[k]=0;
  *(int*)menu=2;*(void**)(menu+0x288)=(void*)q_menu_choice;
 }
 return ((int(*)(void*,void*,int))Q_COMMON_DLG)(act,menu,a2);
}
/* Long press in the list (key event type 3/4, the first one: activity+0x190 was 0). Replaces the
 * stock handling at 0x4573ec, which opened the letter jump for M (0x800) in the All songs, Album,
 * Genre and Artist lists and ignored everything else. */
void q_long_press(u8*act,u32*ev){
 int type=*(int*)(act+0x18c),key=ev[2];
 *(int*)(act+0x190)=1;                               /* the rest of this press is used up */
 if((key==0x10||key==0x800)&&q_song_list(type)&&!(key==0x800&&type==2)){q_add(act);return;}
 if(key==0x800&&(type==2||type==3||type==5||type==7))((void(*)(void*))Q_FAST_DLG)(act);
}

/* ---------------------------------------------------------------- playing */
static int q_position(void){
 u8*p=Q_PLAYER;return *(int*)(p+0x2c)+*(int*)(p+0x38)+*(int*)(p+0x34);   /* as 0x42f440 returns it */
}
static u8*q_get(void*list,int i){(void)list;(void)i;return q_cur;}
static int q_same_path(const u8*a,const u16*b){const u16*x=(const u16*)(a+4);while(*x&&*x==*b){x++;b++;}return *x==*b;}

/* lg_music_player_next: `bal 0x42f440` (0x4325f8). With songs queued, keep the list position. */
int q_next_index(int a0,int dir,int*changed){
 u8*p=Q_PLAYER;
 if(q_n>0&&field(p,0x28)&&*(int*)(p+0x2c)>=0){q_pending=1;*changed=1;return q_position();}
 q_playing=0;
 return ((int(*)(int,int,int*))Q_NEXT_INDEX)(a0,dir,changed);
}
/* lg_music_player_next: `bal 0x4321a0` (0x432728): open the queued song instead of the list's. */
int q_play_position(int a0){
 u8*p=Q_PLAYER;void*list=field(p,0x28);
 if(!q_pending||!list||q_n<=0){q_pending=0;return ((int(*)(int))Q_PLAY_POS)(a0);}
 q_pending=0;
 memcpy(q_cur,q_recs[q_head],Q_REC);q_head=(q_head+1)%Q_MAX;q_n--;
 void**get=(void**)((u8*)list+0x2c),*own=*get;
 *get=(void*)q_get;int r=((int(*)(int))Q_PLAY_POS)(a0);*get=own;
 q_playing=1;q_played++;
 return r;
}
/* lg_music_player_prev: `bal 0x42f440` (0x432418). During a queued song: back to the list's song. */
int q_prev_index(int a0,int dir,int*changed){
 u8*p=Q_PLAYER;
 if(q_playing&&field(p,0x28)&&*(int*)(p+0x2c)>=0&&q_same_path(q_cur,(const u16*)(p+0x4c))){
  q_playing=0;*changed=1;return q_position();
 }
 q_playing=0;
 return ((int(*)(int,int,int*))Q_NEXT_INDEX)(a0,dir,changed);
}
