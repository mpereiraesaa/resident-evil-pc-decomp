// Mip chains for textures drawn at a distance (Room3D's tiled room surfaces).
//
// CPU reference/fallback box filter shared by both backends. Power-of-two
// room textures normally generate their chain on the GPU; NPOT textures and
// RE1_CPU_MIPS=1 retain this exact filter for deterministic comparisons.
#pragma once

#include <vector>

// One level of a mip chain: tightly packed RGBA8 rows.
struct MarniMipLevel {
    int width;
    int height;
    std::vector<unsigned char> rgba;
};

// The full chain from `rgba` (level 0, width x height) down to 1 x 1. Each
// level halves each side (rounding down, at least 1), every texel the mean of
// the up to 2 x 2 texels it covers in the level above.
inline std::vector<MarniMipLevel> MarniBuildMipChain(int width, int height, const unsigned char* rgba)
{
    std::vector<MarniMipLevel> levels;
    if (width <= 0 || height <= 0 || rgba == nullptr) return levels;
    levels.push_back({width, height, std::vector<unsigned char>(rgba, rgba + (size_t)width * height * 4)});
    while (levels.back().width > 1 || levels.back().height > 1) {
        const MarniMipLevel& up = levels.back();
        MarniMipLevel down;
        down.width = up.width > 1 ? up.width / 2 : 1;
        down.height = up.height > 1 ? up.height / 2 : 1;
        down.rgba.resize((size_t)down.width * down.height * 4);
        for (int y = 0; y < down.height; ++y) {
            const int y0 = up.height > 1 ? 2 * y : 0;
            const int y1 = (up.height > 1 && y0 + 1 < up.height) ? y0 + 1 : y0;
            for (int x = 0; x < down.width; ++x) {
                const int x0 = up.width > 1 ? 2 * x : 0;
                const int x1 = (up.width > 1 && x0 + 1 < up.width) ? x0 + 1 : x0;
                for (int c = 0; c < 4; ++c) {
                    const unsigned sum = up.rgba[((size_t)y0 * up.width + x0) * 4 + c] +
                                         up.rgba[((size_t)y0 * up.width + x1) * 4 + c] +
                                         up.rgba[((size_t)y1 * up.width + x0) * 4 + c] +
                                         up.rgba[((size_t)y1 * up.width + x1) * 4 + c];
                    down.rgba[((size_t)y * down.width + x) * 4 + c] = (unsigned char)((sum + 2) / 4);
                }
            }
        }
        levels.push_back(std::move(down));
    }
    return levels;
}
