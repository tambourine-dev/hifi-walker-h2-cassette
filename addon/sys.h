/* R15: Linux system calls (MIPS o32) and date arithmetic, for the clock, listen times and file dates.
 * The player's glibc does not export settimeofday/ioctl to us, so the addon calls the kernel directly.
 * The kernel (3.10, jz-rtc + hctosys) loads the system clock from the RTC at boot, so a time written
 * to /dev/rtc0 survives power-off as long as the RTC keeps power. */
#define SYS_time 4013
#define SYS_open 4005
#define SYS_close 4006
#define SYS_ioctl 4054
#define SYS_settimeofday 4079
#define SYS_stat64 4213
#define RTC_SET_TIME 0x8024700a /* _IOW('p',0x0a,struct rtc_time) with the MIPS _IOC encoding */
#define CLOCK_OK_FROM 1735689600 /* 2025-01-01: earlier means the clock was never set (it starts in 2014) */
static int sys_call(int n,int a,int b,int c){
 register int v0 __asm__("$2")=n;register int a0 __asm__("$4")=a,a1 __asm__("$5")=b,a2 __asm__("$6")=c;register int a3 __asm__("$7");
 __asm__ volatile("syscall":"+r"(v0),"=r"(a3):"r"(a0),"r"(a1),"r"(a2):"$1","$3","$8","$9","$10","$11","$12","$13","$14","$15","$24","$25","hi","lo","memory");
 return a3?-(v0>0?v0:1):v0;
}
static int now(void){return sys_call(SYS_time,0,0,0);}
static int clock_ok(int t){return t>=CLOCK_OK_FROM;}

/* days since 1970-01-01 <-> civil date (proleptic Gregorian; H. Hinnant's algorithms) */
static int days_from_civil(int y,int m,int d){y-=m<=2;int era=(y>=0?y:y-399)/400;int yoe=y-era*400;int doy=(153*(m+(m>2?-3:9))+2)/5+d-1;int doe=yoe*365+yoe/4-yoe/100+doy;return era*146097+doe-719468;}
static void civil_from_days(int z,int*y,int*m,int*d){z+=719468;int era=(z>=0?z:z-146096)/146097;int doe=z-era*146097;int yoe=(doe-doe/1460+doe/36524-doe/146096)/365;int yy=yoe+era*400;int doy=doe-(365*yoe+yoe/4-yoe/100);int mp=(5*doy+2)/153;*d=doy-(153*mp+2)/5+1;*m=mp<10?mp+3:mp-9;*y=yy+(*m<=2);}

/* "YYYY-MM-DD HH:MM[:SS]" (also 'T' or several spaces between; anything after is ignored) -> unix time, or -1. */
static int parse_num(const u8**p,int digits){int v=0;for(int i=0;i<digits;i++){u8 c=**p;if(c<'0'||c>'9')return -1;v=v*10+c-'0';(*p)++;}return v;}
static int parse_datetime(const u8*s){
 while(*s==' '||*s=='\t'||*s==0xef||*s==0xbb||*s==0xbf)s++; /* spaces, UTF-8 BOM */
 int y=parse_num(&s,4);if(y<2000||*s++!='-')return -1;int mo=parse_num(&s,2);if(mo<1||mo>12||*s++!='-')return -1;
 int d=parse_num(&s,2);if(d<1||d>31)return -1;if(*s!=' '&&*s!='T')return -1;while(*s==' '||*s=='T')s++;
 int h=parse_num(&s,2);if(h<0||h>23||*s++!=':')return -1;int mi=parse_num(&s,2);if(mi<0||mi>59)return -1;
 int sec=0;if(*s==':'){s++;sec=parse_num(&s,2);if(sec<0||sec>59)return -1;}
 return days_from_civil(y,mo,d)*86400+h*3600+mi*60+sec;
}
/* unix time -> "YYYY-MM-DD HH:MM:SS" (20 bytes with NUL) */
static void format_datetime(int t,char*o){
 int z=t/86400,r=t%86400;if(r<0){r+=86400;z--;}int y,m,d;civil_from_days(z,&y,&m,&d);
 int v[6]={y,m,d,r/3600,r/60%60,r%60};const char sep[6]={'-','-',' ',':',':',0};int k=0;
 for(int i=0;i<6;i++){int w=i?2:4,x=v[i];for(int j=w-1;j>=0;j--){o[k+j]=(char)('0'+x%10);x/=10;}k+=w;if(sep[i])o[k++]=sep[i];}o[k]=0;
}

/* Set the system clock and the RTC. Returns 1 if the RTC was written (the time then survives power-off). */
static int set_clock(int t){
 int tv[2]={t,0};sys_call(SYS_settimeofday,(int)tv,0,0);
 int z=t/86400,r=t%86400,y,m,d;civil_from_days(z,&y,&m,&d);
 int tm[9]={r%60,r/60%60,r/3600,d,m-1,y-1900,(z+4)%7,0,0};
 int ok=0;const char*dev[2]={"/dev/rtc0","/dev/rtc"};
 for(int i=0;i<2&&!ok;i++){int fd=sys_call(SYS_open,(int)dev[i],2/*O_RDWR*/,0);if(fd<0)continue;ok=sys_call(SYS_ioctl,fd,RTC_SET_TIME,(int)tm)==0;sys_call(SYS_close,fd,0,0);}
 return ok;
}

/* Modification time of a player path (a:\dir\file, UTF-8), or 0. transform_path (0x490c20) is what
 * lfopen uses to map a:\ to the card's mount point. */
static int file_mtime(const char*path){
 static char real[0x300];static u32 st[32];
 for(int i=0;i<0x300;i++)real[i]=0;
 ((void(*)(const char*,char*))0x490c20)(path,real);
 if(sys_call(SYS_stat64,(int)real,(int)st,0)<0)return 0;
 return (int)st[72/4]; /* struct stat64 (MIPS o32 kernel layout): st_mtime at byte 72 */
}
