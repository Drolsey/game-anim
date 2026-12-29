# How to make a kick land

Read this page before any kick or knee, after [strikes.md](strikes.md). A kick looks soft when the leg swings up like a plank, when it stops short of the target, or when the rest of the body stands still and watches. Contents: [What a hard kick measures](#what-a-hard-kick-measures) · [The poses](#the-poses) · [The foot in the air](#the-foot-in-the-air) · [Five kicks](#five-kicks-to-start-from) · [Changing one](#changing-one) · [Messages](#messages)

## What a hard kick measures

From 23 motion-captured standing kicks made for games. Each range is the middle half. The checker complains past the last column, and where it says *, only when two of those come together.

| | Front | Round: low, middle, high | Side and spinning | Too weak |
|---|---|---|---|---|
| Top speed of the foot, seen from the hips | 19-27 m/s | 30-33 | 15-20 | under 12 |
| Top speed of the hip joint behind it | 5-6 m/s | 4-6 | 4-7 | under 3.5 |
| Knee folds first, to | 105-155 degrees | 70-110 | 135-150 | under 45 |
| Knee at full reach, away from straight | 6-11 degrees | 3-7 | 5-17 | over 25 |
| Hips turn from the load to the hit | 35-70 degrees | 85-135 | 70-140, spinning 245 | under 20 * |
| Standing foot turns | 20-30 degrees | 75-125 | 95-165, spinning 205 | under 12 * |
| Trunk leans away from upright at the hit | 25-30 degrees | 30-40 | 40-65 | |
| Trunk swings, from the load to the hit | 40-60 degrees | 50-65 | 65-75 | under 18 * |
| Hips higher at the hit than in the guard | 10-15 cm | 6-15 | 12-17 | |
| Hips from the standing foot, seen from above | 17-22 cm | 24-28 | 30-43 | over 50 |
| Hand on the kicking side travels | 85-100 cm | 100-120 | 45-100 | both under 30 * |
| The other hand travels | 65-80 cm | 75-95 | 105-160 | |
| Foot off the floor to the hit | 3-6 frames | 3-5 | 5-12 | |
| Most folded knee to the hit | 1-2 frames | 1-2 | 2-4 | |
| Hit to the foot back on the floor | 7-10 frames | 9-10 | 10-12 | |

**The knee goes first, the foot whips after it.** The foot stays back near the body while the knee and the hips come round. Then the leg opens in two frames. That is where all the speed comes from.

## The poses

Frames are at 30 fps and for the [roundhouse](examples/roundhouse.json). The others differ by a few frames.

| Pose | Frame | What has to be true |
|---|---|---|
| Guard | 0 | The same guard as every strike |
| **Load** | 3 | The front foot steps out **and turns out**, ready to be pivoted on. The hips dip and drive forward, the chest leans in, the back heel is high |
| Lift | 4 | The front foot is down, the kicking foot comes off the floor (`up` 3) and gets its first `ankle_r` key |
| **Fold** | 7, two before the hit | The weight is over the standing foot. The knee is up, **the foot is still behind it**, and the hips have turned about two thirds of their way. This key leaves with `accelerate` |
| **Hit** | 9 | The leg is long, the hips are round, the chest leans away from the target, and the arm on the kicking side has swung down and back |
| Follow | 11 | A round kick swings on past the target. A front or side kick pushes 4-5 cm deeper |
| **Fold back** | 15 | The knee folds again before the foot goes down. A leg that drops straight looks like a toy soldier |
| Down | 20 | The foot lands where the guard needs it. Then the standing foot takes a small hop (`up` 3) back to its own angle |

- **Reach through the target.** At the hit, the ball of the foot is 101-107 cm in front of the `hips` control. Key it 1-3 cm further than the leg can go. When the leg stays bent, the checker says how many cm are left.
- **Turn the standing foot with the hips.** Key `foot_l_rot` at the lift, the fold and the hit: -24, -76, -104 for a round kick. Without it the knee would tear, and that is what KNEE TWIST says. A `lean` of 4-14 while it turns lifts the heel, because people pivot on the ball of the foot.
- **Stay over that foot,** and rise into the hit: the hips are lowest in the load and highest at the hit.
- **Let the hips tip by themselves.** Leave `tilt` out of `hips_rot`. The hip of the kicking leg goes up with the foot, less in a front kick than in the others, and the chest leans the other way.
- **Lean away with `chest_rot`.** In a side or spinning kick the chest faces away from the target, so there `lean` forward is away from it: 40-48.
- **Swing the arms.** The hand on the kicking side goes down and back as the leg goes out, about 100 cm. The other one stays up at the chin.
- **Keep the eyes on the target.** `head_rot` stays near `turn` 0 while everything under it turns. In a spin, the head whips round first and arrives before the body.
- **`root` follows the standing foot,** not the hips, so it is 44-56 cm forward at the hit, and back where the guard ends 8 frames before the last one.

## The foot in the air

A planted foot is held to the floor by `foot_r_rot`. A foot in the air hangs on its shin, and for that it needs a key of its own:

| `ankle_r` | The foot | Use |
|---|---|---|
| `"point"` | Toes away, 45 degrees | The fold of a round or snapping kick. 36 at the hit |
| `"flex"` | Toes up, 15 degrees | The fold of a push, side or back kick, which land with the sole or the heel. 0-8 at the hit |
| `"loose"` | Hangs, 25 degrees | On the way up and on the way down |
| `{"bend": 30, "side": 0}` | Any angle: + points the toes, + turns the sole in | |

- Key it on the frame where the foot leaves the floor, and at every pose until it is down. It does nothing on the floor.
- **The knee points where the hips face.** To aim the knee, turn the hips.
- For a step, a jump or a run it does the same. `null` gives the foot back to `foot_r_rot`.

## Five kicks to start from

Each one is a finished clip, free of problems and checked on a mannequin, from the same guard as the [eleven strikes](strikes.md#eleven-strikes-to-start-from), and with `stance` they start and end in [the stance of your game](strikes.md#from-the-stance-and-back). **Copy the closest file and change it.** Numbers in pairs are the fold, then the hit.

| Kick | Frames | Hips up | Hips `turn` | Chest `turn` | Chest `lean` | Standing foot `turn` | Foot | What makes it this kick |
|---|---|---|---|---|---|---|---|---|
| [Front](examples/front_kick.json) | 8, 10 | 91, 95 | 34, -30 | 26, 14 | 26, 6 | -2, -14 | `[92, 2, 74]` `[185, 0, 112]` | A push. The knee comes up to the chest with the hips leaning back, then the hips shove the sole out |
| [Low](examples/low_kick.json) | 6, 8 | 84, 86 | -46, -96 | 8, -10 | 30, 18 | -72, -104 | `[16, 52, 46]` `[167, -6, 50]` | To the thigh. The quickest: a small fold, and the chest stays over it |
| [Roundhouse](examples/roundhouse.json) | 7, 9 | 88, 91 | -56, -98 | 4, -12 | 22, 4 | -76, -104 | `[26, 53, 62]` `[171, 4, 119]` | To the ribs. The knee comes round from the side and the shin whips past it |
| [Side](examples/side_kick.json) | 9, 11 | 97, 95 | -82, -94 | -32, -112 | 22, 40 | -112, -142 | `[94, -20, 74]` `[189, -14, 106]` | The knee crosses the body, then the leg goes straight out sideways while the chest falls away |
| [Spinning](examples/spin_kick.json) | 11, 13 | 97, 95 | 236, 266 | 274, 234 | 22, 44 | 206, 214 | `[102, -14, 76]` `[195, 0, 106]` | A full turn over the right shoulder. The front foot steps across first, the head leads |

A spin goes on counting: it ends in the guard at 388 degrees, which is 28 and one full turn.

## Changing one

- **Higher or lower:** a thigh is 50 cm up, ribs 115, a head 160. Move the foot in the fold, the hit and the follow, and bring it closer when it goes higher, because it moves on a circle round the hip. The checker says how many cm it is off. For a head kick, change the roundhouse to: fold `foot_r` `[30, 50, 84]`, hit `[156, 2, 158]`, follow `[140, -56, 162]`, hips 95 up, chest `lean` -6 at the hit and -16 after it.
- **The other leg:** swap `l` and `r` and change the sign of every *right* number, `tilt` and `turn`. For a kick with the front leg, the back foot first steps past it, turned out, and becomes the standing foot. There is no example of that.
- **Heavier, or easier to see coming:** move every key from the fold on, and the events, 3-6 frames later. Never stretch the two frames before the hit.
- **In a combo** a kick with the right leg takes the place of a cross. It follows a jab or a lead hook, and winds up a jab, a lead hook or a backhand cut ([why](strikes.md#combos)). [fists_4_low_kick.json](examples/fists_4_low_kick.json) is the last hit of a combo, after a jab, a cross and a lead hook. The spinning kick goes the other way round: a jab flows into it, because the chest is already turning right. All five fit into a combo as they are, with the numbers for `next` from [that page](strikes.md#combos). They take over later than punches do, because the foot on the floor has to be back on its place first.
- **A knee strike** is the first half of a front kick, up to the fold, with the ankle on `"point"` and the hips driving into it. Call its events `hit_knee_start` and `hit_knee_end`, or the checker will look for a hand. It reports the speed and the height, but there were too few captured knees to compare them with.
- **Jumping kicks** have no example. Both feet leave the floor, and the captured ones differ too much from each other to give a rule.

The other half of the impact happens in the game: see [What the game adds](strikes.md#what-the-game-adds).

## Messages

| Message | What to do |
|---|---|
| SOFT HIT: the foot reaches only ... | Put the fold two frames before the hit, with `accelerate`, and the foot further back in it |
| SOFT HIT: the hip behind it ... | Turn the hips further between the fold and the hit, or push them 15-20 cm forward |
| SOFT HIT: the knee folds only ... | Bring the foot closer to the body in the fold |
| SOFT HIT: the leg stays bent ... | Move the foot out by as many cm as it says |
| LEG ONLY | Change everything it names. Two of them together make a statue with a moving leg |
| OFF BALANCE | Move the hips over the standing foot, or step closer in the load |
| KNEE TWIST | Turn the standing foot with the hips (`foot_l_rot`) |
| KNEE FOLDS TOO FAR | The foot is too close to its own hip. Move it away by as many cm as it says |
| KNEE JUMPS | The foot passes so close to its own hip that the knee is thrown round. Add a key at the frame it names and take the foot under the hip there, 30 cm or more away |
| BROKEN ANKLE | The foot is in the air without an `ankle_r` key |
| OUT OF REACH foot_r | More than 3 cm too far. Pull the target in, or bring the hips closer |
