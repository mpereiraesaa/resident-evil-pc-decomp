# Enemy AI with the modern camera

With the modern camera the enemies see, hear, search and take turns. The classic
view keeps the original AI untouched, and `RE1_ENEMY_MIND=0` turns the new one
off in both. Everything here is a port addition: the originals' motions, sounds,
attacks and damage are reused, only the decisions between them are new.

| File | What it does |
|---|---|
| `src/game/EnemyNav` | the way round furniture: a grid of 200 units and a shortest path, made from the room's own collision for each body size |
| `src/game/EnemyMind` | what every kind shares: senses, the known place, turns, fairness |
| `src/game/entities/ZombieMind`, `DogMind`, `HunterMind` | how these three move and choose |

## Senses

`Calm -> Notice -> Hunt -> Search -> Calm`, one mind for each enemy.

- **Sight** reaches 13000 to 15000 units inside about 95 degrees to each side.
  The drawn walls block it. Very near, they notice whatever way they look.
- **Hearing**: a shot (14000 units) and running steps (6500 units).
  Walking is quiet. A noise makes a calm enemy take notice; it is not stopped by walls.
- **A wound** starts the hunt at once.
- Without sight or sound they follow for about a second more, then go to the last
  place they know, look at up to four places around it, first the way the player
  went, and calm down (12 to 15 seconds).

## Turns and fairness

- Two enemies attack at the same time at most, and only one dog of a pack. The
  others spread out round the player and wait.
- Nobody takes hold of a held player, nor for 45 ticks after a release.
- An attack from outside the picture needs a sound at least 18 ticks before it.
- A body stopped by a wall on the way to a place it cannot reach counts as arrived
  (`EnemyMind_WayEnds`): it stops and searches there. It only searches places it can walk to.
- Neptunes, snakes, wasps and crows are pushed softly out of each other
  (`EnemyMind_Drift`); the original lets them pass through one another.
- While aiming, the view goes down to 74 degrees, so a snake or a spider at the
  player's feet can be shot (it was 54).
- A Neptune with the player in its mouth makes the others, which lie still then, give
  way (`neptune_clear_way`).
- Wasps leave the nest one after the other (`EnemyMind_HoleTaken`).
- A noise made while an enemy is busy with an original motion is heard right after it.
- Dogs and hunters keep out of each other's bodies (`EnemyMind_KeepOut`): the one
  further from the player gives way.
- Lunges and leaps are announced and hardly turn, so that a step aside avoids them.
- Chimeras, spiders, crows, wasps, snakes and Neptune's kin keep the original's
  decisions; they ask `EnemyMind_AllowStrike` before an attack. Snakes also use
  `EnemyMind_Steer` to go round furniture.
- Bosses (Yawn, Plant 42, Black Tiger, both Tyrants) are the original's.

## The kinds

- **Zombie.** Paces between 0.85 and 1.35 of the original's. The motion plays
  faster with the ground it covers, so the feet do not slide. Each comes from its
  own side and halts now and then. Some of them lunge from 1900 to 3300 units:
  they rear up and roar for 26 ticks, run for at most 26 ticks and then have to
  recover for a second. During a lunge the grip only reaches straight ahead.
- **Dog.** Circles at 3600 units. The one whose turn it is growls, goes for the
  side or the back and springs from 1100 to 3500 units with the original leap;
  then it backs off and another one has its turn. After two seconds without a
  flank it comes from the front.
- **Hunter.** Prowls at 4200 units and goes for the flank. It claws when near.
  For a leap it crouches and screams for 24 ticks; it comes down where the player
  was halfway through that. Under a gun held on it for 16 to 32 ticks it steps
  aside when there is room, then not again for five seconds or more. The
  beheading keeps its rule (health of 15 or less), but is announced as well.

## What stays the original's

`EnemyMind_Of()` returns nothing, and the original decides, in cutscenes, on
stairs and on the way between joined rooms ([STAIR_CLUSTERS.md](STAIR_CLUSTERS.md)).
The same holds for enemies a script moves, lying or feeding zombies, dogs that come
through a window, and hunters in hiding.

## Looking at it

- `RE1_DEBUGLOG=1` writes `[mind]` lines: changes of state, lunges, leaps, sidesteps.
- `tools/play_session.py` has the steps to reach a room with its enemies back
  (`revive`, `hardy`, `near`, `aim`, `side`), see [PLAY_SESSION.md](PLAY_SESSION.md).
- `tests/test_enemy_mind.py` compiles and runs `enemy_mind_test.cpp` (ways, senses,
  turns, fairness) and `enemy_kinds_test.cpp` (zombies, dogs, hunters).

## What a whole game costs

A test player that never dodges fought the enemy rooms, handgun for zombies and
shotgun for the rest (`near`, `fight`, `struggle`; 1 January 2027). In the same 22
rooms Jill used 130 handgun rounds and 101 shells (115 and 104 with the original AI);
in six rooms Chris used 107 handgun rounds (116). Standing still costs more health
than before, 9 % for Jill and about half as much again for Chris in those rooms:
stepping away from a warned attack is now worth it. Bosses are beaten as before.

Measured per kill: about six handgun rounds for a zombie; for a hunter or a dog about
four shells, one magnum round, one or two bazooka rounds, or 20 to 40 units of flamethrower fuel.

The enemy rooms were also fought in story order on one shared supply, only what the
game has handed out by then. Jill beat 68 of 70 enemies and finished with 49 handgun,
24 magnum and 50 bazooka rounds and healing to spare. Chris beat 60 of 72 with 36
magnum rounds unused, but standing still cost him more healing than there is: he has
to dodge, as with the original AI (1638 points against 1285 by the end of the second
mansion visit). Bosses other than Black Tiger are not in these runs.
