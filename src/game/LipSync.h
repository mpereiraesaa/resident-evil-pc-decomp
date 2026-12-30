// Port addition; no original executable addresses.
//
// LipSync: the remastered characters move their jaw with the voice lines.
// When the game starts a voice clip (voice_load_and_play) the same file is
// analysed on a worker thread: a speech-band loudness envelope at 60 Hz (the
// mouth opening) and the median voice pitch. Nothing in the script says who
// speaks a line, so the speaker is chosen among the skinned characters drawn
// this frame that have a jaw: a line listed in <RE1_HD_MODELS_DIR>/
// voice_speakers.txt ("v001_01 wesker", or a model stem such as "em1024";
// "none" for nobody on screen; "v001_03 wesker 1.9 chris 3.1 wesker" for a
// clip whose speaker changes at those seconds) goes to that character only; otherwise a
// woman's or a man's model by the pitch, nearest the middle of the view.
// The choice sticks for the whole line (off screen, nobody else speaks it).
// The mouth follows the words: <RE1_HD_MODELS_DIR>/voice_visemes.txt
// (tools/voice_visemes.py) gives each clip's mouth shapes over time (lips
// shut for m/b/p, wide for "ee", round and forward for "oo", ...); they are
// blended into jaw, width and pucker curves and scaled by the voice's
// loudness, so the mouth only moves while sound is heard. A clip without a
// track falls back to the loudness (jaw) and the formant balance (width).
// Every face with eyelids blinks on its own irregular clock.
// RE1_LIP_SYNC=0 turns lip sync off, RE1_BLINK=0 the blinking. Review
// switches: RE1_LIP_SYNC_OPEN=0..1 holds every jaw open,
// RE1_LIP_SYNC_WIDTH=-1..1 every mouth round..spread, RE1_LIP_SYNC_PUCKER=0..1
// every pucker, RE1_BLINK_CLOSED=0..1 every eye closed that much.
#pragma once

#include <vector>

namespace LipSync {

bool Enabled();

// The voice clip at game path `path` (as voice_load_and_play opens it)
// starts now / the current line ends.
void VoiceStarted(const char* path);
void VoiceStopped();

struct Candidate {
    const void* key;     // stable per character instance (its Entity)
    const char* stem;    // model file stem, e.g. "char11"
    float head[3];       // head position in view space (x right, z forward)
    bool still = false;     // a face without a jaw: speaks only the lines listed as theirs
};
// The speaking candidate this frame, or -1 (no line, or nobody fits).
int ChooseSpeaker(const Candidate* c, int n);
// The character speaking the current line (its key), or null.
const void* Speaker();
// A voice line is being heard, whether or not its speaker is known.
bool LineRunning();
// Jaw angle in radians for `key` now (0 unless it is the speaker).
float JawAngle(const void* key);
// Lip corner stretch for `key` now: the mouth's width is 1 + this
// (negative rounds the lips).
float LipStretch(const void* key);
// How far the lips push forward for `key` now, 0..1 (rounded vowels).
float LipPucker(const void* key);
// Eyelid closure for `key` now, 0 open .. 1 shut.
float LidClosure(const void* key);
// The table's character for a voice stem ("" when unlisted) and whether a
// model stem plays that character ("jill" -> char11 and em1021).
bool CharacterIsModel(const char* character, const char* stem);
// A model stem that plays one of the table's characters.
bool IsCastModel(const char* stem);

// Analysis, exposed for tests: mouth opening 0..1 per 1/60 s and the median
// pitch in Hz (0 = no voiced frames). `pcm` is interleaved S16.
struct Analysis {
    std::vector<float> open;
    std::vector<float> width;    // -1 round .. 1 spread, per 1/60 s
    std::vector<float> jaw;      // from the mouth shapes (empty: use open), 0..1
    std::vector<float> pucker;   // from the mouth shapes, 0..1
    float pitchHz = 0.0f;
};
// Mouth shapes (tools/voice_visemes.py): rest, lips shut, lower lip to
// teeth, wide open, spread, round, small round, slightly open, teeth, loose round.
enum Viseme { kVisemeX, kVisemeMBP, kVisemeFV, kVisemeAI, kVisemeE, kVisemeO, kVisemeU, kVisemeL, kVisemeS,
              kVisemeR, kVisemeCount };
int VisemeOf(const char* name);   // -1 unknown
struct VisemeKey {
    float at;     // seconds into the clip
    int shape;    // Viseme
};
// Fills a.jaw, a.width and a.pucker (per 1/60 s, as a.open) from the clip's
// shapes, blended with a little anticipation and scaled by its loudness.
void ApplyVisemes(Analysis& a, const std::vector<VisemeKey>& track);
Analysis Analyse(const short* pcm, unsigned int frames, int rate, int channels);
bool IsFemaleModel(const char* stem);
const float kJawMaxRadians = 0.21f;
const float kLipSpread = 0.10f;      // widest "ee": 10 % wider
const float kLipRound = 0.16f;       // roundest "oo": 16 % narrower
// One blink's lid closure 0..1 at `t` seconds for a face whose clock is
// seeded by `seed` (tests).
float BlinkClosure(unsigned int seed, double t);


// Test hooks: install an analysed line as if it had just started, and set
// the clock (seconds since the line started; < 0 = real time).
void TestStart(const char* name, const Analysis& a);
void TestSetTime(double seconds);

}  // namespace LipSync
