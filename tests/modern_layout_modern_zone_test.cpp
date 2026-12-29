// Actual portable ModernLayout reader/patcher, Win32 pointers, no game/GPU.
#include "../src/game/ModernLayout.cpp"
#include <cassert>
#include <string>
#include <vector>
unsigned char g_RoomActionTable[288]={};DWORD g_MainStateFlagBank[2]={};BioCardLayout g_BioCard={};RDT* g_RdtPointer=nullptr;
static std::string directory,resolved;static unsigned fileStage=0,modeQueries=0;static bool enabled=false;
int g_scdEnemyBase=0;
bool ModernCamera_Enabled(){++modeQueries;return enabled;}
bool ModernCamera_Active(){assert(false&&"configured mode must not query transient view state");return false;}
unsigned char room_file_stage(){return (unsigned char)fileStage;}
unsigned int Flg_ck(int,unsigned int){return 0;}
const char* ResolveAssetRoot(const char* path,char*,size_t){std::string name=path;for(char& c:name)if(c=='\\')c='/';resolved=directory+'/'+name.substr(name.find_last_of('/')+1);return resolved.c_str();}
const char* plat_normalize_path(const char* path,char*,size_t){return path;}
void plat_debug_output(const char*){}BOOL plat_is_debugger_present(){return 0;}DWORD plat_env_get(const char*,char*,DWORD){return 0;}
static void writeLayout(unsigned room,const std::string& text,unsigned stage=0,unsigned variant=0){
 fileStage=stage;g_stageId=0;g_roomId=(unsigned char)room;g_main_state_flags=variant?MSF_CHAR_VARIANT:0;
 char name[80];std::snprintf(name,sizeof(name),"/room%X%02X%u.layout",stage+1,room,variant);FILE* f=std::fopen((directory+name).c_str(),"wb");assert(f);assert(std::fwrite(text.data(),1,text.size(),f)==text.size());assert(!std::fclose(f));
}
static unsigned short field(const unsigned char* record,unsigned offset){return *(const unsigned short*)(record+offset);}
static const unsigned char sourceDoor[24]={0x84,0x35,0xc0,0x03,0xa4,0x06,0x6c,0x07,0x01,0x00,0x1f,0x05,0x86,0x04,0xec,0x77,0x00,0x00,0x3c,0x0f,0x00,0x04,0x33,0x81};
static const char* modern="RE1LAYOUT 1\nzone_modern 0 13700 960 2550 1900\n";
static void patch(unsigned char* record,int bytes,unsigned slot,bool modernMode,unsigned expectedWidth,bool door=true){
 unsigned char before[32];std::memcpy(before,record,bytes);unsigned char* entry=g_RoomActionTable+slot*12;
 std::memset(entry,0x5a,8);entry[0]=door?1:7;entry[1]=0x81;*(unsigned short*)(entry+2)=(unsigned short)slot;unsigned char entryFields[8];std::memcpy(entryFields,entry,8);*(unsigned char**)(entry+8)=record;
 enabled=modernMode;ModernLayout_PatchAction(entry,bytes,door);const auto* output=*(const unsigned char**)(entry+8);
 assert(field(output,0)==field(record,0)&&field(output,2)==field(record,2)&&field(output,4)==expectedWidth&&field(output,6)==field(record,6));
 assert(!std::memcmp(output+8,before+8,bytes-8));assert(!std::memcmp(entry,entryFields,8));assert(!std::memcmp(record,before,bytes));
 if(expectedWidth==field(record,4))assert(output==record);else assert(output!=record);
}
int main(int argc,char** argv){
 static_assert(sizeof(void*)==4,"game record ABI");assert(argc==2);directory=argv[1];
 unsigned char record[24];std::memcpy(record,sourceDoor,24);
 // Existing sidecars continue affecting both configured modes.
 writeLayout(0x10,"RE1LAYOUT 1\nzone 0 13700 960 2000 1900\n");patch(record,24,0,false,2000);patch(record,24,0,true,2000);assert(modeQueries==0);
 // Both scopes are cached even if the first read happened in classic mode.
 writeLayout(0x11,modern);patch(record,24,0,false,1700);patch(record,24,0,true,2550);patch(record,24,0,false,1700);
 // Transient camera suspension (door/cutscene flags) does not change configured mode.
 g_main_state_flags=MSF_DOOR_TRANSITION|MSF_CAMERA_LOCK;patch(record,24,0,true,2550);
 writeLayout(0x12,"RE1LAYOUT 1\nzone_modern 0 13700 960 2550 1900\nzone 0 13700 960 2000 1900\n");patch(record,24,0,false,2000);patch(record,24,0,true,2550);
 // Generic 16-byte records retain their own 8-byte tail too.
 writeLayout(0x13,modern);patch(record,16,0,false,1700,false);patch(record,16,0,true,2550,false);
 // A scoped zone never stretches collision; legacy stretch remains global.
 RDT roomData={};RDT_BoundaryHeader collision={};RDT_Boundary boundary={};
 boundary.xMin=13700;boundary.xMax=15400;collision.group[0]=&boundary;collision.group[4]=&boundary+1;
 roomData.boundaries=(unsigned char*)&collision;g_RdtPointer=&roomData;
 writeLayout(0x14,modern);enabled=true;ModernLayout_OnRoomLoaded();assert(boundary.xMin==13700&&boundary.xMax==15400);
 writeLayout(0x15,"RE1LAYOUT 1\nstretch_x 7000 1000\n");enabled=false;ModernLayout_OnRoomLoaded();assert(boundary.xMin==14700&&boundary.xMax==16400);g_RdtPointer=nullptr;
 const char* invalid[]={"zone_modern 0 -1 960 2550 1900","zone_modern 24 13700 960 2550 1900","zone_modern 0 13700 960 0 1900","zone_modern 0 32767 960 1 1900","zone_modern 0 13700 32767 2550 1","zone_modern 0 13700 960 99999999999999999999999 1900","zone_modern 0 13700 960 2550","zone_modern 0 13700 960 2550 1900 trailing","zone_modernX 0 13700 960 2550 1900","zone_modern 0 13700.0 960 2550 1900","zone_modern +0 13700 960 2550 1900"};
 unsigned room=0x20;for(const char* line:invalid){writeLayout(room++,std::string("RE1LAYOUT 1\n")+line+'\n');patch(record,24,0,true,1700);}
 writeLayout(room++,std::string(modern).substr(0,std::strlen(modern)-1)+std::string(300,' ')+'X'+'\n');patch(record,24,0,true,1700);
 writeLayout(room++,"RE1LAYOUT 1\nzone_modern 0 13700 960 2550 1900");patch(record,24,0,true,2550); // exact EOF is valid
 writeLayout(room++,"RE1LAYOUT 1\r\nzone_modern\t0 13700 960 2550 1900\r\n");patch(record,24,0,true,2550);
 writeLayout(room++,std::string(modern)+"zone_modern 0 13700 960 1 1900\n");patch(record,24,0,true,2550); // first valid scoped slot wins
 std::string bounded="RE1LAYOUT 1\n";for(unsigned slot=0;slot<9;++slot)bounded+="zone_modern "+std::to_string(slot)+" 13700 960 2550 1900\n";
 writeLayout(room++,bounded);patch(record,24,8,true,1700);patch(record,24,0,true,2550);
 // Distinct fixture values prove file-stage/variant cache isolation, not
 // merely four identical proposal outputs.
 for(unsigned stage:{0u,5u})for(unsigned variant:{0u,1u}){
  const unsigned width=2000+(stage==5?200:0)+variant*100;
  writeLayout(0x3f,"RE1LAYOUT 1\nzone_modern 0 13700 960 "+std::to_string(width)+" 1900\n",stage,variant);
 }
 for(unsigned stage:{0u,5u})for(unsigned variant:{0u,1u}){
  fileStage=stage;g_roomId=0x3f;g_main_state_flags=variant?MSF_CHAR_VARIANT:0;
  patch(record,24,0,false,1700);patch(record,24,0,true,2000+(stage==5?200:0)+variant*100);
 }
 // Real source record fixtures are created by the Python test from each RDT,
 // or from the exact recovered 24 bytes on hosts without private source assets.
 for(unsigned stage:{0u,5u})for(unsigned variant:{0u,1u}){
  char name[80];std::snprintf(name,sizeof(name),"/ROOM%X0F%u.bin",stage+1,variant);FILE* f=std::fopen((directory+name).c_str(),"rb");assert(f);assert(std::fread(record,1,24,f)==24&&std::fgetc(f)==EOF);std::fclose(f);assert(!std::memcmp(record,sourceDoor,24));
  // Use the exact emitter-produced scoped file, never install an override.
  fileStage=stage;g_stageId=0;g_roomId=0x0f;g_main_state_flags=variant?MSF_CHAR_VARIANT:0;
  patch(record,24,0,false,1700);patch(record,24,0,true,2550);patch(record,24,0,false,1700);
  assert(field(record,0x0c)==0x0486&&field(record,0x0e)==30700&&field(record,0x12)==3900&&field(record,0x14)==1024&&field(record,0x16)==0x8133);
 }
 // Invalid call bounds cannot point a slot at a partial record copy.
 unsigned char* entry=g_RoomActionTable;*(unsigned char**)(entry+8)=record;ModernLayout_PatchAction(entry,7,true);assert(*(unsigned char**)(entry+8)==record);
 ModernLayout_PatchAction(nullptr,24,true);ModernLayout_PatchAction(entry,33,true);ModernLayout_PatchAction(entry+1,24,true);ModernLayout_PatchAction(g_RoomActionTable+288,24,true);assert(*(unsigned char**)(entry+8)==record);
 std::puts("32-bit modern-only action zones: legacy/classic parity, cached mode selection, strict bounded parsing, exact 16/24-byte tails and four original variants/returns pass");return 0;
}
