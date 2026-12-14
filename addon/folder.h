/* Native directory API: opaque handle at 0, attributes at 0x10,
 * UTF-16 filename at 0x1a. Incremental, nonrecursive audio-only scan. */
static u32 folder_find[144];
static u16 folder_current[260];
static int folder_opened,folder_done,folder_count,folder_index,folder_seen;
static u16 lower16(u16 c){return c>='A'&&c<='Z'?c+32:c;}
static int ext_is(const u16*p,const char*t){while(*t&&lower16(*p)==(u8)*t){p++;t++;}return !*p&&!*t;}
static int audio_file(const u16*p){if(!p[0]||p[0]=='.')return 0;const u16*ext=0;for(int i=0;i<259&&p[i];i++)if(p[i]=='.')ext=p+i+1;if(!ext)return 0;
 const char*types[]={"flac","wav","wave","mp3","wma","ape","ogg","opus","aac","m4a","mp4","alac","aif","aiff","dsf","dff","wv"};
 for(int i=0;i<17;i++)if(ext_is(ext,types[i]))return 1;return 0;
}
/* Natural filename order: e.g. 2.wav precedes 10.wav. */
static int name_compare(const u16*a,const u16*b){while(*a&&*b){if(*a>='0'&&*a<='9'&&*b>='0'&&*b<='9'){
 const u16*x=a,*y=b;while(*x=='0')x++;while(*y=='0')y++;int nx=0,ny=0;while(x[nx]>='0'&&x[nx]<='9')nx++;while(y[ny]>='0'&&y[ny]<='9')ny++;
 if(nx!=ny)return nx<ny?-1:1;for(int i=0;i<nx;i++)if(x[i]!=y[i])return x[i]<y[i]?-1:1;
 while(*a>='0'&&*a<='9')a++;while(*b>='0'&&*b<='9')b++;continue;}
 u16 x=lower16(*a++),y=lower16(*b++);if(x!=y)return x<y?-1:1;}return *a?1:*b?-1:0;}
static void folder_close(void){if(folder_opened)((int(*)(void*))0x4915e0)(folder_find);folder_opened=0;}
static void folder_start(const u16*path){folder_close();folder_done=folder_count=folder_seen=0;folder_index=1;int slash=-1;
 for(int i=0;path[i]&&i<259;i++)if(path[i]=='/'||path[i]==92)slash=i;
 if(slash<0){folder_done=1;return;}u16 dir[260];for(int i=0;i<=slash;i++)dir[i]=path[i];dir[slash+1]=0;
 int n=0;for(int i=slash+1;path[i]&&n<259;i++)folder_current[n++]=path[i];folder_current[n]=0;
 folder_opened=((int(*)(const u16*,void*))0x4914c0)(dir,folder_find)==0;if(!folder_opened)folder_done=1;
}
static void folder_step(void){for(int k=0;k<32&&folder_opened;k++){
 const u16*name=(u16*)((u8*)folder_find+0x1a);
 if(!(folder_find[4]&16)&&audio_file(name)){folder_count++;if(name_compare(name,folder_current)<0)folder_index++;}
 folder_seen++;if(folder_seen>=100000){folder_count=0;folder_done=1;folder_close();break;}
 if(((int(*)(void*))0x491400)(folder_find)<0){folder_done=1;folder_close();break;}
}}
