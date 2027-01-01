// Port addition; no original executable addresses.
//
// EnemyNav: the way round furniture. A coarse grid of where a body's centre may
// stand, and the shortest way over it, with a price for walking close to walls
// and into other enemies. Knows nothing of the engine (tests/enemy_mind_test.cpp).
#pragma once
#include <vector>

struct EnemyNavCrowd { float x, z; };       // another body: gone round, not through

class EnemyNav {
public:
    typedef bool (*Blocked)(void* context, int x, int z);
    static const int kCell = 200;

    void Build(int x0, int z0, int x1, int z1, Blocked blocked, void* context);
    bool Empty() const { return wide_ == 0; }
    bool Free(float x, float z) const;
    // The nearest free place within `reach`; false when there is none.
    bool Nearest(float x, float z, float reach, float out[2]) const;
    // A straight walk stays on free floor.
    bool Straight(float ax, float az, float bx, float bz) const;
    // The next point to walk to on the way from a to b, as far ahead as a
    // straight walk goes; `length` is the whole way. False when b cannot be
    // reached: then the point leads to the reachable place nearest to it.
    bool Way(float ax, float az, float bx, float bz, const EnemyNavCrowd* crowd, int crowds,
             float next[2], float* length);

private:
    int Index(float x, float z) const;
    int x0_ = 0, z0_ = 0, wide_ = 0, deep_ = 0;
    std::vector<unsigned char> cells_;      // 0 blocked, 1 beside a wall, 2 open
    std::vector<float> cost_;
    std::vector<int> from_, stamp_;
    int search_ = 0;
};
