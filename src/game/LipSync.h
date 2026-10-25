// Port addition; no original executable addresses.
//
// LipSync: the remastered characters move their jaw with the voice lines.
// When the game starts a voice clip (voice_load_and_play) the same file is
// analysed on a worker thread: a speech-band loudness envelope at 60 Hz (the
// mouth opening) and the median voice pitch. Nothing in the script says who
// speaks a line, so the speaker is chosen among the skinned characters drawn
// this frame that have a jaw: a line listed in <RE1_HD_MODELS_DIR>/
// voice_speakers.txt ("v001_01 em1021") goes to that model; otherwise a
// woman's or a man's model by the pitch, nearest the middle of the view.
// The choice sticks for the whole line (off screen, nobody else speaks it). RE1_LIP_SYNC=0 turns it off;
// RE1_LIP_SYNC_OPEN=0..1 holds every jaw open (for reviews).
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
};
// The speaking candidate this frame, or -1 (no line, or nobody fits).
int ChooseSpeaker(const Candidate* c, int n);
// Jaw angle in radians for `key` now (0 unless it is the speaker).
float JawAngle(const void* key);

// Analysis, exposed for tests: mouth opening 0..1 per 1/60 s and the median
// pitch in Hz (0 = no voiced frames). `pcm` is interleaved S16.
struct Analysis {
    std::vector<float> open;
    float pitchHz = 0.0f;
};
Analysis Analyse(const short* pcm, unsigned int frames, int rate, int channels);
bool IsFemaleModel(const char* stem);
const float kJawMaxRadians = 0.21f;

// Test hooks: install an analysed line as if it had just started, and set
// the clock (seconds since the line started; < 0 = real time).
void TestStart(const char* name, const Analysis& a);
void TestSetTime(double seconds);

}  // namespace LipSync
