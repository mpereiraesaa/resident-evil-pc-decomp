// Host test for src/game/SpriteSmooth.h (built by tests/test_sprite_smooth.py).
#include "../src/game/SpriteSmooth.h"
#include <cassert>
#include <cstdio>
#include <cstdlib>

int main()
{
    using namespace SpriteSmooth;
    for (int s = 0; s < kScale; s++) {
        int w[4];
        Weights(s, w);
        assert(w[0] + w[1] + w[2] + w[3] == 256);
    }
    // A red block in a clear 16x16 sheet.
    std::vector<uint32_t> src(16 * 16, 0u), out;
    for (int y = 4; y < 12; y++) for (int x = 4; x < 12; x++) src[y * 16 + x] = 0xFF0000F0u;
    Enlarge(src.data(), 16, 16, out);
    assert(out.size() == 64u * 64u);
    auto at = [&](int x, int y) { return out[y * 64 + x]; };
    assert(at(32, 32) == 0xFF0000F0u);          // the middle keeps its colour
    assert(at(2, 2) == 0u);                     // far away stays clear
    int last = 256, steps = 0;
    for (int x = 40; x < 60; x++) {
        const uint32_t p = at(x, 32);
        const int a = p >> 24;
        assert(a <= last);                      // the edge only fades
        if (a != last) steps++;
        if (a) assert((p & 0xFF) >= 0xEE && (p & 0xFFFF00) == 0);   // no black fringe
        last = a;
    }
    assert(steps > 4 && last == 0);
    for (int i = 0; i < 64; i++) assert(at(i, 20) == at(63 - i, 20) && at(20, i) == at(i, 20));
    std::vector<uint32_t> full(8 * 8, 0xFFFFFFFFu);
    Enlarge(full.data(), 8, 8, out);
    assert(out[16 * 32 + 16] == 0xFFFFFFFFu);
    puts("sprite smooth ok");
}
