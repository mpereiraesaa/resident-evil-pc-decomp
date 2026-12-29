// Port addition: the CPU mip chain both renderer backends upload for Room3D's
// surfaces (src/marni/MarniMips.h).
// g++ -std=c++17 -O2 -Isrc tests/marni_mips_test.cpp -o /tmp/marni_mips_test
#include "../src/marni/MarniMips.h"
#include <cassert>
#include <cstdio>

int main()
{
    // A 4 x 2 image: two white columns, two black, alpha 255.
    unsigned char image[4 * 2 * 4];
    for (int y = 0; y < 2; ++y)
        for (int x = 0; x < 4; ++x)
            for (int c = 0; c < 4; ++c)
                image[(y * 4 + x) * 4 + c] = (c == 3 || x < 2) ? 255 : 0;
    std::vector<MarniMipLevel> levels = MarniBuildMipChain(4, 2, image);
    assert(levels.size() == 3);                                   // 4x2, 2x1, 1x1
    assert(levels[1].width == 2 && levels[1].height == 1);
    assert(levels[2].width == 1 && levels[2].height == 1);
    assert(levels[1].rgba[0] == 255 && levels[1].rgba[4] == 0);   // each half keeps its colour
    assert(levels[2].rgba[0] == 128 && levels[2].rgba[3] == 255); // the whole: grey, opaque

    // Odd sizes round down and still end at 1 x 1.
    std::vector<unsigned char> odd(5 * 3 * 4, 100);
    levels = MarniBuildMipChain(5, 3, odd.data());
    assert(levels.size() == 3);                                   // 5x3, 2x1, 1x1
    assert(levels.back().width == 1 && levels.back().height == 1 && levels.back().rgba[0] == 100);

    assert(MarniBuildMipChain(0, 4, image).empty());
    assert(MarniBuildMipChain(4, 4, nullptr).empty());
    std::puts("marni mips ok");
    return 0;
}
