/* R14: library tidy-up after every successful "Update music library" (see library.sql):
 *   1. hides duplicate copies of a track found in another album folder,
 *   2. separates different albums that share a name ("Name (Artist)" / "Name (Year)"),
 *   3. re-links favorites and recently played entries whose files moved.
 * Runs as one transaction on the player's own connection; any error rolls everything back
 * and is shown in the diagnostics report. Only the database is changed, never the card.
 */
#include "library_sql.h"
static void years_after_tidy(void*db);   /* years.h (R18) */
/* lib_rc, lib_err: declared in debug.h (shown in the report) */
static int sql_exec(void*db,const char*sql,char**err){return ((int(*)(void*,const char*,void*,void*,char**))0x57e0c0)(db,sql,0,0,err);}
static void library_tidy(void){
 void*db=dbg_db();lib_rc=-1;lib_err[0]=0;if(!db)return;
 char*err=0;
 lib_rc=sql_exec(db,"begin transaction",&err);
 if(lib_rc==0){
  lib_rc=sql_exec(db,library_sql,&err);
  if(lib_rc==0)lib_rc=sql_exec(db,"commit",0);
  if(lib_rc!=0)sql_exec(db,"rollback",0);
 }
 if(err){int i=0;while(err[i]&&i<159){lib_err[i]=err[i];i++;}lib_err[i]=0;((void(*)(void*))0x51d360)(err);}
 years_after_tidy(db);                    /* R18: album years, also after a failed tidy-up */
}
