# How a blade cuts

[strikes.md](strikes.md) puts the body behind a hit. This page makes the weapon cut instead of slap, and keeps it and the arms out of the body. Read both before any move with a sword, an axe or a club. Contents: [The hand leads, the blade trails](#the-hand-leads-the-blade-trails) · [Cuts with one hand](#cuts-with-one-hand) · [Cuts with two hands](#cuts-with-two-hands) · [Two hands on one handle](#two-hands-on-one-handle) · [Poses between the cuts](#poses-between-the-cuts) · [Combos](#combos) · [The weapon in the file](#the-weapon-in-the-file) · [Clips made elsewhere](#clips-made-elsewhere) · [Messages](#messages)

## The hand leads, the blade trails

A sword cuts with its edge, and the edge can only lead while the blade still lags behind the hand, like the end of a whip. The usual mistake is a blade that already points at the target when the hand arrives. Then the wrist has nothing left to give, and the flat side slaps.

| Moment | Hand | Blade |
|---|---|---|
| Load, 3 frames before the hit | Back, on the side the cut comes from | Points back, away from the target |
| 1 frame before | On its way, still beside or above the body | About 90 degrees behind: it points to the side the cut comes from |
| **Hit** | In front of the chest, the arm long | **Still 15-30 degrees behind** |
| 1 frame after | Past the middle | Overtakes the hand |
| Finish, 2-3 frames after | On the far side | Points to the far side, or straight up after a rising cut |

**The finish tells the direction.** The cut itself is over in two frames, so people read it from where the blade was and where it ends up. A blade that stops on the side it came from looks like a lift or a shove, even if every number at the hit is right.

**The edge you get for free.** Round every hit the script turns the forearm and the wrist until the edge leads, as far as a real arm can. For most poses that is enough, and the result says so: `the hit: weapon tip 61 m/s, edge 3 deg off the way it cuts (aim for 20 or less)`. If no arm could do it from your pose, it says FLAT BLADE. Then take the pose from the tables below. They hold a cut for nearly every direction.

## Cuts with one hand

Each cell is `hand_r`, then `blade_r`. Take the step of an example and lay another arc into it:

1. **From the right** (the first five rows): copy [slash.json](examples/slash.json) and write the five poses into its frames 5, 7, 8, 9 and 11. **From the left** (the last three): copy [backhand.json](examples/backhand.json), frames 8, 10, 11, 12 and 14.
2. Write the leans into `chest_rot` at the first three of those frames, and take every `tilt` out of it. The turn stays as it is: the poses are made for a chest turned 84, 22, −32 and −78 degrees in the one file, and −68, −26, 8 and 58 in the other.
3. Give frame 16 (19 in the other file) the finish once more, the hand 2 or 3 cm further and lower. Take `hand_r` and `blade_r` out of frame 22 (25), so the arm finds its own way home.

| Cut | Lean of the chest: load, 1 before, hit | Load | 1 before | **Hit** | 1 after | Finish |
|---|---|---|---|---|---|---|
| Down to the left ([slash.json](examples/slash.json)) | 8, 14, 22 | `[-22, 32, 20]` `[-0.75, 0.1, 0.65]` | `[14, 46, 12]` `[-0.35, 0.65, 0.68]` | `[66, 10, -6]` `[0.85, 0.4, 0.15]` | `[57, -16, -16]` `[0.88, -0.32, 0.25]` | `[26, -42, -27]` `[0.2, -0.95, -0.15]` |
| Level to the left | 8, 14, 20 | `[-27, 43, -19]` `[-0.9, 0.4, -0.3]` | `[8, 47, -11]` `[-0.15, 0.95, 0.3]` | `[64, 14, -11]` `[0.9, 0.35, -0.3]` | `[57, -23, 1]` `[0.8, -0.15, 0.55]` | `[30, -42, 4]` `[0.2, -0.8, 0.55]` |
| Rising to the left | 24, 22, 12 | `[-29, 37, -51]` `[-0.8, 0.6, 0]` | `[19, 21, -38]` `[-0.85, 0.45, -0.35]` | `[69, 7, -7]` `[0.75, 0.1, -0.65]` | `[64, -14, 14]` `[0.85, 0.5, 0.05]` | `[33, -20, 55]` `[0.3, -0.1, 0.95]` |
| Straight down | 0, 6, 30 | `[-6, 44, 40]` `[-0.65, -0.6, 0.5]` | `[28, 23, 46]` `[-0.75, 0.05, 0.7]` | `[67, 8, 0]` `[0.75, -0.05, 0.65]` | `[46, 14, -41]` `[0.95, -0.25, -0.1]` | `[21, -11, -53]` `[0.55, -0.5, -0.65]` |
| Straight up | 26, 22, 8 | `[-19, 6, -57]` `[-0.9, -0.15, -0.45]` | `[8, 8, -40]` `[-0.6, 0.2, -0.75]` | `[59, 3, -12]` `[0.9, 0.05, -0.45]` | `[52, 1, 19]` `[0.6, 0.75, 0.25]` | `[34, -7, 53]` `[-0.3, 0.5, 0.8]` |
| Level to the right ([backhand.json](examples/backhand.json)) | 16, 18, 18 | `[6, -34, 14]` `[-0.7, -0.5, 0.45]` | `[28, -22, -2]` `[-0.4, -0.9, 0.05]` | `[52, 20, -18]` `[1, -0.1, 0.05]` | `[40, 42, -15]` `[0.95, 0.2, 0.3]` | `[4, 56, -12]` `[0.15, 0.8, 0.5]` |
| Down to the right | 4, 10, 24 | `[18, -3, 39]` `[-0.85, -0.15, 0.5]` | `[27, 3, 28]` `[-0.6, -0.45, 0.65]` | `[51, 24, -1]` `[0.95, -0.15, 0.25]` | `[36, 28, -31]` `[1, 0.05, 0.05]` | `[-11, 52, -29]` `[-0.1, 0.9, -0.4]` |
| Rising to the right | 28, 23, 5 | `[8, -32, -23]` `[-0.7, -0.7, -0.05]` | `[27, -26, -24]` `[-0.4, -0.85, -0.25]` | `[53, 24, -6]` `[0.95, -0.25, -0.1]` | `[39, 33, 10]` `[0.85, -0.2, 0.45]` | `[-7, 45, 19]` `[0.2, 0.25, 0.95]` |

All of them reach 60-75 m/s at the tip of an 85 cm blade and land within 10 degrees of the edge. In the rising cut to the right the free hand is in the way: give it `[28, -20, 6]` at frame 8 and `[2, -40, -10]` at frame 10.

## Cuts with two hands

Each of the four cuts of the [combo](#combos) is a clip of its own, and every row fits into one of them:

1. Copy the clip and write the row into the frames that it names, with its leans. The turn of the chest stays again.
2. A cut that is not the clip's own finishes somewhere else. So write its finish once more at the frame of `next`, the hand 2 or 3 cm further on, and take `hand_r` and `blade_r` out of the key after it. The arms then find their own way home.
3. Look at where the hand is on the `next` of the clip before. Is that more than 50 cm from the new load, as after a cut that ended high when the load is low? Then move the load and everything after it 2 frames later, the events and the `length` too. Otherwise the arms jump into the load.

The tip of the 78 cm blade reaches 55-65 m/s, and the edge is at most 12 degrees off.

| Cut | Clip and frames | Lean of the chest | Load | 1 before | **Hit** | Finish |
|---|---|---|---|---|---|---|
| Down to the left | [katana_1_down_left.json](examples/katana_1_down_left.json): 6, 8, 9, 11 | 1, 9, 27, 25 | `[6, 26, 19]` `[-0.9, 0.3, 0.35]` | `[24, 31, 13]` `[0, 0.35, 0.95]` | `[53, 5, -10]` `[0.85, 0.2, 0.45]` | `[25, -25, -26]` `[0.15, -0.95, -0.15]` |
| Level to the left | [katana_3_level_left.json](examples/katana_3_level_left.json): 4, 6, 7, 9 | 10, 12, 16, 14 | `[-3, 54, 8]` `[-0.8, 0.35, 0.5]` | `[27, 43, -7]` `[0.05, 1, 0.2]` | `[48, -8, -28]` `[0.9, 0.35, -0.25]` | `[21, -47, 5]` `[0.45, -0.75, 0.45]` |
| Rising to the left | the same: 4, 6, 7, 9 | 22, 18, 6, 2 | `[-28, 35, -29]` `[-0.75, 0.65, -0.1]` | `[20, 37, -39]` `[0.25, 0.95, -0.05]` | `[48, -10, -21]` `[1, -0.05, 0]` | `[27, -29, 16]` `[0.05, -0.05, 1]` |
| Straight down | [katana_4_straight_down.json](examples/katana_4_straight_down.json): 8, 10, 11, 15 | −9, 13, 34, 35 | `[12, 9, 34]` `[-0.8, 0.1, 0.6]` | `[39, 14, 21]` `[0.2, 0.15, 0.95]` | `[50, -1, -26]` `[1, 0, 0.2]` | `[45, -2, -33]` `[0.95, -0.25, -0.2]` |
| Rising to the right | [katana_2_rising_right.json](examples/katana_2_rising_right.json): 4, 6, 7, 9 | 24, 15, −1, 4 | `[15, -46, -26]` `[-0.6, -0.65, -0.5]` | `[28, -36, -16]` `[-0.7, -0.7, -0.05]` | `[55, 7, -5]` `[0.6, -0.8, -0.05]` | `[22, 27, 46]` `[0.05, 0.1, 1]` |
| Level to the right | the same: 4, 6, 7, 9 | 10, 14, 20, 18 | `[23, -47, 15]` `[-0.8, -0.4, 0.4]` | `[30, -22, 12]` `[-0.75, -0.35, 0.55]` | `[50, -4, -8]` `[0.55, -0.6, 0.6]` | `[21, 55, 22]` `[-0.15, 0.7, 0.7]` |
| Down to the right | the same: 4, 6, 7, 9 | 0, 4, 26, 28 | `[20, -33, 40]` `[-0.8, -0.35, 0.55]` | `[26, -23, 36]` `[-0.3, -0.55, 0.8]` | `[50, -7, 2]` `[0.55, -0.25, 0.8]` | `[11, 41, -29]` `[0.4, 0.9, -0.2]` |

Straight up is missing: with both hands on the handle no clean one was found. Take a rising cut.

## Two hands on one handle

`offhand` puts the other hand on the line of the blade, that many cm behind the main one. So the blade decides where the second hand goes, and the second arm has to reach it without going through the belly.

- **Blade up:** the second hand is under the main one, close to the body. Keep the main hand 36 cm or more in front, and lean the tip forward. `[36, 0, -20]` with `[0.6, -0.12, 0.78]` is a ready pose in which nothing touches.
- **Blade back over the shoulder:** the second hand is in front of the main one. This is why a wind-up over the right shoulder works, and one behind the back does not.
- **Main hand far to the right:** the left arm cannot follow. Turn the chest instead, 60-75 degrees in a load.
- **The arms stay bent.** At the hit the leading elbow is 30-50 degrees from straight, and only a cut from the left stretches it. The hands reach 14-19 m/s, less than one hand alone, but the blade still brings the tip to 50-65 m/s.
- **After a cut to the left the arms cross.** The leading forearm lies over the second one, as after a golf swing. Both make room for each other by themselves, but say which way round, or the second arm may flip over the first: `"elbow_l": [0.3, -0.7, -0.7]` at the follow-through and at the last key before the next hit, then `null` after that hit.
- **One hand lets go?** Then it is a one-handed cut. Leave `offhand` out and key that hand.

## Poses between the cuts

| Pose | Hands | Chest `turn`, `lean` | `hand_r` | `blade_r` |
|---|---|---|---|---|
| Ready | one | 26, 14 | `[30, 22, -20]` | `[0.6, -0.25, 0.75]` |
| Ready | two | 16, 6 | `[38, 2, -22]` | `[0.8, -0.1, 0.55]` |
| High guard, sword over the head | two | 18, −8 | `[14, 8, 38]` | `[-0.65, -0.1, 0.75]` |
| Low guard, tip down | one | 40, 8 | `[14, 34, -44]` | `[0.5, 0.35, -0.75]` |
| At the shoulder, tip up | two | 40, 0 | `[14, 22, 8]` | `[-0.35, 0.15, 0.9]` |
| Resting on the shoulder | one | 20, 4 | `[16, 26, -14]` | `[-0.55, 0.1, 0.85]` |
| Block overhead | one | 5, 6 | `[30, 22, 22]` | `[0.15, -1, -0.15]` |
| Block overhead | two | 5, 2 | `[34, 6, 22]` | `[0.15, 1, -0.1]` |
| Thrust, loaded | one | 80, 8 | `[-14, 25, -8]` | `[1, -0.1, 0.5]` |
| Thrust lands | one | −40, 30 | `[70, 10, -6]` | `[1, -0.2, 0.15]` |

## Combos

One cut per click is [one clip per cut](strikes.md#combos), each with its own way back to the ready pose: [katana_1_down_left.json](examples/katana_1_down_left.json), [katana_2_rising_right.json](examples/katana_2_rising_right.json), [katana_3_level_left.json](examples/katana_3_level_left.json) and [katana_4_straight_down.json](examples/katana_4_straight_down.json), the last one with a big step.

- **With one hand,** [slash.json](examples/slash.json), [backhand.json](examples/backhand.json) and [thrust.json](examples/thrust.json) can follow each other as they are, with a backhand cut between two of the others. Their `next` is 13, 15 and 12.
- **A cut ends where the next one starts.** So choose the next direction from where the blade is:

  | The cut went | The blade is now | Next |
  |---|---|---|
  | Down or level to the left | Left | Rising, level or down to the right |
  | Rising to the left | High on the left | Down to the right, straight down |
  | Down or level to the right | Right | Rising, level or down to the left, a thrust |
  | Rising to the right | High on the right | Down or level to the left, straight down |
  | Straight down | Low in the middle | Rising to either side, straight up, a thrust |

- **On `next` the blade is only on its way to the next load.** It has followed through and starts to turn over, 6 frames after the hit. Fully wound up it would look odd when no click comes, and it would have to whip round after a late one.
- **The way home is a move too.** The blade comes back through the front, along the side it is on, and the hands arrive before the hips are up. Never let it point straight at the body on the way.
- **The hit comes on frame 7,** and the load on frame 4. The first cut starts from the ready pose and takes 2 frames more, the big last one 4.
- **Four cuts, four directions, different heights.** Two of the same kind in a row look like a loop.
- **After a late click the second hand leaves the handle for 2 or 3 frames,** up to 7 cm in these clips, because a game fades each arm by itself. Hardly anybody sees it at that speed. Hand IK in the game closes the gap.

[flurry_katana.json](examples/flurry_katana.json) has the same four directions in one clip of 2.5 seconds, for an enemy or a cutscene. There the third cut takes a step past the other foot, which a combo for the player cannot do, because every hit has to end with the same foot in front. From one hit to the next load takes 6-7 frames, then the usual 3 to the hit. More about such clips is in [strikes.md](strikes.md#one-clip-with-several-hits).

## The weapon in the file

`"weapon": {"hand": "r", "length": 78, "offhand": 17}`

- **Measure `length` on your weapon,** from the middle of the fist to the tip. The speed of the tip, its edge and what it passes through are measured with it.
- **A club, a hammer or a staff has no edge.** Say `"edge": false`, and nobody complains about one.
- In Unreal the sword sits on the bone `weapon_r` ([how](unreal.md)). In this set its edge is on the side of the knuckles.

## Clips made elsewhere

A file from Cascadeur, Blender, a generator or a motion capture pack does not say what it holds or when it hits. Tell the checker:

```
python motion.py check flurry.glb -o out --weapon r:78:both --hits 9-12,18-21,28-31,45-48
python motion.py check cut_1.glb cut_2.glb cut_3.glb -o out --weapon r:78:both --hits 8-11,6-9,6-9 --next 15,13
```

- `--weapon` is the hand and the length in cm, with `:both` when the other hand is on the handle too.
- `--hits` are the frames of the hits, or the first and last frame of each window. Don't know them? Run it once without, and it lists the moments that look like one.
- **Several files are a combo,** one clip per hit in the right order. Then `--hits` has one entry for each file, and `--next` the frame of each but the last from which the game lets the next click take over. The combo is then played with quick and with late clicks, as when you [build one](strikes.md#combos).
- If the file has a bone `weapon_l` or `weapon_r`, that is where the weapon is. If not, the checker lays it across the palm as in a normal grip.
- Did a frame-by-frame tool make it? Then TIP JUMPS is the one to look for: a single frame with the blade out of line hardly shows at the hand, and is a jolt of 20 cm at the tip.

## Messages

| Message | What to do |
|---|---|
| FLAT BLADE | Copy the hand and the blade of the same direction from the tables above, at the frame before the hit and at the hit. Mostly the blade is too far ahead: turn it back 15-30 degrees at the hit and about 90 a frame earlier. No edge on this weapon? `"edge": false` |
| BLADE OUT OF REACH | Move the hand so that the forearm points nearer to where the blade should go, or turn the blade less |
| TIP JUMPS | One frame does not fit its neighbours. Turn the blade evenly there, or move the key a few frames away |
| HAND OFF THE HANDLE | The second hand leaves its place on the handle. In your own clip that cannot happen while it is within reach. In one from elsewhere, tie that hand to the weapon with IK. Fine if it lets go on purpose |
| THROUGH THE BODY, an arm | Move that hand away from the body. With two hands on the handle, move the main one: further forward, or to the side of the other arm |
| THROUGH THE BODY, one arm in the other | With two hands on the handle: [say which one is on top](#two-hands-on-one-handle), or turn the blade so that its handle points away from the leading forearm. Otherwise keep the hands apart |
| THROUGH THE BODY, the weapon | Move the hand further out, or turn the blade away from the body there. On the way from one cut to the next, give the blade a key that takes it round the outside |
| THROUGH THE FLOOR, the weapon | Lift the hand, or turn the blade up there. It happens after a cut that goes down |
