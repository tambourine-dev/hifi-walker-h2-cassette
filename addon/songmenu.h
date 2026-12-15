/* R19.1: the song menu inside a playlist (lg_activity_m3ulist).
 *
 * M (short press) on a song: Add to queue / Add to playlist / Delete. The stock menu offered
 * Play / Add to favourites / Remove from favourites / Delete; OK already plays the song, and
 * favourites stay in the now-playing screen's menu. A long press on OK adds the song to the
 * queue (stock: nothing). Both as in the library lists (R17, queue.h); the menu adds Delete.
 *
 * Activity (lg_activity_m3ulist):
 *   +0x48  the "from" label    +0xfc  song menu: count, up to 5 texts of 0x80 bytes from +4,
 *   +0x100 list view                  +0x284 activity, +0x288 choice handler
 *   +0x104 the songs (prep list, 0x2c = get record)
 * Stock choice handler 0x43ba60: 0 play, 1 add to favourites, 2 remove from favourites,
 * 3 delete (asks first; lg_dialog_ok_cancel_create with 0x43c040).
 *
 * Add to playlist goes to the stock "add to playlist" screen (lg_activity_m3ufile_operate) the
 * way the library's song menu does (0x456934..0x4569bc): context 0x1b = the song's record (the
 * context keeps a copy), 0x19 = its row, 0x1a = context 1, 0x18 = the screen to return to.
 * Coming back to the playlist (after adding, and on Back) starts the song list with the
 * "from" label lg_activity_m3ufile, so its own Back still returns to the playlist list exactly
 * as when it was opened from there (0x43aa00 branches on that label). The stock operate screen
 * only knows how to return to lg_activity_category and lg_activity_explorer.
 * "Create new playlist" (the add screen's first row, lg_activity_m3ufile_type) adds the song and shows
 * the same dialogs; its Back returns to the song list (as for the library). Like the stock flow
 * from the library, it pops two remembered rows (0x443838), so the playlist list may come back on
 * its first row instead of the playlist's.
 * Patch sites: patch_player.py r19_song_menu.
 */
#define SM_S_M3ULIST  0x6af350   /* "lg_activity_m3ulist" */
#define SM_S_M3UFILE  0x6afbcc   /* "lg_activity_m3ufile" */
#define SM_S_OPERATE  0x6afd68   /* "lg_activity_m3ufile_operate" */
#define SM_S_PL_INI   0x6afc08   /* "playlist.ini" */
#define SM_S_ADD_PL   0x6b04ec   /* "add_playlist" (the library song menu's text) */
#define SM_STOCK_CB   0x43ba60   /* the song list's menu choice handler */
#define SM_STOCK_KEY  0x43c1a0   /* the song list's key listener */
#define SM_OP_KEY     0x43ee60   /* the add-to-playlist screen's key listener */
#define SM_TYPE_KEY   0x4438c0   /* the new-playlist screen's key listener */
#define SM_CTX_GET    0x4215a0

static int sm_long;              /* this key press has already opened the menu */

static void*sm_ctx_get(int k){return ((void*(*)(int))SM_CTX_GET)(k);}
static int sm_streq(const char*a,const char*b){if(!a||!b)return 0;while(*a&&*a==*b){a++;b++;}return *a==*b;}
static int sm_row(void*act){void*l=field(act,0x100);return l?((int(*)(void*))field(l,0x9c))(l):-1;}
static u8*sm_selected(void*act){
 void*data=field(act,0x104);int i=sm_row(act);
 if(!data||i<0)return 0;
 return ((u8*(*)(void*,int))field(data,0x2c))(data,i);
}
static void sm_text(u8*slot,const char*t){u16*d=(u16*)slot;int k=0;while(t[k]&&k<63){d[k]=(u8)t[k];k++;}d[k]=0;}

static void sm_add_to_playlist(void*act){
 u8*r=sm_selected(act);
 if(!r||!*(u16*)(r+4)||*(u32*)(r+0x418)>=3)return;   /* no song, or not a file (as 0x456810) */
 ap_ctx(0x1b,r);
 ap_ctx(0x19,(void*)sm_row(act));
 ap_ctx(0x1a,sm_ctx_get(1));
 ap_ctx(5,0);
 ap_ctx(0x18,(void*)SM_S_M3ULIST);
 sm_trips++;
 ap_start((const char*)SM_S_M3ULIST,(const char*)SM_S_OPERATE);
}

/* The menu's choice handler: 0 Add to queue, 1 Add to playlist, 2 Delete (stock 3). */
int sm_choice(void*act,int i){
 if(!act)return 0;
 if(i==0){q_add_rec(act,sm_selected(act));return 0;}
 if(i==1){sm_add_to_playlist(act);return 0;}
 if(i==2)return ((int(*)(void*,int))SM_STOCK_CB)(act,3);
 return 0;
}
/* Replaces `jalr lg_common_dialog_create` (0x43c308) for the M menu: turn the stock menu into
 * Add to queue / Add to playlist / Delete before showing it (once per screen: the menu is
 * allocated in on_create). */
int sm_menu_open(void*act,u8*menu,int a2){
 if(act&&menu&&menu==field(act,0xfc)&&*(void**)(menu+0x288)!=(void*)sm_choice){
  memcpy(menu+0x104,menu+0x184,0x80);              /* Delete (the player's own text) */
  u16 t[0x104];t[0]=0;
  ((int(*)(const char*,const char*,u16*,int))0x44f3e0)((const char*)SM_S_PL_INI,(const char*)SM_S_ADD_PL,t,0x104);
  if(t[0]){int k=0;while(t[k]&&k<63){((u16*)(menu+0x84))[k]=t[k];k++;}((u16*)(menu+0x84))[k]=0;}
  else sm_text(menu+0x84,"Add to playlist");
  sm_text(menu+4,"Add to queue");
  *(int*)menu=3;*(void**)(menu+0x288)=(void*)sm_choice;
 }
 sm_opened++;
 return ((int(*)(void*,void*,int))Q_COMMON_DLG)(act,menu,a2);
}
/* The song list's key listener: a long press on OK queues the song (the first long event of the
 * press; type 1 = key down starts a new press). Everything else: stock. */
int sm_key(void*view,int*ev){
 int t=ev?ev[1]:0,k=ev?ev[2]:0;
 if(t==1)sm_long=0;
 if((t==3||t==4)&&k==0x10){
  void*act=view?ap_view_data(view):0;
  if(!sm_long&&act){
   sm_long=1;
   void*l=field(act,0x100);
   if(l&&*(int*)((u8*)l+0xc0)>0)q_add_rec(act,sm_selected(act));
  }
  return 1;
 }
 return ((int(*)(void*,int*))SM_STOCK_KEY)(view,ev);
}

/* Back to the playlist's song list, as if it had been opened from the playlist list. */
static void sm_return(const char*from){
 ap_ctx(1,sm_ctx_get(0x1a));
 ap_ctx(5,sm_ctx_get(0x19));
 ap_ctx(6,0);
 ap_start(from,(const char*)SM_S_M3ULIST);
}
/* The add-to-playlist screen's key listener: Back returns to the song list when the song list
 * opened it (context 0x18); the stock handler would do nothing. */
int sm_op_key(void*view,int*ev){
 if(ev&&ev[1]==2&&ev[2]==0x20&&sm_streq(sm_ctx_get(0x18),(const char*)SM_S_M3ULIST)){
  sm_return((const char*)SM_S_M3UFILE);
  return 1;
 }
 return ((int(*)(void*,int*))SM_OP_KEY)(view,ev);
}
/* The new-playlist screen's key listener (lg_activity_m3ufile_type, reached from the add-to-playlist
 * screen's first row): Back returns to the song list, as the stock code does for the library
 * (0x443c0c); for an unknown screen in context 0x18 the stock code would go to the main menu. */
int sm_type_key(void*view,int*ev){
 if(ev&&ev[1]==2&&ev[2]==0x20&&sm_streq(sm_ctx_get(0x18),(const char*)SM_S_M3ULIST)){
  sm_return((const char*)SM_S_M3UFILE);
  return 1;
 }
 return ((int(*)(void*,int*))SM_TYPE_KEY)(view,ev);
}
/* Replaces `bal lg_start_activity2` (0x442404) in the add-to-playlist dialogs' done handler
 * (0x442360: "Added" / "already in the playlist" and the like, which return to context 0x18). */
int sm_done_start(const char*from,const char*to){
 if(sm_streq(to,(const char*)SM_S_M3ULIST))from=(const char*)SM_S_M3UFILE;
 return ((int(*)(const char*,const char*))0x45e0e0)(from,to);
}
