// Port addition; no original executable addresses.
//
// EnemyMind: what the enemies know, shared by every kind. Modern camera only;
// the classic view keeps the original AI. docs/ENEMY_AI.md.
//   - Senses: sight in front of them (walls block it), hearing (gunfire, running
//     steps), touch and wounds. They know where the player was last, go there,
//     look around for a while and calm down.
//   - Ways: round furniture and round each other (EnemyNav).
//   - Turns: at most two of them attack; the others spread out and wait.
//   - Fairness: nobody attacks from outside the picture without a sound first.
// The kinds use it from their own controllers (ZombieMind, DogMind, ...), which
// play the original motions, sounds and attacks.
#pragma once

struct Entity;

struct EnemyMind {
    enum State { Calm, Notice, Hunt, Search };
    int kind;                   // entity id this mind belongs to, -1 free
    State state;
    int since;                  // tick the state began
    bool sees;                  // now, unhindered
    bool attacker;              // it is its turn
    float known[2];             // where it believes the player is, own room's frame
    float heading[2];           // which way the player went, unit or zero
    int knownTick;
    int health;
    float goal[2];              // where it walks
    float next[2];              // the next point on the way there
    float left;                 // length of that way
    bool reaches;               // the goal can be reached
    int planTick;
    int senseTick;              // it last looked and listened
    float at[2]; int stillTick;  // where it stands, and since when
    int searched;               // places looked at
    int loudTick;               // its last voice
    int slotTick; bool slot;    // the waiting place
    float place[2];
    unsigned seed;
    float nature;               // 0..1, this one's own temper
    int side;                   // -1 or 1: the side it prefers to come from
    // the kind's controller
    int phase, phaseTick, readyTick, count;
    int restTick;               // no turn before this
    int dodgeTick, leapTick;
    int strikeTick;             // its last attack
    float pace, carry;
};

struct EnemySenses {
    float sight, halfAngle;     // units; game angle (1024 = 90 degrees)
    float close;                // noticed at this distance whatever way it looks
    int react[2];               // ticks to react, near and far
    int remember;               // ticks it goes on knowing after losing sight
    int searchTicks;
};

bool EnemyMind_Enabled(void);
void EnemyMind_Reset(void);
void EnemyMind_Tick(void);                       // once a tick, before the enemies' updates
int EnemyMind_Now(void);
// The player made a noise heard this far (units).
void EnemyMind_Noise(float reach);

// During an enemy's own update, ENTITY being that enemy:
EnemyMind* EnemyMind_Of(void);                   // NULL when the original AI keeps it (stairs, cutscenes)
void EnemyMind_Sense(EnemyMind* m, const EnemySenses& senses);   // senses, state and the known place
float EnemyMind_PlayerDistance(void);
int EnemyMind_AngleTo(float x, float z);         // signed game angle left to turn, -2048..2047
void EnemyMind_WalkTo(EnemyMind* m, float x, float z);   // plans when needed; fills next, left, reaches
// Stopped by a wall at the end of a way that does not lead to the goal: no use running on.
bool EnemyMind_WayEnds(const EnemyMind* m);
bool EnemyMind_FloorFree(float x, float z);
bool EnemyMind_FloorStraight(float ax, float az, float bx, float bz);
bool EnemyMind_FloorNearest(float x, float z, float reach, float out[2]);
// Where to go on a hunt: to the player, first from this one's own side, or,
// when it waits, to a place round the player away from the others.
void EnemyMind_HuntGoal(EnemyMind* m, float ring, bool waits, float out[2]);
// Another body closer than `reach`.
bool EnemyMind_Crowded(float reach);
// Another of its kind is on its way out of the same hole (`behavior`): wait for it.
bool EnemyMind_HoleTaken(int behavior, float reach);
// Walking close to another: which way to keep off it (game angle to add) and how
// much of its pace is left (the one further from the goal lets the other go first).
void EnemyMind_KeepApart(const EnemyMind* m, float reach, int* turn, float* pace);
// After a step: moves it out of a body closer than `room`, a little each tick.
// `away` is then a place clear of it.
enum EnemyRoom { EnemyRoomClear, EnemyRoomMine, EnemyRoomTheirs };   // whose way it is: who is nearer to the player
EnemyRoom EnemyMind_KeepOut(float room, float away[2], float most = 40.0f, bool held = false);
// The same for what swims, creeps or flies by the original's rules: a soft push,
// but not for the one that holds the player. Nothing in the classic view.
void EnemyMind_Drift(float room);
// Another way to go round the player: to its back or side, on in a circle, or
// straight away from it. False when there is no floor for it.
enum EnemyFlank { EnemyFlankBehind, EnemyFlankCircle, EnemyFlankAway };
bool EnemyMind_FlankGoal(EnemyMind* m, float ring, EnemyFlank way, float out[2]);
int EnemyMind_PlayerFacing(void);                // game angle between where the player looks and this enemy
// A free run at the player, up to a body's length from it: a player with its
// back to a wall stands where a wide enemy never could.
bool EnemyMind_ClearRun(const EnemyMind* m);
bool EnemyMind_AimedAt(void);                    // the player holds a gun on this enemy
// The next place to look at; false when it has looked enough.
bool EnemyMind_SearchGoal(EnemyMind* m, float out[2]);
bool EnemyMind_InPicture(const Entity* e);
// May it strike now? Its turn, and heard or seen before it does. Makes the
// sound itself (Snd_em id) and says no until it could be heard.
bool EnemyMind_MayStrike(EnemyMind* m, int sound);
// The same rules for the kinds that keep the original's decisions (chimeras,
// spiders, crows, wasps, snakes, Neptune's kin): may this one start an attack?
// Always yes in the classic view.
bool EnemyMind_AllowStrike(int sound);
// A way round the furniture for a kind that keeps the original's decisions: turns
// it by at most `most`. False when the original steers (classic view, stairs).
bool EnemyMind_Steer(int most);
// Nobody holds the player, or did a moment ago.
bool EnemyMind_PlayerFree(void);
void EnemyMind_Voice(EnemyMind* m, int sound);
const EnemyMind* EnemyMind_Peek(int slot);      // for the play-through driver; NULL without one
float EnemyMind_Random(EnemyMind* m);            // 0..1
bool EnemyMind_PlayerMovesQuietly(void);
