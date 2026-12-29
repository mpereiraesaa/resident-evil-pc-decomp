// QaReport.cpp - in-game bug reports for play testers (port addition)
//
// Hold L3 + R3 (both stick clicks) for half a second, or press F12, and the game
// writes one folder under diagnostic_files/ in the working directory:
//
//   diagnostic_files/0012-s1r06-154207/
//     screen.ppm    the frame exactly as presented
//     report.json   where, looking at what, and the game's state (below)
//     log.txt       the tail of re1_debug.log, when RE1_DEBUGLOG=1
//
// report.json carries the stage, room, character variant and fixed camera;
// the player's position and facing; the modern camera's eye and target and the
// first mesh hit on its centre ray (tools/qa_report.py maps that point back to
// the face, material and `# obj` label of the installed room OBJ); live enemy
// positions; whether the modern camera and modern lighting are on; and the
// installed mesh fingerprint. Frames are saved through the existing one-shot
// capture (g_testShotName), so both renderers support it without changes.

#include "../Globals.h"
#include "../DebugPrint.h"
#include "../platform/platform.h"
#include "../marni/MarniXInput.h"
#include "BioCard.h"
#include <cmath>
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <ctime>

extern char g_testShotName[64];                                   // ModernCamera.cpp / MarniDX.cpp
extern bool ModernCamera_Active(void);                            // ModernCamera.cpp
extern bool ModernCamera_GetView(float from[3], float to[3]);     // ModernCamera.cpp
extern float Room3D_Raycast(const float origin[3], const float dir[3], float limit, int which);
extern bool Room3D_IsActive(void);                                // Room3D.cpp
extern bool Room3D_TexturesReady();
extern bool Room3D_ModernLightingActive();                        // Room3D.cpp
extern bool Room3D_AssetMeshFingerprint(unsigned int stage, unsigned int room,
                                        unsigned int variant, unsigned int* result);

namespace {

const DWORD kCombo = MARNI_XI_BTN_LTHUMB | MARNI_XI_BTN_RTHUMB;   // L3 + R3: Create opens the options menu
const int kHoldTicks = 15;       // half a second at the 30 Hz game tick
const int kToastTicks = 60;
const int kVkF12 = 0x7B;

enum Phase { IDLE, SCREEN };
Phase s_phase = IDLE;
int s_held = 0;
bool s_latched = false;          // the combo must be released before the next report
int s_toast = 0;
int s_number = 0;
char s_dir[64] = "";

// Scripted runs cannot press keys (test input bypasses the window): with
// RE1_QA_REPORT_AT=N the game files one report N ticks into modern camera.
bool AutoTrigger()
{
    static const char* env = getenv("RE1_QA_REPORT_AT");
    static const int at = env ? atoi(env) : 0;
    static int ticks = 0;
    static bool fired = false;
    if (at <= 0 || fired || !ModernCamera_Active()) return false;
    if (++ticks < at) return false;
    fired = true;
    return true;
}

bool ComboDown()
{
    const JoystickEntry& pad = g_pMasterInputState.joysticks[0];
    const bool padDown = pad.enabled && (pad.currPress & kCombo) == kCombo;
    return padDown || (plat_key_state(kVkF12) & 0x8000) != 0;
}

int NextNumber()
{
    // Continue after the highest report already on disk (a counter file, so
    // numbers stay unique across sessions without listing the folder).
    if (s_number == 0) {
        if (FILE* f = fopen("diagnostic_files/next.txt", "r")) {
            if (fscanf(f, "%d", &s_number) != 1) s_number = 0;
            fclose(f);
        }
        if (s_number < 1) s_number = 1;
    }
    const int n = s_number++;
    if (FILE* f = fopen("diagnostic_files/next.txt", "w")) {
        fprintf(f, "%d\n", s_number);
        fclose(f);
    }
    return n;
}

void CopyLogTail(const char* path)
{
    FILE* in = fopen("re1_debug.log", "rb");
    if (!in) return;
    const long keep = 64 * 1024;
    fseek(in, 0, SEEK_END);
    const long size = ftell(in);
    fseek(in, size > keep ? size - keep : 0, SEEK_SET);
    if (FILE* out = fopen(path, "wb")) {
        char buf[4096];
        size_t n;
        while ((n = fread(buf, 1, sizeof(buf), in)) > 0) fwrite(buf, 1, n, out);
        fclose(out);
    }
    fclose(in);
}

void WriteReport(int number)
{
    char path[96];
    snprintf(path, sizeof(path), "%s/report.json", s_dir);
    FILE* f = fopen(path, "w");
    if (!f) return;
    const int stage = (int)g_stageId + 1;
    const int room = (int)g_roomId;
    const int variant = (g_main_state_flags & MSF_CHAR_VARIANT) ? 1 : 0;
    const time_t now = time(nullptr);
    char stamp[32];
    strftime(stamp, sizeof(stamp), "%Y-%m-%dT%H:%M:%S", localtime(&now));
    fprintf(f, "{\n  \"schema\": 1,\n  \"report\": %d,\n  \"time\": \"%s\",\n", number, stamp);
    fprintf(f, "  \"stage\": %d,\n  \"room\": %d,\n  \"room_name\": \"ROOM%X%02X0\",\n", stage, room, stage, room);
    fprintf(f, "  \"character_variant\": %d,\n  \"fixed_camera\": %d,\n", variant, (int)g_roomCameraId);
    unsigned int fingerprint = 0;
    const bool haveMesh = Room3D_AssetMeshFingerprint((unsigned)stage, (unsigned)room, (unsigned)variant, &fingerprint);
    char print[16] = "null";
    if (haveMesh) snprintf(print, sizeof(print), "%u", fingerprint);
    fprintf(f, "  \"room3d\": { \"active\": %s, \"mesh_fingerprint\": %s, \"modern_lighting\": %s, \"textures_ready\": %s },\n",
            Room3D_IsActive() ? "true" : "false", print, Room3D_ModernLightingActive() ? "true" : "false", Room3D_TexturesReady() ? "true" : "false");
    fprintf(f, "  \"player\": { \"x\": %d, \"y\": %d, \"z\": %d, \"facing\": %d, \"animation\": %d },\n",
            (int)g_playerEntity.position.x, (int)g_playerEntity.position.y, (int)g_playerEntity.position.z,
            (int)g_playerEntity.directionAngle, (int)g_playerEntity.animationId);
    float from[3] = { 0, 0, 0 }, to[3] = { 0, 0, 0 };
    const bool modern = ModernCamera_Active() && ModernCamera_GetView(from, to);
    fprintf(f, "  \"camera\": { \"mode\": \"%s\"", modern ? "modern" : "fixed");
    if (modern) {
        float dir[3] = { to[0] - from[0], to[1] - from[1], to[2] - from[2] };
        const float length = sqrtf(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
        fprintf(f, ", \"from\": [%.1f, %.1f, %.1f], \"to\": [%.1f, %.1f, %.1f]",
                from[0], from[1], from[2], to[0], to[1], to[2]);
        if (length > 1e-3f) {
            for (float& c : dir) c /= length;
            const float limit = 60000.0f;
            const float any = Room3D_Raycast(from, dir, limit, 0);
            const float shell = Room3D_Raycast(from, dir, limit, 1);
            const auto hit = [&](const char* key, float t) {
                if (t >= limit) { fprintf(f, ", \"%s\": null", key); return; }
                fprintf(f, ", \"%s\": { \"distance\": %.1f, \"point\": [%.1f, %.1f, %.1f] }", key, t,
                        from[0] + dir[0] * t, from[1] + dir[1] * t, from[2] + dir[2] * t);
            };
            hit("center_hit", any);
            hit("center_hit_shell", shell);
        }
    }
    fprintf(f, " },\n  \"enemies\": [");
    bool first = true;
    for (int i = 0; i < 30; ++i) {
        const Entity& e = g_EnemiesList[i];
        if ((e.status_flags & 1) == 0) continue;
        fprintf(f, "%s\n    { \"slot\": %d, \"id\": %d, \"x\": %d, \"y\": %d, \"z\": %d }", first ? "" : ",", i,
                (int)e.id, (int)e.position.x, (int)e.position.y, (int)e.position.z);
        first = false;
    }
    fprintf(f, "%s],\n  \"files\": [\"screen.ppm\", \"report.json\", \"log.txt\"]\n}\n", first ? "" : "\n  ");
    fclose(f);
}

void Toast(void)
{
    if (s_toast <= 0) return;
    --s_toast;
    snprintf(PRINT_TEXT_BUFFER, sizeof(PRINT_TEXT_BUFFER), "REPORT %04d SAVED", s_number - 1);
    PrintText8x8(8, 8, 2, 1);
}

}  // namespace

// Called once per game tick (GameLoop.cpp), after the cameras update.
void QaReport_Update(void)
{
    Toast();
    switch (s_phase) {
    case IDLE: {
        if (AutoTrigger()) {
            s_held = kHoldTicks;
        } else if (!ComboDown()) {
            s_held = 0;
            s_latched = false;
            return;
        } else if (s_latched || ++s_held < kHoldTicks) {
            return;
        }
        s_latched = true;
        plat_mkdir("diagnostic_files");
        const int number = NextNumber();
        const time_t now = time(nullptr);
        char clock[16];
        strftime(clock, sizeof(clock), "%H%M%S", localtime(&now));
        snprintf(s_dir, sizeof(s_dir), "diagnostic_files/%04d-s%dr%02X-%s", number, (int)g_stageId + 1,
                 (int)g_roomId, clock);
        plat_mkdir(s_dir);
        WriteReport(number);
        char log[96];
        snprintf(log, sizeof(log), "%s/log.txt", s_dir);
        CopyLogTail(log);
        snprintf(g_testShotName, sizeof(g_testShotName), "%s/screen.ppm", s_dir);
        dbg_printf("[qa-report] %s", s_dir);
        s_phase = SCREEN;
        return;
    }
    case SCREEN:
        if (g_testShotName[0] != 0) return;          // not presented yet
        s_phase = IDLE;
        s_toast = kToastTicks;
        return;
    }
}
