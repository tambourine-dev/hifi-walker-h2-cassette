/* R13: main menu (launcher) as a vertical list.
 *
 * The stock launcher (class "lg_activity_launcher", ctor 0x444ba0) is a
 * one-item carousel. Its native on_create (0x4451e0) builds:
 *   +0xf8  content viewgroup          (background = launcher\bg.png, +0xfc)
 *   +0x120 big icon imageview         +0x124 small icon imageview
 *   +0x128 / +0x12c label textviews
 *   +0xfc..+0x11c  9 loaded images: bg, 4 big icons, 4 22x22 list icons (+0x110). The list icons are
 *                  stored rotated: +0x110 explorer_f, +0x114 playset_f, +0x118 setting_f, +0x11c
 *                  category_f (image ids 0x7c, 0x7d, 0x7e, 0x7b; R19.1, R13-R19 showed them one off)
 *   +0x130 + k*0x80  labels from main_menu.ini, k = 2*item (localized), 2*item+1 (_en)
 *   +0x560 selected item index 0..3
 * Its key/wheel handlers change +0x560 and call the static redraw 0x444d80;
 * OK/Play dispatch stays native (0 Category, 1 Explorer, 2 Music settings,
 * 3 System settings).
 *
 * R13 keeps all of that and only changes the presentation: the carousel
 * views are hidden, the group gets the theme's list background, the native
 * small-icon view (+0x124) becomes the list's focus bar (list\select.png),
 * and one icon + one stock-styled text row is added per item. Rows use the
 * same 30-pixel grid and text helper (0x4aea20) as the stock Settings list.
 * Everything we create is destroyed before the native on_destroy runs.
 *
 * State is kept per launcher instance (two slots), so it does not matter
 * whether the activity manager creates the next launcher before or after
 * destroying the previous one. With no free slot the stock carousel is kept.
 */
#define MENU_ITEMS 4
#define MENU_TOP 26
#define MENU_ROW 30
#define MENU_SLOTS 2
#define RES_LIST_BG 0x40
#define RES_LIST_SELECT 0x41
typedef struct {void *act,*icons[MENU_ITEMS],*texts[MENU_ITEMS],*bg,*focus;} MenuState;
static MenuState menu_state[MENU_SLOTS];
static const int menu_icon_slot[MENU_ITEMS]={0x11c,0x110,0x114,0x118}; /* note, folder, sliders, cogs */

static void *menu_image(int id){return ((void*(*)(int))0x421d00)(id);}
static void menu_unload(void*img){if(img)((void(*)(void*))0x462bc0)(img);}
static void *menu_new(const char*cls){return ((void*(*)(int,const char*))0x45ed20)(5,cls);}
static void menu_delete(void*v){if(v)((void(*)(void*))0x45ee00)(v);}
static void menu_set_image(void*v,void*img){if(v&&img)((void(*)(void*,void*))field(v,0x64))(v,img);}
static void menu_background(void*v,void*img){if(v&&img)((int(*)(void*,void*))0x47d120)(v,img);}
static int menu_index(void*act){int i=*(int*)((u8*)act+0x560);return i<0?0:i>=MENU_ITEMS?MENU_ITEMS-1:i;}
static const u16*menu_label(void*act,int item){return (const u16*)((u8*)act+0x130+item*2*0x80);}
static MenuState*menu_slot(void*act){for(int i=0;i<MENU_SLOTS;i++)if(menu_state[i].act==act)return &menu_state[i];return 0;}
static MenuState*menu_find(void*act){return act?menu_slot(act):0;}

static void menu_update(void*act){
 MenuState*m=menu_find(act);if(!m)return;
 int sel=menu_index(act);
 for(int i=0;i<MENU_ITEMS;i++){
  int y=MENU_TOP+i*MENU_ROW;
  if(m->icons[i])range(m->icons[i],10,y+4,22,22);
  if(m->texts[i]){int r[4]={42,y,268,MENU_ROW};((void(*)(void*,int,const u16*,int,int*))0x4aea20)(m->texts[i],0,menu_label(act,i),i==sel,r);}
 }
 void*focus=field(act,0x124);
 if(focus){menu_set_image(focus,m->focus);range(focus,1,MENU_TOP+sel*MENU_ROW,318,31);}
 void*group=field(act,0xf8);if(group)((Void1)0x47d0c0)(group);
}

/* Replaces both `bal 0x444d80` calls (key handler 0x444ef8, wheel 0x445b50). */
void menu_redraw(void*act){
 ((void(*)(void*))0x444d80)(act);
 menu_update(act);
}

static void menu_release(MenuState*m){
 void*act=m->act;
 /* Give borrowed slots back to native images before freeing ours. */
 menu_background(field(act,0xf8),field(act,0xfc));
 menu_set_image(field(act,0x124),field(act,0x110));
 for(int i=0;i<MENU_ITEMS;i++){menu_delete(m->icons[i]);menu_delete(m->texts[i]);}
 menu_unload(m->bg);menu_unload(m->focus);
 MenuState empty={0};*m=empty;
}

void stats_refresh(void); /* R15, stats.h */
/* Launcher on_create slot (+0xe0), installed by the class constructor. */
/* R19: English names of the four items (main_menu.ini is in the image's read-only resources). Other
 * languages keep their own text. Icons already match: note, folder, sliders, cogs. */
static const u16*const menu_names[MENU_ITEMS][2]={{u"Category",u"Music Library"},{u"Explorer",u"File Explorer"},
 {u"Settings",u"Music Settings"},{u"System Settings",u"System Settings"}};
static int menu_weq(const u16*a,const u16*b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
static void menu_rename(void*act){
 for(int i=0;i<MENU_ITEMS;i++){
  u16*l=(u16*)menu_label(act,i);if(!menu_weq(l,menu_names[i][0]))continue;
  const u16*n=menu_names[i][1];int k=0;while(n[k]&&k<0x7f){l[k]=n[k];k++;}l[k]=0;
 }
}

int menu_on_create(void*act){
 int ret=((int(*)(void*))0x4451e0)(act);
 if(act)menu_rename(act);
 stats_refresh(); /* R15: import listens, clock, Last.fm log, report and auto-playlists (only if something changed) */
 if(!act||menu_find(act))return ret;
 void*group=field(act,0xf8);
 /* Native on_create bails out early on font errors or failed image loads. */
 if(!group||!field(act,0x124)||!field(act,0x110)||!field(act,0x11c))return ret;
 MenuState*m=menu_slot(0);if(!m)return ret;
 m->act=act;m->bg=menu_image(RES_LIST_BG);m->focus=menu_image(RES_LIST_SELECT);
 if(!m->bg||!m->focus){menu_release(m);return ret;}
 vis(field(act,0x120),0);vis(field(act,0x128),0);vis(field(act,0x12c),0);
 menu_background(group,m->bg);
 for(int i=0;i<MENU_ITEMS;i++){
  void*icon=menu_new("lg_imageview");
  if(icon){m->icons[i]=icon;menu_set_image(icon,field(act,menu_icon_slot[i]));((int(*)(void*,void*))0x47da20)(group,icon);}
  void*text=menu_new("lg_textview");
  if(text){m->texts[i]=text;((int(*)(void*,void*))0x47da20)(group,text);}
 }
 menu_update(act);
 return ret;
}

/* Launcher on_destroy slot (+0xe4). */
int menu_on_destroy(void*act){
 MenuState*m=menu_find(act);if(m)menu_release(m);
 return ((int(*)(void*))0x444c60)(act);
}
