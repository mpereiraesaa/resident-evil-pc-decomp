// Port addition; see EnemyNav.h.
#include "EnemyNav.h"
#include <algorithm>
#include <cmath>
#include <cstdlib>

void EnemyNav::Build(int x0, int z0, int x1, int z1, Blocked blocked, void* context) {
    x0_ = x0; z0_ = z0;
    wide_ = std::max(0, std::min(400, (x1 - x0) / kCell + 1));
    deep_ = std::max(0, std::min(400, (z1 - z0) / kCell + 1));
    cells_.assign((size_t)wide_ * deep_, 0);
    for (int j = 0; j < deep_; ++j)
        for (int i = 0; i < wide_; ++i)
            cells_[j * wide_ + i] = blocked(context, x0 + i * kCell + kCell / 2, z0 + j * kCell + kCell / 2) ? 0 : 2;
    for (int j = 0; j < deep_; ++j)
        for (int i = 0; i < wide_; ++i) {
            unsigned char& c = cells_[j * wide_ + i];
            if (c == 0) continue;
            for (int b = -1; b <= 1; ++b)
                for (int a = -1; a <= 1; ++a)
                    if (i + a < 0 || j + b < 0 || i + a >= wide_ || j + b >= deep_ || cells_[(j + b) * wide_ + i + a] == 0) c = 1;
        }
    cost_.assign(cells_.size(), 0);
    from_.assign(cells_.size(), -1);
    stamp_.assign(cells_.size(), 0);
    search_ = 0;
}

int EnemyNav::Index(float x, float z) const {
    const int i = (int)std::floor((x - x0_) / kCell), j = (int)std::floor((z - z0_) / kCell);
    return i < 0 || j < 0 || i >= wide_ || j >= deep_ ? -1 : j * wide_ + i;
}

bool EnemyNav::Free(float x, float z) const {
    const int at = Index(x, z);
    return at >= 0 && cells_[at] != 0;
}

bool EnemyNav::Nearest(float x, float z, float reach, float out[2]) const {
    if (Free(x, z)) { out[0] = x; out[1] = z; return true; }
    float best = reach * reach;
    bool found = false;
    const int r = (int)(reach / kCell) + 1;
    const int ci = (int)std::floor((x - x0_) / kCell), cj = (int)std::floor((z - z0_) / kCell);
    for (int j = std::max(0, cj - r); j <= std::min(deep_ - 1, cj + r); ++j)
        for (int i = std::max(0, ci - r); i <= std::min(wide_ - 1, ci + r); ++i) {
            if (cells_[j * wide_ + i] == 0) continue;
            const float px = (float)(x0_ + i * kCell + kCell / 2), pz = (float)(z0_ + j * kCell + kCell / 2);
            const float d = (px - x) * (px - x) + (pz - z) * (pz - z);
            if (d < best) { best = d; out[0] = px; out[1] = pz; found = true; }
        }
    return found;
}

bool EnemyNav::Straight(float ax, float az, float bx, float bz) const {
    const float dx = bx - ax, dz = bz - az, length = std::sqrt(dx * dx + dz * dz);
    const int steps = (int)(length / (kCell * 0.5f)) + 1;
    for (int s = 1; s <= steps; ++s)
        if (!Free(ax + dx * s / steps, az + dz * s / steps)) return false;
    return true;
}

bool EnemyNav::Way(float ax, float az, float bx, float bz, const EnemyNavCrowd* crowd, int crowds,
                   float next[2], float* length) {
    next[0] = bx; next[1] = bz;
    *length = std::sqrt((bx - ax) * (bx - ax) + (bz - az) * (bz - az));
    float start[2], end[2];
    if (Empty() || !Nearest(ax, az, 900, start)) return false;
    const bool there = Nearest(bx, bz, 900, end);
    if (!there) { end[0] = bx; end[1] = bz; }

    const int first = Index(start[0], start[1]), goal = there ? Index(end[0], end[1]) : -1;
    const float ei = (end[0] - x0_) / kCell - 0.5f, ej = (end[1] - z0_) / kCell - 0.5f;
    auto ahead = [&](int at) {
        const float di = std::fabs(at % wide_ - ei), dj = std::fabs(at / wide_ - ej);
        return std::max(di, dj) + 0.414f * std::min(di, dj);
    };
    if (++search_ == 0x7fffffff) { std::fill(stamp_.begin(), stamp_.end(), 0); search_ = 1; }
    typedef std::pair<float, int> Entry;
    static std::vector<Entry> heap;
    heap.clear();
    auto worse = [](const Entry& a, const Entry& b) { return a.first > b.first; };
    cost_[first] = 0; from_[first] = -1; stamp_[first] = search_;
    heap.push_back(Entry(ahead(first), first));
    int nearest = first;
    float nearestLeft = ahead(first);
    bool found = false;
    while (!heap.empty()) {
        std::pop_heap(heap.begin(), heap.end(), worse);
        const Entry top = heap.back();
        heap.pop_back();
        const int at = top.second;
        if (top.first > cost_[at] + ahead(at) + 0.001f) continue;       // reached cheaper meanwhile
        if (at == goal) { nearest = at; found = true; break; }
        if (ahead(at) < nearestLeft) { nearestLeft = ahead(at); nearest = at; }
        const int i = at % wide_, j = at / wide_;
        for (int b = -1; b <= 1; ++b)
            for (int a = -1; a <= 1; ++a) {
                if ((a == 0 && b == 0) || i + a < 0 || j + b < 0 || i + a >= wide_ || j + b >= deep_) continue;
                const int to = (j + b) * wide_ + i + a;
                if (cells_[to] == 0) continue;
                if (a != 0 && b != 0 && (cells_[j * wide_ + i + a] == 0 || cells_[(j + b) * wide_ + i] == 0)) continue;   // no cut corners
                float price = a != 0 && b != 0 ? 1.414f : 1.0f;
                if (cells_[to] == 1) price += 0.6f;
                const float px = (float)(x0_ + (i + a) * kCell + kCell / 2), pz = (float)(z0_ + (j + b) * kCell + kCell / 2);
                for (int c = 0; c < crowds; ++c) {
                    const float x = crowd[c].x - px, z = crowd[c].z - pz, d = x * x + z * z;
                    if (d < 900.0f * 900.0f) price += 7.0f; else if (d < 1500.0f * 1500.0f) price += 1.5f;
                }
                const float total = cost_[at] + price;
                if (stamp_[to] == search_ && cost_[to] <= total) continue;
                stamp_[to] = search_; cost_[to] = total; from_[to] = at;
                heap.push_back(Entry(total + ahead(to), to));
                std::push_heap(heap.begin(), heap.end(), worse);
            }
    }

    static std::vector<int> path;
    path.clear();
    for (int at = nearest; at >= 0; at = from_[at]) path.push_back(at);
    std::reverse(path.begin(), path.end());
    auto x = [&](int at) { return (float)(x0_ + at % wide_ * kCell + kCell / 2); };
    auto z = [&](int at) { return (float)(z0_ + at / wide_ * kCell + kCell / 2); };
    float walked = 0;
    for (size_t k = 1; k < path.size(); ++k) walked += std::hypot(x(path[k]) - x(path[k - 1]), z(path[k]) - z(path[k - 1]));
    *length = std::max(*length, walked);
    // As far along as a straight walk goes, but not across a body it goes round.
    const bool off = !Free(ax, az);
    size_t far = path.size() > 1 ? 1 : 0;
    for (size_t k = path.size() - 1; k > far; --k) {
        if (k > 60) k = 60;
        const float tx = x(path[k]), tz = z(path[k]);
        if (off || !Straight(ax, az, tx, tz)) continue;
        bool body = false;
        const float dx = tx - ax, dz = tz - az, l2 = dx * dx + dz * dz;
        for (int c = 0; c < crowds && !body && l2 > 1; ++c) {
            const float t = ((crowd[c].x - ax) * dx + (crowd[c].z - az) * dz) / l2;
            const float px = ax + dx * t - crowd[c].x, pz = az + dz * t - crowd[c].z;
            body = t > 0.05f && t < 0.95f && px * px + pz * pz < 850.0f * 850.0f;
        }
        if (!body) { far = k; break; }
    }
    if (found && far == path.size() - 1 && Free(bx, bz)) { next[0] = bx; next[1] = bz; }
    else { next[0] = x(path[far]); next[1] = z(path[far]); }
    return found;
}
