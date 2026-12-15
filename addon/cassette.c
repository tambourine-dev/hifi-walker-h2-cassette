typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef struct {u32 *pixels; int busy,a,b,c,width,height;} Surface;
typedef void (*Void1)(void*);
typedef void (*Visible)(void*,int);
typedef void (*Range)(void*,int,int,int,int);
typedef void (*SetDraw)(void*,void*);
typedef int (*GetParam)(int,void*,void*);
void *memset(void*p,int c,unsigned n){volatile u8*b=p;while(n--)*b++=(u8)c;return p;}
/* R15: struct copies (listen.h) may compile to memcpy calls. */
void *memcpy(void*d,const void*s,unsigned n){volatile u8*o=d;const u8*i=s;while(n--)*o++=*i++;return d;}
static u32 phase;
static int elapsed,total,playing,transport_status;
static void *active;
#include "font.h"
#include "tags.h"
#include "folder.h"
#include "album_artist.h"
#include "display.h"
static u16 last_path[260],title_text[512];
static char quality[64],track_label[24];
static int title_ready,last_folder_mode=-1;
static int append_num(char*b,int at,int n){char t[12];int k=0;if(n<0)n=0;do{t[k++]=(char)('0'+n%10);n/=10;}while(n);while(k)b[at++]=t[--k];b[at]=0;return at;}
static int append(char*b,int at,const char*t){while(*t&&at<62)b[at++]=*t++;b[at]=0;return at;}
static void metadata(void){
 u8 info[0x58]={0};((void(*)(void*))0x430380)(info);
 u16 *artist=*(u16**)(info+0x1c),*title=*(u16**)(info+0x28);
 u16 path[260]={0};((GetParam)0x430080)(2,path,(void*)0);path[259]=0;
 /* Explorer sets native parameter 0x16 to source type 0x0a (0x449658).
  * Re-evaluate on source changes even when the playing path is unchanged. */
 int folder_mode=*(int*)(0x7827f0+0x4e0)==0x0a;
 int changed=folder_mode!=last_folder_mode;for(int i=0;i<260;i++)if(path[i]!=last_path[i]){changed=1;break;}
 if(changed){last_folder_mode=folder_mode;for(int i=0;i<260;i++)last_path[i]=path[i];read_track_tags(path);if(folder_mode||!track_number||!album_tracks)folder_start(path);else folder_close();title_ready=0;}
 folder_step();
 int n=0;u16 text[512];
 cassette_format_title(text,path,album_artist_for(path),artist,title);while(text[n])n++;
 text[n]=0;for(int i=0;i<=n;i++)if(text[i]!=title_text[i]){title_ready=0;break;}
 for(int i=0;i<=n;i++)title_text[i]=text[i];
 u16 fmt=*(u16*)(info+0x12),sub=*(u16*)(info+0x18);if(fmt==3){if(sub==4)fmt=9;else if(sub!=13)fmt=0;}if(fmt==7){if(sub==10)fmt=8;else if(sub!=2)fmt=0;}static const char*formats[]={"UNKNOWN","MP3","WMA","WAV","MID","AVI","JPG","RM","APE","FLAC","OGG","AAC","AMR","MKV","MOV","MPEGTS","PMP","?","?","?","?","?"};
 int at=append(quality,0,fmt<22?formats[fmt]:"UNKNOWN");
 u32 flags=*(u32*)info;int bits=info[0x10],rate=*(int*)(info+0x0c);
 if((flags&0x400)&&bits>1&&bits<=64){at=append(quality,at," ");at=append_num(quality,at,bits);at=append(quality,at,"-bit");}
 if((flags&0x200)&&rate>0&&rate<=20000000){at=append(quality,at," ");at=append_num(quality,at,rate/1000);if(rate%1000){at=append(quality,at,".");int frac=rate%1000;quality[at++]=(char)('0'+frac/100);if(frac%100){quality[at++]=(char)('0'+frac/10%10);if(frac%10)quality[at++]=(char)('0'+frac%10);}quality[at]=0;}append(quality,at,"kHz");}
 int dn=track_number,dt=album_tracks;if(folder_mode||!dn||!dt){if(folder_done&&folder_count){dn=folder_index;dt=folder_count;}else{dn=dt=0;}}
 at=0;if(!dn||!dt){track_label[0]='-';track_label[1]='-';track_label[2]=0;}else{at=append_num(track_label,at,dn);track_label[at++]='/';append_num(track_label,at,dt);}
}

static void *field(void *p,int off){return *(void**)((u8*)p+off);}
static void vis(void *p,int yes){if(p)((Visible)0x47d480)(p,!yes);}
static void range(void*p,int x,int y,int w,int h){if(p)((Range)0x47d2c0)(p,x,y,w,h);}
#include "toggle.h"
#include "menu.h"
#include "unicode.h"
#include "sys.h"
#include "listen.h"
/* R19: the rarely run parts (report, library scan and playlists, stats, settings rows, queue, menus of
 * lists) are optimized for size, so the player still fits the firmware's root file system; drawing,
 * tags, text conversion and listen counting above stay at -O2. */
#pragma clang attribute push (__attribute__((minsize)), apply_to = function)
#include "debug.h"
#include "library.h"
#include "playlists.h"
#include "stats.h"
#include "years.h"
#include "artist.h"
#include "queue.h"
#include "settings.h"
#include "autolists.h"
#include "songmenu.h"
#pragma clang attribute pop
static void pixel(Surface*s,int x,int y,u32 color){if(x>=0&&y>=0&&x<s->width&&y<s->height)s->pixels[y*s->width+x]=color;}
static void rect(Surface*s,int x,int y,int w,int h,u32 c){for(int j=y;j<y+h;j++)for(int i=x;i<x+w;i++)pixel(s,i,j,c);}
static void information_panel(Surface*s,int translucent){
 for(int y=126;y<240&&y<s->height;y++)for(int x=0;x<260&&x<s->width;x++){
  u32 color=0x10141a;
  if(translucent){u32 p=s->pixels[y*s->width+x];
   color=((((p>>16)&255)+7*16)/8<<16)|((((p>>8)&255)+7*20)/8<<8)|(((p&255)+7*26)/8);
  }
  pixel(s,x,y,color);
 }
}
static void small_text(Surface*s,int x,int y,const char*t){for(;*t&&x+8<=260;t++,x+=8){unsigned c=(u8)*t;if(c<32||c>126)c='?';for(int j=0;j<16;j++)for(int i=0;i<8;i++)if(ascii_font[c-32][j]&(1<<i))pixel(s,x+i,y+j,0xedb72b);}}
static void disk(Surface*s,int cx,int cy,int r,u32 c){for(int y=-r;y<=r;y++)for(int x=-r;x<=r;x++)if(x*x+y*y<=r*r)pixel(s,cx+x,cy+y,c);}
static const signed char dx[24]={20,19,17,14,10,5,0,-5,-10,-14,-17,-19,-20,-19,-17,-14,-10,-5,0,5,10,14,17,19};
static const signed char dy[24]={0,5,10,14,17,19,20,19,17,14,10,5,0,-5,-10,-14,-17,-19,-20,-19,-17,-14,-10,-5};
static void reel(Surface*s,int x,int y,int p){
 disk(s,x,y,30,0x080b10);disk(s,x,y,25,0x939ba5);disk(s,x,y,23,0x272e38);disk(s,x,y,19,0xc6cdd3);
 for(int i=0;i<6;i++){int a=(p+i*4)%24;disk(s,x+dx[a]*3/4,y+dy[a]*3/4,4,0x1a2028);}
 disk(s,x,y,8,0xedb72b);disk(s,x,y,4,0xebedf1);disk(s,x,y,2,0x292f39);
}
static const u16 digits[10]={0x7b6f,0x2492,0x73e7,0x73cf,0x5bc9,0x79cf,0x79ef,0x7249,0x7bef,0x7bcf};
static void digit(Surface*s,int x,int y,int n){u16 bits=digits[n%10];for(int j=0;j<5;j++)for(int i=0;i<3;i++)if(bits&(1u<<(14-j*3-i)))rect(s,x+i*3,y+j*3,3,3,0xedb72b);}
static void clock_draw(Surface*s,int x,int y,int ms){
 if(ms<0)ms=0;int sec=ms/1000,min=sec/60;if(min>999)min=999;
 if(min>=100){digit(s,x,y,min/100);x+=12;}
 digit(s,x,y,min/10%10);digit(s,x+12,y,min%10);rect(s,x+25,y+3,3,3,0xedb72b);rect(s,x+25,y+9,3,3,0xedb72b);digit(s,x+31,y,sec/10%6);digit(s,x+43,y,sec%10);
}
void cassette_draw(void *view,Surface*s){
 (void)view;if(!s||!s->pixels||s->busy||s->width<=0||s->height<=0||s->width>320||s->height>240)return;
 if(!cassette_enabled){
  /* Stock timer continues choosing artwork/wallpaper according to Show album art. */
  if(!active||view==field(active,0xc))rect(s,0,25,320,215,0x10141a);
  ((void(*)(void*,Surface*))0x483660)(view,s);
  rect(s,260,25,60,215,0x10141a);
 }else{
 rect(s,0,25,320,215,0x10141a);
 // Mechanical cassette face, kept above the text area.
 rect(s,9,31,242,91,0x59616c);rect(s,10,32,240,89,0x2b323c);
 rect(s,13,35,234,3,0xedb72b);rect(s,17,43,226,69,0x161d27);
 rect(s,99,61,62,25,0x4c3c2b);rect(s,101,65,58,17,0x191613);
 reel(s,69,77,phase);reel(s,191,77,phase);
 for(int i=0;i<4;i++){int x=(i&1)?244:16,y=(i&2)?114:40;disk(s,x,y,2,0xc0c6cd);pixel(s,x,y,0x1a1d21);}
 }
 int translucent=!cassette_enabled&&active&&view==field(active,0x2c)&&field(view,0x74)&&((int(*)(int))0x424860)(0x20);
 information_panel(s,translucent);rect(s,10,126,240,1,0x35404b);
 rect(s,10,174,240,5,0x424b56);
 int n=0;if(total>0&&elapsed>0){n=(int)(((u32)elapsed/1000*240)/((u32)total/1000+1));if(n>240||elapsed>=total)n=240;}
 rect(s,10,174,n,5,0xedb72b);
 clock_draw(s,10,188,elapsed);clock_draw(s,total/60000>=100?186:198,188,total);
 int len=0;while(track_label[len])len++;small_text(s,130-len*4,188,track_label);
 small_text(s,10,157,quality);
 // Small transport indicator; title is drawn by the original Unicode text widget.
 if(playing){for(int x=0;x<10;x++)rect(s,13+x,215+x/2,1,11-x,0xedb72b);}else if(transport_status==2){rect(s,13,215,10,10,0xedb72b);}else{rect(s,13,215,3,11,0xedb72b);rect(s,19,215,3,11,0xedb72b);}
}
/* The topbar's native draw callback paints only its background. Its children
 * retain their battery, volume, Bluetooth and transport drawing callbacks. */
void cassette_topbar_draw(void*view,Surface*s){
 const char*n=((const char*(*)(void))0x45eb00)();const char*want="lg_activity_music_playing";int match=n!=0;
 if(n){while(*want&&*n==*want){n++;want++;}match=!*want&&!*n;}
 if(!match){((void(*)(void*,Surface*))0x478900)(view,s);return;}
 if(!s||!s->pixels||s->busy||s->width<=0||s->height<=0||s->width>320||s->height>240)return;
 rect(s,0,0,320,25,0x10141a);
}
__attribute__((section(".entry"))) int cassette_tick(int event,void*state){
 load_setting();
 int result=((int(*)(int,void*))0x435860)(event,state);
 if(!state)return result;
 if(!((int(*)(void))0x48cf60)())return result;
 if(active!=state){title_ready=0;active=state;void*c=field(state,0x2c);if(c)for(int i=0;i<4;i++)cover_range[i]=*(int*)((u8*)c+0x24+4*i);}
 transport_status=((int(*)(void))0x430cc0)();playing=transport_status==0;
 if(playing&&cassette_enabled)phase=(phase+1)%24;
 ((GetParam)0x430080)(5,&elapsed,&total);
 /* Native seek adjustment keeps the pending absolute position at +0x6c.
  * Timer 13 exists while keys are being held and for the 800 ms commit delay.
  * The decoder clock stays at its old position during that interval. */
 if(((int(*)(int))0x496a80)(13))elapsed=*(int*)((u8*)state+0x6c);
 if(elapsed<0)elapsed=0;
 if(total>0&&elapsed>total)elapsed=total;
 metadata();
 void*top=((void*(*)(void))0x4797c0)();if(top){((SetDraw)0x47d220)(top,cassette_topbar_draw);((Void1)0x47d0c0)(top);}
 void *wall=field(state,0x0c),*cover=field(state,0x2c);
 if(wall)((SetDraw)0x47d220)(wall,cassette_draw);
 if(cover){((SetDraw)0x47d220)(cover,cassette_draw);if(cassette_enabled)range(cover,0,0,260,240);else range(cover,cover_range[0],cover_range[1],cover_range[2],cover_range[3]);}
 // Remove artwork/lyrics and old translucent panels from the playback area.
 vis(field(state,0x10),0);vis(field(state,0x14),0);vis(field(state,0x30),0);
 vis(field(state,0x528),0);vis(field(state,0x52c),0);
 void*progress=field(state,0x60);if(progress)vis(field(progress,0),0);
 void*title=field(state,0x98);
 if(title){range(title,10,130,240,26);vis(title,1);if(!title_ready){((void(*)(void*,u16*))field(title,0x74))(title,title_text);title_ready=1;}((void(*)(void*,int,int))field(title,0x78))(title,20,20);((void(*)(void*,u32))field(title,0x7c))(title,0xedb72b);
  /* The native marquee moves 3 pixels every 200 ms. Change only this title's
   * active step to 4; retain zero during endpoint pauses and preserve direction.
   * Native scrolling still decides whether text overflows and clamps its ends. */
  int*step=(int*)((u8*)title+0xb4);if(*step==3)*step=4;else if(*step==-3)*step=-4;
 }
 ((Void1)0x47d0c0)(field(state,0));return result;
}
