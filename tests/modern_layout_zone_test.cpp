// Port-only 32-bit regression for ModernLayout's action-zone overrides (a
// reading's [[action_zone]], the .layout file's `zone SLOT X Z W D` lines).
// Build with -ffunction-sections -fdata-sections -Wl,--gc-sections; the
// engine symbols ModernLayout touches are stubbed below.
#include "../src/game/ModernLayout.cpp"
#include <cassert>
#include <string>

unsigned char g_RoomActionTable[288];
DWORD g_MainStateFlagBank[2];
BioCardLayout g_BioCard;
RDT* g_RdtPointer;
int g_scdEnemyBase = 0;
static std::string s_layoutPath;
bool ModernCamera_Enabled() { return false; }
unsigned char room_file_stage(void) { return 3; }
unsigned int Flg_ck(int, unsigned int) { return 0; }
const char* ResolveAssetRoot(const char*, char*, size_t) { return s_layoutPath.c_str(); }
const char* plat_normalize_path(const char* path, char*, size_t) { return path; }
void plat_debug_output(const char*) {}
BOOL plat_is_debugger_present(void) { return 0; }
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }

static void WriteLayout(unsigned int key, const char* text) {
    // A fresh name per case: Read() keeps the last room's layout by key.
    s_layoutPath = "build/modern-layout-zone-test-" + std::to_string(key) + ".layout";
    FILE* f = fopen(s_layoutPath.c_str(), "w");
    assert(f);
    fputs(text, f);
    fclose(f);
    g_roomId = (unsigned char)key;
}

static unsigned short Field(const unsigned char* entry, int offset) {
    const unsigned char* record = *(unsigned char* const*)(entry + 8);
    return *(const unsigned short*)(record + offset);
}

int main() {
    static_assert(sizeof(void*) == 4, "game regressions run as 32-bit");
    // A door record in slot 1: zone x 16900 z 10500 w 600 d 400, lock 3,
    // destination byte 0x47, arrival x 12000.
    unsigned char door[24] = {};
    *(unsigned short*)(door + 0) = 16900;
    *(unsigned short*)(door + 2) = 10500;
    *(unsigned short*)(door + 4) = 600;
    *(unsigned short*)(door + 6) = 400;
    door[0x0C] = 3;
    door[0x0D] = 0x47;
    *(unsigned short*)(door + 0x0E) = 12000;
    unsigned char* entry = g_RoomActionTable + 12;   // slot 1
    auto reset = [&] { *(unsigned char**)(entry + 8) = door; };

    // The zone is redrawn; lock, destination and arrival are the record's.
    WriteLayout(0x10, "RE1LAYOUT 1\nzone 1 16425 10450 1335 500\n");
    reset();
    ModernLayout_PatchAction(entry, 24, true);
    assert(*(unsigned char**)(entry + 8) != door);              // a copy, the RDT's record untouched
    assert(Field(entry, 0) == 16425 && Field(entry, 2) == 10450);
    assert(Field(entry, 4) == 1335 && Field(entry, 6) == 500);
    assert((*(unsigned char**)(entry + 8))[0x0C] == 3 && (*(unsigned char**)(entry + 8))[0x0D] == 0x47);

    // A stair cluster loads a second widened room beside this one: its door in
    // the same slot must not replace the first room's record.
    unsigned char* first = *(unsigned char**)(entry + 8);
    g_scdEnemyBase = 16;
    WriteLayout(0x20, "RE1LAYOUT 1\nzone 1 100 200 300 400\n");
    reset();
    ModernLayout_PatchAction(entry, 24, true);
    assert(*(unsigned char**)(entry + 8) != first && Field(entry, 0) == 100);
    *(unsigned char**)(entry + 8) = first;
    assert(Field(entry, 0) == 16425 && Field(entry, 2) == 10450);
    g_scdEnemyBase = 0;
    assert(Field(entry, 0x0E) == 12000);
    assert(*(unsigned short*)(door + 0) == 16900);

    // Another slot's override leaves this record alone.
    WriteLayout(0x11, "RE1LAYOUT 1\nzone 2 100 100 50 50\n");
    reset();
    ModernLayout_PatchAction(entry, 24, true);
    assert(*(unsigned char**)(entry + 8) == door);

    // Out-of-range lines are ignored.
    WriteLayout(0x12, "RE1LAYOUT 1\nzone 24 100 100 50 50\nzone 1 32700 0 100 10\nzone 1 0 0 0 10\n");
    reset();
    ModernLayout_PatchAction(entry, 24, true);
    assert(*(unsigned char**)(entry + 8) == door);

    // In a widened room the override is in original coordinates and is
    // widened like the record it replaces: x >= 7000 moves +1000.
    WriteLayout(0x13, "RE1LAYOUT 1\nstretch_x 7000 1000\nzone 1 16425 10450 1335 500\n");
    reset();
    ModernLayout_PatchAction(entry, 24, true);
    assert(Field(entry, 0) == 17425 && Field(entry, 4) == 1335);

    // Without a layout file nothing changes.
    s_layoutPath = "build/modern-layout-zone-test-missing.layout";
    remove(s_layoutPath.c_str());
    g_roomId = 0x14;
    reset();
    ModernLayout_PatchAction(entry, 24, true);
    assert(*(unsigned char**)(entry + 8) == door);
    for (int key = 0x10; key <= 0x13; ++key)
        remove(("build/modern-layout-zone-test-" + std::to_string(key) + ".layout").c_str());
    return 0;
}
