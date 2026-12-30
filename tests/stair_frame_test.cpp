#include "game/StairFrame.h"
#include <cstdio>
#include <cstdlib>
#define CHECK(c) do { if (!(c)) { std::printf("stair_frame: line %d: %s\n", __LINE__, #c); std::exit(1); } } while (0)

int main()
{
    StairFrame turn; turn.sign = -1; turn.x = 19886; turn.y = 7600; turn.z = 15188;
    int p[3] = { 4700, -100, 3000 };
    turn.Move(p);
    CHECK(p[0] == 15186 && p[1] == 7500 && p[2] == 12188);
    turn.Back().Move(p);
    CHECK(p[0] == 4700 && p[1] == -100 && p[2] == 3000);
    CHECK(turn.Then(turn.Back()).Same());
    CHECK(turn.Heading(0) == 2048 && turn.Heading(3072) == 1024);
    CHECK(turn.Back().Heading(turn.Heading(700)) == 700);

    const StairFrame lift = StairFrame::Lift(6500);
    CHECK(!lift.Turned() && lift.Heading(1234) == 1234 && lift.Back().y == -6500);
    int a[3] = { 10, 20, 30 }, b[3] = { 10, 20, 30 };
    lift.Then(turn).Move(a);
    lift.Move(b); turn.Move(b);
    CHECK(a[0] == b[0] && a[1] == b[1] && a[2] == b[2]);
    std::printf("stair_frame: ok\n");
}
