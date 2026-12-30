// Port addition: how one room of a stair pair lies in the other's coordinates.
// Every original room has its own origin; the two rooms a flight joins differ
// by a height, some also by a shift in the plan (1:01-2:01) or by half a turn
// with a shift (5:03-5:05). Half a turn keeps every coordinate an integer.
// Header only and free of game state, so tests/stair_frame_test.cpp checks it.
#pragma once

struct StairFrame {
    int sign = 1;               // -1: turned half round
    int x = 0, y = 0, z = 0;    // to = sign * from + (x, z) in the plan, from + y in height

    static StairFrame Lift(int dy) { StairFrame f; f.y = dy; return f; }
    bool Turned() const { return sign < 0; }
    bool Same() const { return sign > 0 && x == 0 && y == 0 && z == 0; }
    int X(int v) const { return sign * v + x; }
    int Y(int v) const { return v + y; }
    int Z(int v) const { return sign * v + z; }
    int Heading(int angle) const { return sign < 0 ? (angle + 2048) & 0xFFF : angle; }
    void Move(int p[3]) const { p[0] = X(p[0]); p[1] = Y(p[1]); p[2] = Z(p[2]); }
    StairFrame Back() const {
        StairFrame f;
        f.sign = sign; f.x = -sign * x; f.y = -y; f.z = -sign * z;
        return f;
    }
    // This frame's change, then `next`.
    StairFrame Then(const StairFrame& next) const {
        StairFrame f;
        f.sign = sign * next.sign;
        f.x = next.sign * x + next.x; f.y = y + next.y; f.z = next.sign * z + next.z;
        return f;
    }
};
