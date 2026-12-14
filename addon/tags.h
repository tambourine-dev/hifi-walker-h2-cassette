/* Read album track numbering from file tags, never from queue position.
 * Bounded scan: <=128 FLAC metadata blocks / <=512 ID3 frames, <=1 MiB tags.
 * Artwork is skipped with seek. No writes, directory walks or audio decoding.
 */
static int track_number,album_tracks;
static void *file_open(const u16*p){return ((void*(*)(const u16*,const char*))0x491000)(p,"rb");}
static int file_read(void*f,void*b,int n){return ((int(*)(void*,int,int,void*))0x4910a0)(b,1,n,f)==n;}
static int file_seek(void*f,int off,int origin){return ((int(*)(void*,int,int))0x491160)(f,off,origin)==0;}
static void file_close(void*f){((int(*)(void*))0x491080)(f);}
static u32 le32(const u8*b){return b[0]|(u32)b[1]<<8|(u32)b[2]<<16|(u32)b[3]<<24;}
static u32 be32(const u8*b){return (u32)b[0]<<24|(u32)b[1]<<16|(u32)b[2]<<8|b[3];}
static u32 syncsafe(const u8*b){return (u32)(b[0]&127)<<21|(u32)(b[1]&127)<<14|(u32)(b[2]&127)<<7|(b[3]&127);}
static int number(const char **p){int n=0;while(**p>='0'&&**p<='9'){if(n>9999)return 0;n=n*10+*(*p)++-'0';}return n<=9999?n:0;}
static void track_value(const char *p,int is_total){int n=number(&p);if(is_total){if(n)album_tracks=n;}else{if(n)track_number=n;if(*p=='/'){p++;n=number(&p);if(n)album_tracks=n;}}}
static int key(const char*p,const char*k){while(*k){char a=*p++;if(a>='a'&&a<='z')a-=32;if(a!=*k++)return 0;}return *p=='=';}
static void comment(const char*p){const char*v=p;while(*v&&*v!='=')v++;if(!*v)return;v++;
 if(key(p,"TRACKNUMBER")||key(p,"TRACK"))track_value(v,0);
 if(key(p,"TRACKTOTAL")||key(p,"TOTALTRACKS"))track_value(v,1);
}
static void flac_comments(void*f,u32 bytes){u8 b[4];char text[256];if(bytes<8||bytes>1048576||!file_read(f,b,4))return;
 u32 vendor=le32(b);bytes-=4;if(vendor>bytes-4||!file_seek(f,vendor,1))return;bytes-=vendor;
 if(!file_read(f,b,4))return;u32 count=le32(b);bytes-=4;if(count>4096)return;
 for(u32 i=0;i<count&&bytes>=4;i++){if(!file_read(f,b,4))return;u32 n=le32(b);bytes-=4;if(n>bytes)return;
  if(n<sizeof(text)){if(!file_read(f,text,n))return;text[n]=0;comment(text);}else if(!file_seek(f,n,1))return;
  bytes-=n;
 }
}
static void id3_text(const u8*b,int n,char*out,int cap){int j=0;if(n<1){*out=0;return;}int enc=*b++;n--;
 if(enc==0||enc==3){while(n--&&j<cap-1){if(!*b)break;out[j++]=*b++;}}
 else if(enc==1||enc==2){int little=0;if(n>=2&&b[0]==255&&b[1]==254){little=1;b+=2;n-=2;}else if(n>=2&&b[0]==254&&b[1]==255){b+=2;n-=2;}
  while(n>=2&&j<cap-1){u16 c=little?b[0]|b[1]<<8:b[1]|b[0]<<8;if(!c)break;out[j++]=c<128?c:'?';b+=2;n-=2;}}
 out[j]=0;
}
static void read_track_tags(const u16*path){u8 h[10];track_number=album_tracks=0;void*f=file_open(path);if(!f)return;
 if(!file_read(f,h,4))goto done;
 if(h[0]=='f'&&h[1]=='L'&&h[2]=='a'&&h[3]=='C'){
  for(int i=0;i<128;i++){if(!file_read(f,h,4))break;int last=h[0]&128;u32 n=(u32)h[1]<<16|(u32)h[2]<<8|h[3];
   if((h[0]&127)==4){flac_comments(f,n);break;}if(!file_seek(f,n,1)||last)break;}
 }else if(h[0]=='I'&&h[1]=='D'&&h[2]=='3'){
  if(!file_read(f,h+4,6))goto done;int ver=h[3];if((ver!=3&&ver!=4)||(h[5]&0xc0))goto done;
  u32 left=syncsafe(h+6);if(left>1048576)goto done;
  for(int i=0;i<512&&left>=10;i++){if(!file_read(f,h,10)||!h[0])break;u32 n=ver==4?syncsafe(h+4):be32(h+4);left-=10;if(n>left)break;
   if(h[0]=='T'&&h[1]=='R'&&h[2]=='C'&&h[3]=='K'&&n<256&&!h[8]&&!h[9]){u8 b[256];char t[256];if(!file_read(f,b,n))break;id3_text(b,n,t,sizeof(t));track_value(t,0);}
   else if(!file_seek(f,n,1))break;left-=n;
  }
 }
 done:file_close(f);
}
