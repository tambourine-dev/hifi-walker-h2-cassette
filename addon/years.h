/* R18: "Album years" setting (System Settings). On: albums whose tracks carry a year are listed as
 * "Name (Year)" (years_on.sql); off: their names from the tags (years_off.sql). The setting lives in
 * CASSETTE_STATE ('album_years'); it is applied when switched and again after every library update,
 * because the update rebuilds the library from the tags. Statistics and the Last.fm log keep the
 * album names from the tags (CASSETTE_ALBUM_ORIG, stats.sql).
 */
#include "years_on_sql.h"
#include "years_off_sql.h"
/* years_rc, years_runs, years_err: declared in debug.h (shown in the report) */
static int years_get(void*db){
 int v=0;void*st;
 sq_exec(db,"CREATE TABLE IF NOT EXISTS main.CASSETTE_STATE(k TEXT PRIMARY KEY, v INT)");
 if(!sq_prep(db,"SELECT v FROM main.CASSETTE_STATE WHERE k='album_years'",&st)){if(sq_step(st)==SQL_ROW)v=sq_int(st,0);}
 sq_done(st);return v!=0;
}
static int years_run(void*db,int on){
 char*err=0;years_err[0]=0;years_runs++;
 int rc=sql_exec(db,"begin transaction",0);
 if(rc==0){
  rc=sql_exec(db,on?years_on_sql:years_off_sql,&err);
  if(rc==0)rc=sql_exec(db,"commit",0);
  if(rc!=0)sql_exec(db,"rollback",0);
 }
 if(err){int i=0;while(err[i]&&i<119){years_err[i]=err[i];i++;}years_err[i]=0;((void(*)(void*))0x51d360)(err);}
 return years_rc=rc;
}
/* After the library tidy-up (scan thread). */
static void years_after_tidy(void*db){if(db)years_run(db,years_get(db));}
/* Switch the setting (UI thread). Returns 0 on success. */
static int years_set(int on){
 void*db=dbg_db();if(!db)return -1;
 sq_exec(db,"CREATE TABLE IF NOT EXISTS main.CASSETTE_STATE(k TEXT PRIMARY KEY, v INT)");
 void*st;
 if(sq_prep(db,"INSERT OR REPLACE INTO main.CASSETTE_STATE VALUES ('album_years',?)",&st)){sq_done(st);return -1;}
 sq_bind_int(st,1,on?1:0);sq_step(st);sq_done(st);
 return years_run(db,on);
}

/* R18.1: the stock library scan never reads the year tag (it zeroes the record's year at +0x30c and asks
 * only for tags 0x201-0x205, 0x208, 7), so MEDIA_TABLE.year was 0 for every song. The four scan paths
 * that insert into MEDIA_TABLE call 0x500360(meta, record) to copy the tags; they now call this instead,
 * which also reads tag 0x209 (year/date) like sa_get_info does: an integer (type 2) or text such as
 * "2017-05-05", read like lg_wcsatoi/strtol (leading number). */
/* ys_tags, ys_years: declared in debug.h */
static int ys_parse(const void*v){
 const unsigned short*w=(const unsigned short*)v;const unsigned char*b=(const unsigned char*)v;
 int wide=!(b[0]>='0'&&b[0]<='9'&&b[1]>='0'&&b[1]<='9');   /* "20" as bytes: an 8-bit string */
 int i=0,n=0,d=0;
 for(;;i++){unsigned c=wide?w[i]:b[i];if(c!=' '&&c!='\t')break;}
 for(;d<9;i++,d++){unsigned c=wide?w[i]:b[i];if(c<'0'||c>'9')break;n=n*10+(int)(c-'0');}
 return n;
}
void ay_scan_meta(void*meta,unsigned char*rec){
 ((void(*)(void*,void*))0x500360)(meta,rec);
 if(!meta)return;
 unsigned*it=((unsigned*(*)(void*,int))0x5002c0)(meta,0x209);
 if(!it||!it[4])return;
 ys_tags++;
 int y=it[0]==2?(int)it[4]:ys_parse((const void*)it[4]);
 if(y>0){*(int*)(rec+0x30c)=y;ys_years++;}
}
