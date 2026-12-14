/* Prefer the canonical FLAC ALBUMARTIST comment over the ALBUM ARTIST alias.
 * R9's native lookup can choose the alias when both are present. Never change
 * punctuation or rewrite the file. Other formats retain the native reader.
 * All state is local so history lookups cannot alter playback track tags. */
static int album_utf8(u16*out,const u8*s,int len){
 int n=0,i=0;
 while(i<len&&s[i]&&n<127){
  u32 c=s[i++];int more=0;u32 min=0;
  if(c>=0xc2&&c<=0xdf){c&=31;more=1;min=0x80;}
  else if(c>=0xe0&&c<=0xef){c&=15;more=2;min=0x800;}
  else if(c>=0xf0&&c<=0xf4){c&=7;more=3;min=0x10000;}
  else if(c>=128)return 0;
  if(i+more>len)return 0;
  for(int j=0;j<more;j++){u8 b=s[i++];if((b&0xc0)!=0x80)return 0;c=(c<<6)|(b&63);}
  if(c<min||c>0x10ffff||(c>=0xd800&&c<=0xdfff))return 0;
  if(c>=0x10000){if(n>125)break;c-=0x10000;out[n++]=0xd800+(c>>10);out[n++]=0xdc00+(c&1023);}
  else out[n++]=(u16)c;
 }
 out[n]=0;return 1;
}
static int canonical_flac_artist(const u16*path,u16*out){
 void*f=file_open(path);if(!f)return 0;
 u8 h[4];int found=0;u32 budget=1048576;
 if(!file_read(f,h,4)||h[0]!='f'||h[1]!='L'||h[2]!='a'||h[3]!='C')goto done;
 for(int block=0;block<128;block++){
  if(!file_read(f,h,4))break;
  int last=h[0]&128;u32 n=(u32)h[1]<<16|(u32)h[2]<<8|h[3];
  if(n>budget)break;budget-=n;
  if((h[0]&127)==4){
   if(n<8||!file_read(f,h,4))break;
   u32 vendor=le32(h);n-=4;
   if(vendor>n-4||!file_seek(f,vendor,1))break;n-=vendor;
   if(!file_read(f,h,4))break;u32 count=le32(h);n-=4;
   if(count>4096)break;
   for(u32 j=0;j<count&&n>=4;j++){
    if(!file_read(f,h,4))goto done;u32 size=le32(h);n-=4;
    if(size>n)goto done;
    char text[1024];
    if(size<sizeof(text)){
     if(!file_read(f,text,size))goto done;text[size]=0;
     if(key(text,"ALBUMARTIST")){
      u16 value[128];
      if(album_utf8(value,(const u8*)text+12,size-12)&&value[0]){
       int k=0;do{out[k]=value[k];}while(value[k++]);found=1;
       goto done;
      }
     }
    }else if(!file_seek(f,size,1))goto done;
    n-=size;
   }
   break;
  }
  if(last||!file_seek(f,n,1))break;
 }
done:file_close(f);return found;
}
