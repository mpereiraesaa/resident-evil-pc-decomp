// SpriteSmooth.h - port-only enlargement of the original effect sprite sheets.
//
// A cubic B-spline over premultiplied colour: outlines and shading come out
// round, and the transparent key's black never bleeds into an edge.
#pragma once
#include <cstdint>
#include <vector>

namespace SpriteSmooth {

constexpr int kScale = 4;

// Weights (of 256) of the four texels round output sample `sub`
// (0..kScale-1); the first one is texel x-2 for the left half of a texel and
// x-1 for the right.
inline int Weights(int sub, int w[4])
{
    float f = (sub + 0.5f) / kScale - 0.5f;
    const int first = f < 0 ? -2 : -1;
    if (f < 0) f += 1.0f;
    const float g = 1.0f - f;
    w[0] = (int)(g * g * g / 6.0f * 256.0f + 0.5f);
    w[2] = (int)((3 * g * g * g - 6 * g * g + 4) / 6.0f * 256.0f + 0.5f);
    w[3] = (int)(f * f * f / 6.0f * 256.0f + 0.5f);
    w[1] = (int)((3 * f * f * f - 6 * f * f + 4) / 6.0f * 256.0f + 0.5f);
    w[w[1] > w[2] ? 1 : 2] += 256 - w[0] - w[1] - w[2] - w[3];   // the rounding
    return first;
}

// rgba: width*height texels, 0xAABBGGRR, each fully clear or fully opaque (the
// sheets are colour-keyed). Texels beyond the sheet are clear. Runs while a
// room loads, so it only touches the cells round something drawn.
inline void Enlarge(const uint32_t* rgba, int width, int height, std::vector<uint32_t>& out)
{
    const int W = width * kScale;
    out.assign((size_t)W * height * kScale, 0u);
    int weight[kScale][4], first[kScale];
    for (int s = 0; s < kScale; s++) first[s] = Weights(s, weight[s]);

    for (int y = 0; y < height; y++) {
        for (int x = 0; x < width; x++) {
            // The 5x5 texels round this one, as separate channels.
            int c[5][5][4];
            bool any = false, flat = true;
            const uint32_t centre = rgba[(size_t)y * width + x];
            for (int j = 0; j < 5; j++) {
                const int sy = y + j - 2;
                for (int i = 0; i < 5; i++) {
                    const int sx = x + i - 2;
                    uint32_t p = 0;
                    if (sy >= 0 && sy < height && sx >= 0 && sx < width) p = rgba[(size_t)sy * width + sx];
                    if ((p >> 24) == 0) p = 0;
                    any |= p != 0;
                    flat &= p == centre;
                    for (int k = 0; k < 4; k++) c[j][i][k] = (int)((p >> (8 * k)) & 0xFF);
                }
            }
            if (!any) continue;
            uint32_t* cell = &out[((size_t)y * W + x) * kScale];
            if (flat) {
                for (int t = 0; t < kScale; t++)
                    for (int s = 0; s < kScale; s++) cell[t * W + s] = centre;
                continue;
            }
            int row[5][kScale][4];
            for (int j = 0; j < 5; j++)
                for (int s = 0; s < kScale; s++) {
                    const int* w = weight[s];
                    const int (*t)[4] = &c[j][first[s] + 2];
                    for (int k = 0; k < 4; k++)
                        row[j][s][k] = t[0][k] * w[0] + t[1][k] * w[1] + t[2][k] * w[2] + t[3][k] * w[3];
                }
            for (int t = 0; t < kScale; t++) {
                const int* w = weight[t];
                const int j = first[t] + 2;
                for (int s = 0; s < kScale; s++) {
                    int v[4];
                    for (int k = 0; k < 4; k++)
                        v[k] = row[j][s][k] * w[0] + row[j + 1][s][k] * w[1]
                             + row[j + 2][s][k] * w[2] + row[j + 3][s][k] * w[3];
                    const int alpha = (v[3] + 32768) >> 16;
                    if (alpha <= 0) continue;
                    uint32_t px = (uint32_t)alpha << 24;
                    for (int k = 0; k < 3; k++) {
                        int q = alpha == 255 ? (v[k] + 32768) >> 16 : (v[k] >> 4) * 255 / (v[3] >> 4);
                        px |= (uint32_t)(q > 255 ? 255 : q) << (8 * k);
                    }
                    cell[t * W + s] = px;
                }
            }
        }
    }
}

} // namespace SpriteSmooth
