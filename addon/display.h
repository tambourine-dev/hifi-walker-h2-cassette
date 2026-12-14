/* Shared playback/history formatting, restored from the R8 recorded patch. */
static int tag_is(const u16*t,const char*p){if(!t)return !*p;while(*t==' '||*t=='\t')t++;while(*p){u16 c=*t++;if(c>='A'&&c<='Z')c+=32;if(c!=(u8)*p++)return 0;}while(*t==' '||*t=='\t')t++;return !*t;}
static int empty_tag(const u16*t){return tag_is(t,"")||tag_is(t,"unknown")||tag_is(t,"unknown title")||tag_is(t,"unknown artist")||tag_is(t,"unknown song")||tag_is(t,"unknown album artist")||tag_is(t,"<unknown>")||tag_is(t,"n/a");}
static int wide_equal(const u16*a,const u16*b){for(int i=0;i<260;i++){if(a[i]!=b[i])return 0;if(!a[i])return 1;}return 0;}
static void wide_copy(u16*d,const u16*s,int cap){int n=0;if(s)while(n<cap-1&&s[n]){d[n]=s[n];n++;}if(n&&d[n-1]>=0xd800&&d[n-1]<=0xdbff)n--;d[n]=0;}
typedef struct {u16 path[260],album_artist[128];int valid;} AlbumArtistCache;
static AlbumArtistCache artist_cache[16];
static unsigned artist_cache_next;
static const u16*album_artist_for(const u16*path){
 static const u16 blank[]={0};if(!path||!path[0])return blank;
 for(int i=0;i<16;i++)if(artist_cache[i].valid&&wide_equal(path,artist_cache[i].path))return artist_cache[i].album_artist;
 AlbumArtistCache*c=&artist_cache[artist_cache_next++%16];c->valid=0;wide_copy(c->path,path,260);c->album_artist[0]=0;
 if(canonical_flac_artist(path,c->album_artist)){c->valid=1;return c->album_artist;}
 void*m=((void*(*)(const u16*,u32))0x42e4c0)(path,0x80000000u);
 if(m){void*item=((void*(*)(void*,int))0x42e400)(m,0x20d);
  if(item)wide_copy(c->album_artist,*(const u16**)((u8*)item+0x10),128);
  ((void(*)(void*))0x5cc968)(m);
 }
 c->valid=1;return c->album_artist;
}
static int display_part(u16*out,int n,const u16*part,int max){
 if(empty_tag(part))return n;
 if(n&&n<508){out[n++]=' ';out[n++]='-';out[n++]=' ';}
 for(int i=0;i<max&&part[i]&&n<511;i++)out[n++]=part[i];
 if(n&&out[n-1]>=0xd800&&out[n-1]<=0xdbff)n--;
 out[n]=0;return n;
}
void cassette_format_title(u16*out,const u16*path,const u16*album,const u16*artist,const u16*title){
 int n=0;out[0]=0;
 int fallback=empty_tag(title)||((tag_is(title,"va")||tag_is(title,"various artists"))&&(tag_is(artist,"va")||tag_is(artist,"various artists")));
 if(fallback){const u16*name=path;for(int i=0;path&&i<259&&path[i];i++)if(path[i]=='/'||path[i]==92)name=path+i+1;wide_copy(out,name,260);return;}
 if(!album||!artist||!wide_equal(album,artist))n=display_part(out,n,album,127);
 n=display_part(out,n,artist,127);display_part(out,n,title,259);
}
int cassette_recent_text(void*list,void*record,void*widget,int selected){
 int ret=((int(*)(void*,void*,void*,int))0x457800)(list,record,widget,selected);
 if(ret||!list||!record||!widget)return ret;
 void*a=((void*(*)(void*))0x47d100)(list);
 if(!a||*(int*)((u8*)a+0x18c)!=1)return ret;
 const u16*path=(const u16*)((u8*)record+4);
 u16 text[512];cassette_format_title(text,path,album_artist_for(path),(const u16*)((u8*)record+0x52c),(const u16*)((u8*)record+0x20c));
 ((void(*)(void*,const u16*))(*(void**)((u8*)widget+0x74)))(widget,text);
 return ret;
}
