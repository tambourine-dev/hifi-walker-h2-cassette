/* Test driver: run an SQL script against a database with SQLite 3.12.2 (the player's version).
   usage: sqlrun DB SCRIPT.sql   ("pinyin" collation registered as a NOCASE-like stand-in) */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <time.h>
#include "sqlite-amalgamation-3120200/sqlite3.h"
static int pinyin(void*u,int a,const void*x,int b,const void*y){int n=a<b?a:b;int r=strncasecmp(x,y,n);return r?r:a-b;}
int main(int c,char**v){
 if(c!=3){fprintf(stderr,"usage: sqlrun DB SCRIPT\n");return 2;}
 FILE*f=fopen(v[2],"rb");if(!f){perror(v[2]);return 2;}
 fseek(f,0,SEEK_END);long n=ftell(f);rewind(f);char*s=malloc(n+1);fread(s,1,n,f);s[n]=0;fclose(f);
 sqlite3*db;if(sqlite3_open(v[1],&db)){fprintf(stderr,"open failed\n");return 2;}
 sqlite3_create_collation(db,"pinyin",SQLITE_UTF8,0,pinyin);
 if(getenv("SQLRUN_PROFILE")){        /* statement-by-statement timing */
  const char*t=s;while(*t){sqlite3_stmt*st=0;const char*next=0;
   if(sqlite3_prepare_v2(db,t,-1,&st,&next)){fprintf(stderr,"error: %s\n",sqlite3_errmsg(db));return 1;}
   if(!st)break;clock_t c0=clock();while(sqlite3_step(st)==SQLITE_ROW){}
   int rc=sqlite3_finalize(st);double ms=(clock()-c0)*1000.0/CLOCKS_PER_SEC;
   if(rc){fprintf(stderr,"error: %s\n",sqlite3_errmsg(db));return 1;}
   if(ms>20)fprintf(stderr,"%8.0f ms  %.110s\n",ms,t);t=next;while(*t==' '||*t=='\n')t++;}
  printf("%s ok, changes %d\n",sqlite3_libversion(),sqlite3_total_changes(db));return 0;}
 char*err=0;int rc=sqlite3_exec(db,s,0,0,&err);
 if(rc){fprintf(stderr,"error %d: %s\n",rc,err?err:"");return 1;}
 printf("%s ok, changes %d\n",sqlite3_libversion(),sqlite3_total_changes(db));sqlite3_close(db);return 0;
}
