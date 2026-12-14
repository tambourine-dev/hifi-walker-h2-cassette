/* R14: emoji and other characters above U+FFFF in file names and tags.
 *
 * The stock converters handle only the Basic Multilingual Plane:
 *  - UnicodeToUtf8 (0x47a840) encodes each half of a UTF-16 surrogate pair as its own
 *    3-byte sequence, so the byte name never matches the real file (open/access fail);
 *  - utf8_to_unicode / utf8_to_unicode2 (0x47b300 / 0x47b3c0) turn every byte of a 4-byte
 *    UTF-8 sequence into 0x7f, so scanned paths and tags are garbled.
 * These replacements keep the exact stock contracts (return values, 0x7f for invalid
 * bytes, terminator rules, max-length handling) and differ only for valid 4-byte UTF-8
 * and valid surrogate pairs. The stock entry points jump here (patch_player.py r14_unicode).
 */
int cassette_unicode_to_utf8(const u16*s,u8*d){
 int n=0;
 for(;*s;s++){
  u32 c=*s;
  if(c>=0xd800&&c<=0xdbff&&s[1]>=0xdc00&&s[1]<=0xdfff){
   c=0x10000+((c-0xd800)<<10)+(s[1]-0xdc00);s++;
   d[n]=0xf0|c>>18;d[n+1]=0x80|((c>>12)&63);d[n+2]=0x80|((c>>6)&63);d[n+3]=0x80|(c&63);n+=4;continue;
  }
  if(c<0x80)d[n++]=c;
  else if(c<0x800){d[n]=0xc0|c>>6;d[n+1]=0x80|(c&63);n+=2;}
  else{d[n]=0xe0|c>>12;d[n+1]=0x80|((c>>6)&63);d[n+2]=0x80|(c&63);n+=3;}   /* lone surrogates: as stock */
 }
 d[n]=0;return n;
}
/* One stock-compatible character: returns bytes consumed (1-3) or 0 if invalid. Mirrors 0x47a920. */
static int u8_one(const u8*s,u16*d){
 u8 c=s[0];
 if(c<0x80){*d=c;return 1;}
 if((c&0xe0)==0xc0&&(s[1]&0xc0)==0x80){*d=((c&0x1f)<<6)|(s[1]&0x3f);return 2;}
 if((c&0xf0)==0xe0&&(s[1]&0xc0)==0x80&&(s[2]&0xc0)==0x80){*d=(u16)((c<<12)|((s[1]&0x3f)<<6)|(s[2]&0x3f));return 3;}
 return 0;
}
/* Valid 4-byte sequence U+10000..U+10FFFF -> code point, else 0. */
static u32 u8_four(const u8*s){
 if((s[0]&0xf8)!=0xf0||(s[1]&0xc0)!=0x80||(s[2]&0xc0)!=0x80||(s[3]&0xc0)!=0x80)return 0;
 u32 c=((s[0]&7)<<18)|((s[1]&0x3f)<<12)|((s[2]&0x3f)<<6)|(s[3]&0x3f);
 return c>=0x10000&&c<=0x10ffff?c:0;
}
static int u8_to_u16(const u8*s,u16*d,int max,int*bad){
 if(max<=0)return 1;                                   /* stock: blez -> return 1 */
 int n=0;
 for(;;){
  u32 c=u8_four(s);
  if(c&&n+2<=max){
   c-=0x10000;d[0]=0xd800+(c>>10);d[1]=0xdc00+(c&1023);d+=2;s+=4;n+=2;
   if(n==max)return n+1;
   continue;
  }
  int k=u8_one(s,d);
  if(!k){*d=0x7f;if(bad)(*bad)++;k=1;}
  else if(!*d)break;
  s+=k;n++;d++;
  if(n==max)return n+1;
 }
 return n+1;
}
int cassette_utf8_to_unicode(const u8*s,u16*d,int max){return u8_to_u16(s,d,max,0);}
int cassette_utf8_to_unicode2(const u8*s,u16*d,int max,int*bad){*bad=0;return u8_to_u16(s,d,max,bad);}
