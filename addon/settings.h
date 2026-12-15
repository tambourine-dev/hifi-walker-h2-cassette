/* R18.2: "Album years  On/Off" as the last row of Settings (lg_activity_play_set), next to Gapless play
 * and the other playback/library options (see years.h). R18 had put it in System Settings.
 *
 * It uses R11's mechanism for its "Cassette animation" row (toggle.h): Settings' row list (act+0x104)
 * gets room for two extra rows (0x4b23a0: n + 2), cassette_settings_model appends "Cassette animation"
 * and then "Album years" (module id 0xfffffffe, outside the stock 0..14, so stock code skips it), and
 * the wrappers of the row builder (cassette_settings_row) and the key listener (cassette_settings_key)
 * draw and toggle it. Stock rows and their code paths are unchanged.
 */
/* years_menu_index: declared in toggle.h */
static const u16 years_label[]=u"Album years";
/* ss_rows, ss_toggles (diagnostics): declared in debug.h */

static void years_settings_append(void*list){
 years_menu_index=-1;if(!list)return;
 int count=*(int*)((u8*)list+0xc);
 u32 item[0x89]={0};item[1]=0xfffffffeu;
 u16*label=(u16*)((u8*)item+8);for(int i=0;years_label[i];i++)label[i]=years_label[i];
 ((int(*)(void*,void*))field(list,0x18))(list,item);
 if(*(int*)((u8*)list+0xc)==count+1)years_menu_index=count;
}

static void*years_settings_row(void*row,int selected){
 if(!row){
  row=((void*(*)(int,const char*))0x45ed20)(5,"lg_viewgroup");if(!row)return 0;range(row,0,0,320,30);
  for(int i=0;i<2;i++){void*t=((void*(*)(int,const char*))0x45ed20)(5,"lg_textview");if(!t){((Void1)0x45ee00)(row);return 0;}((void(*)(void*,void*))0x47da20)(row,t);}
  ss_rows++;
 }
 void*db=dbg_db();int on=db?years_get(db):0;
 for(int i=0;i<2;i++){
  void*t=((void*(*)(void*,int))0x47d7a0)(row,i);int r[4]={i?230:10,0,i?80:220,30};
  const u16*text=i?(on?setting_on:setting_off):years_label;
  ((void(*)(void*,int,const u16*,int,int*))0x4aea20)(t,i?4:0,text,selected,r);
 }
 return row;
}

/* OK on the row (key listener, focus == years_menu_index). */
static void years_settings_ok(void*act,void*list){
 void*db=dbg_db();
 if(stats_scan_active||!db){q_message(act,"Wait for the library update",-1);return;}
 int on=!years_get(db);
 if(years_set(on)!=0){q_message(act,"Album years: error, see report",-1);return;}
 ss_toggles++;
 void*row=((void*(*)(void*,int))0x47d7a0)(field(list,0x64),years_menu_index-*(int*)((u8*)list+0xc4));
 if(row)years_settings_row(row,1);
 ((Void1)0x47d0c0)(list);
 q_message(act,on?"Album years on":"Album years off",-1);
}
