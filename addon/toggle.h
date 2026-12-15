/* Separate persistent preference; existing stock setting IDs are untouched. */
static int cassette_enabled=1,setting_loaded,setting_error,cassette_menu_index=-1;
static const u16 setting_path[]=u"/data/cassette-view.cfg",setting_temp[]=u"/data/cassette-view.tmp";
static const u16 setting_label[]=u"Cassette animation",setting_on[]=u"On",setting_off[]=u"Off",setting_failed[]=u"Error";
static int cover_range[4];
/* R18.2 "Album years" row (settings.h), after this row */
static int years_menu_index=-1;static void years_settings_append(void*list);
static void*years_settings_row(void*row,int selected);static void years_settings_ok(void*act,void*list);
static void load_setting(void){
 if(setting_loaded)return;setting_loaded=1;
 void*f=((void*(*)(const u16*,const char*))0x491000)(setting_path,"rb");if(!f)return;
 u8 b[9]={0};int n=((int(*)(void*,int,int,void*))0x4910a0)(b,1,9,f);((int(*)(void*))0x491080)(f);
 if(n==8&&b[0]=='H'&&b[1]=='2'&&b[2]=='C'&&b[3]=='V'&&b[4]==1&&b[5]<=1&&b[6]==(u8)(b[5]^255)&&b[7]=='\n')cassette_enabled=b[5];
}
static int save_setting(int enabled){
 u8 b[8]={'H','2','C','V',1,(u8)enabled,(u8)(enabled^255),'\n'};
 void*f=((void*(*)(const u16*,const char*))0x491000)(setting_temp,"wb");if(!f)return 0;
 int n=((int(*)(const void*,int,int,void*))0x4910e0)(b,1,8,f);int closed=((int(*)(void*))0x491080)(f);
 if(n!=8||closed)return 0;
 return ((int(*)(const u16*,const u16*))0x491300)(setting_temp,setting_path)==0;
}
int cassette_settings_model(void*activity){
 load_setting();setting_error=0;cassette_menu_index=-1;
 int ret=((int(*)(void*))0x4b2120)(activity);if(ret||!activity)return ret;
 void*list=field(activity,0x104);if(!list)return ret;int count=*(int*)((u8*)list+0xc);
 u32 item[0x89]={0};item[1]=0xffffffffu;u16*label=(u16*)((u8*)item+8);for(int i=0;setting_label[i];i++)label[i]=setting_label[i];
 ((int(*)(void*,void*))field(list,0x18))(list,item);
 if(*(int*)((u8*)list+0xc)==count+1)cassette_menu_index=count;
 years_settings_append(list);
 return ret;
}
void*cassette_settings_row(void*list,int index,void*row,int selected){
 if(index>=0&&index==years_menu_index)return years_settings_row(row,selected);
 if(index!=cassette_menu_index||index<0)return ((void*(*)(void*,int,void*,int))0x4af060)(list,index,row,selected);
 load_setting();
 if(!row){
  row=((void*(*)(int,const char*))0x45ed20)(5,"lg_viewgroup");if(!row)return 0;range(row,0,0,320,30);
  for(int i=0;i<2;i++){void*t=((void*(*)(int,const char*))0x45ed20)(5,"lg_textview");if(!t){((Void1)0x45ee00)(row);return 0;}((void(*)(void*,void*))0x47da20)(row,t);}
 }
 for(int i=0;i<2;i++){
  void*t=((void*(*)(void*,int))0x47d7a0)(row,i);int r[4]={i?230:10,0,i?80:220,30};
  const u16*text=i?(setting_error?setting_failed:(cassette_enabled?setting_on:setting_off)):setting_label;
  ((void(*)(void*,int,const u16*,int,int*))0x4aea20)(t,i?4:0,text,selected,r);
 }
 return row;
}
int cassette_settings_key(void*view,void*event){
 void*a=((void*(*)(void*))0x47d100)(view);
 if(a&&event&&years_menu_index>=0){
  void*list=field(a,0xfc);int modal=0;void*d=field(a,0x144);if(d&&!(*(u32*)((u8*)d+0x4c)&2))modal=1;
  u32*e=event;
  if(list&&!modal&&e[1]==2&&(e[2]==0x10||e[2]==0x800)&&((int(*)(void*))field(list,0x9c))(list)==years_menu_index){
   years_settings_ok(a,list);return 1;
  }
 }
 if(a&&event&&cassette_menu_index>=0){
  void*list=field(a,0xfc);int modal=0;void*d=field(a,0x144);if(d&&!(*(u32*)((u8*)d+0x4c)&2))modal=1;
  u32*e=event;
  if(list&&!modal&&e[1]==2&&(e[2]==0x10||e[2]==0x800)&&((int(*)(void*))field(list,0x9c))(list)==cassette_menu_index){
   load_setting();int next=!cassette_enabled;
   if(save_setting(next)){cassette_enabled=next;setting_error=0;}else setting_error=1;
   void*row=((void*(*)(void*,int))0x47d7a0)(field(list,0x64),cassette_menu_index-*(int*)((u8*)list+0xc4));
   if(row)cassette_settings_row(list,cassette_menu_index,row,1);
   ((Void1)0x47d0c0)(list);return 1;
  }
 }
 return ((int(*)(void*,void*))0x4b1440)(view,event);
}
void cassette_plane_destroy(void*state){
 if(active==state){active=0;title_ready=0;last_path[0]=0;folder_close();}
 ((Void1)0x4364c0)(state);
}
/* Hook only lg_music_player_next's negative-result cleanup. ORDER=2 returns
 * -1 after its final entry. Decoder shutdown must not discard that track's
 * still-valid path, tags, album artwork, duration or playlist selection. */
void cassette_next_end(void){
 u8*p=(u8*)0x7827f0;void(*lock)(void)=field(p,0x44),(*unlock)(void)=field(p,0x48);
 if(!lock||!unlock){((void(*)(void))0x431240)();return;}
 lock();void*list=field(p,0x28);int count=list?((int(*)(void*))field(list,0x30))(list):0;
 int last=*(int*)(p+0x24)==2&&count>0&&*(int*)(p+0x2c)==count-1&&*(u16*)(p+0x4c)!=0;
 if(last){
  ((void(*)(void))0x42df00)(); /* decoder close, preserving metadata */
  *(int*)(p+0x1064)=2;*(int*)(p+0x45c)=0;
  if(*(int*)(p+0x1c)>0)*(int*)(p+0x20)=*(int*)(p+0x1c);
 }
 unlock();if(!last)((void(*)(void))0x431240)();
}
