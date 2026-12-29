# Clip format for motion.py

You pose the way an animator does: put the hips, feet, hands and head where they should be, and the script works out the knees, shoulders, elbows, forearms and wrists, and [what the body does by itself](#what-the-body-does-by-itself) between your poses. Planted feet stay planted because they are placed in the world, not rotated into place.

```
python <plugin>/scripts/motion.py build clip.json -o out            # final
python <plugin>/scripts/motion.py build clip.json -o out --stepped  # blocking pass
python <plugin>/scripts/motion.py build hit_1.json hit_2.json hit_3.json -o out   # a combo, one clip per hit
```

It writes `<name>.glb` (skeleton with Unreal mannequin bone names, simple box body), `<name>.gif`, `<name>_sheet.png` (each key pose from the side, front 3/4 and game camera, then a close-up of each hand), and prints measurements and problems. The character is always 180 cm tall; retargeting handles other sizes.

Working examples: eleven [strikes](strikes.md#eleven-strikes-to-start-from) with fists or a one-handed sword, five [kicks](kicks.md#five-kicks-to-start-from), two [combos](strikes.md#combos) with one clip per hit ([fists_1_jab.json](examples/fists_1_jab.json) to `fists_4_low_kick.json`, and [katana_1_down_left.json](examples/katana_1_down_left.json) to `katana_4_straight_down.json`, cuts with two hands), the same hits in one clip for an enemy or a cutscene ([flurry_fists.json](examples/flurry_fists.json), [flurry_katana.json](examples/flurry_katana.json)), [greatsword_heavy.json](examples/greatsword_heavy.json) (two-handed player attack), [ogre_slam.json](examples/ogre_slam.json) (enemy attack with a long warning), and the loops [walk.json](examples/walk.json), [idle.json](examples/idle.json) and [stance.json](examples/stance.json) (a fight stance, made of one pose). Start from the closest one instead of an empty file. Read [strikes.md](strikes.md) before any attack, [kicks.md](kicks.md) before a kick, [weapons.md](weapons.md) before anything with a weapon, and [joints.md](joints.md) before posing arms.

## File

```json
{"name": "jab", "fps": 30, "length": 18, "loop": false,
 "weapon": {"hand": "r", "length": 90, "offhand": 22}, "hands": {"l": "open", "r": "fist"}, "life": "ready",
 "events": {"hit_start": 5, "hit_end": 7, "cancel": 10},
 "keys": [{"frame": 0, "name": "guard", "ease": "smooth", "pose": {"hips": [0, 0, 88]}}]}
```

- `length` is the last frame. A 30-frame clip has frames 0 to 30.
- `weapon` is optional. `length` goes from the fist to the tip: measure it, because the edge, the speed of the tip and what the blade passes through are checked with it. `offhand` locks the other hand to the grip, that many cm below the main hand, so leave it out for one-handed weapons and do not key that hand when it is set. A club or a staff cannot cut: give it `"edge": false`.
- `hands` is optional and is about empty hands: one of the [hand poses](joints.md#fingers) for both, or one for each as above. Left out, hands are fists in an unarmed clip with a `hit_start`, and relaxed otherwise. A hand on a weapon grips it.
- `life` is optional: `ready` is a fighter on guard with a light bounce every second and a deep breath every two, `calm` a person who breathes and shifts their weight, `none` your keys with plain in-betweens. Left out, it is `ready` with a weapon, a `hit_start` or fists, and `calm` otherwise.
- `stance` is optional: the file of the fight stance the game plays in between, as seen from the folder of this clip, such as `"stance": "../stance/clip.json"`. The clip then starts in that pose and comes back to it, and stays as you keyed it around the hit. More in [strikes.md](strikes.md#from-the-stance-and-back).
- `after` is optional and makes this clip the next hit of a combo: the file of the hit before, as seen from the folder of this clip. The clip then starts in the pose that the other one has on its event `next`, and comes home to the guard of the first hit. More in [strikes.md](strikes.md#combos).
- `events` are any names. `hit_start` and `hit_end` are checked against the swing. `next` is the first frame on which the next hit of a combo may take over, `cancel` the first on which anything else may, such as a dodge. In a clip with several hits, call them `hit1_start`, `hit1_end`, `hit2_start` and so on. For a knee strike, `hit_knee_start` and `hit_knee_end`.
- A key lists **only the controls that change there**. Each control has its own timeline, which is how you offset parts: key the hips at frame 10 and the hand at frame 13.
- Two entries may share a frame, when controls need different easing.
- A control you never key stays in a relaxed standing pose. One you stop keying holds its last value.

## Axes

`[forward, right, up]` in cm, as the character sees it at frame 0. So right hand and foot are usually **+right**, left are **-right**. `palm` and `elbow` are the exception: they are seen from the chest, so they turn with it.
Rotations are degrees: `lean` forward, `tilt` to the character's right, `turn` to the character's right. Use negatives for back and left. Missing ones are 0, except the `tilt` of the hips and the chest.

## Controls

| Control | Value | Notes |
|---|---|---|
| `hips` | `[f, r, up]` in the world | Standing about 94, relaxed 90, fighting stance 84-88, deep lunge 70-76. The most important control |
| `hips_rot`, `chest_rot`, `head_rot` | `{lean, tilt, turn}` | Each is measured against the **world**, not its parent. Opposing hips and chest is just opposite `turn` values. **Leave `tilt` out of the hips and the chest** and it follows from the pose: a higher hand lifts its shoulder, a stepping leg lets its hip drop, a kicking leg pulls it up. `"tilt": 0` keeps them level. Chest follows the hips if never keyed; the head looks forward |
| `foot_l`, `foot_r` | `[f, r, up]` in the world | The **ball** of the foot, 14 cm ahead of the ankle. `up: 0` is planted. Repeat the same value at two keys to hold a plant |
| `foot_l_rot`, `foot_r_rot` | `{lean, tilt, turn}` | `lean: 35` lifts the heel and pivots on the toes. A heel also comes up when the leg is too short for the pose. `lean: -20` lifts the toes for a heel strike (raise the ball to 5) |
| `ankle_l`, `ankle_r` | `point`, `flex`, `loose`, or `{bend, side}` | A foot in the air hangs on its shin instead of staying flat to the floor. **Key it whenever a foot goes higher than a step**: in a kick, a jump, a run ([how](kicks.md#the-foot-in-the-air)). It does nothing on the floor |
| `hand_l`, `hand_r` | `[f, r, up]` from the **middle of the shoulder line** | Travels with the body, but a key **does not turn with the chest**: when the chest turns, move the hand too ([how](joints.md#empty-hand-poses)). From one key to the next it does swing round with the chest. Arms reach 54 from the shoulder, which is 18 to the side, and the shoulder adds up to 8 forward or up. With a square chest, hanging is `[4, 26, -52]`, guard `[22, 18, 5]`, overhead `[5, 14, 35]`. Never keyed, it hangs from its shoulder |
| `palm_l`, `palm_r` | `in`, `out`, `down`, `up`, `back`, `forward`, or a direction | Which way the palm faces, from the chest. **Key it on every empty hand that matters.** `in` is towards the other hand, `back` towards yourself |
| `blade_l`, `blade_r` | direction `[f, r, up]` | Where a held weapon points. Any length. `[1, 0, 0]` is a thrust. Like the hand, it does not turn with the chest. It decides the forearm and the wrist of that hand. Which way the edge faces is worked out: round a hit it leads the cut ([how](weapons.md)) |
| `fingers_l`, `fingers_r` | a [hand pose](joints.md#fingers), or a number from `0` (flat) to `1` (fist) | Key it where a hand opens or closes. Never keyed, the hand keeps the pose from `hands` |
| `wrist_l`, `wrist_r` | `{bend, side}` | An accent on an empty hand, in degrees: `bend` to the palm, `side` to the thumb |
| `elbow_l`, `elbow_r` | direction the elbow points, from the chest | Automatic. Key it for a technique, such as a hook with the elbow at fist height |
| `root` | `[f, r]` in the world | The capsule. Key it to travel with the hips when the move uses root motion. **It waits for the first 2 frames and is on its last place 8 frames before the end:** feet that stand slide with it while the game blends |
| `root_turn` | degrees | For turns in place |

A palm, an elbow or an ankle is automatic until its first key (in a loop, that key counts from the start). Write `null` to make it automatic again.

Set `"hands_space": "world"` on the clip when hands hold something fixed, such as a ledge or ladder.

## Easing (how the motion leaves a key)

| Value | Use |
|---|---|
| `smooth` | Default. Flows through keys without stopping at them |
| `accelerate` | Into a strike or a landing: starts slow, arrives fast |
| `settle` | Out of a strike: starts fast, dies away. From a resting pose it pops, so use `smooth` there |
| `linear` | Steady travel, such as the root in a loop |
| `hold` | Stays, then jumps on the next key |

## What the body does by itself

Your keys say where the body is at the important moments. In between, the script adds what a real body does anyway. Knowing the list saves you from keying it twice.

- **It tips over.** Shoulders and hips are never level for long, see `tilt` above.
- **Hands and weapons swing round with the chest**, on a curve, instead of cutting across in a straight line.
- **Its parts do not arrive together.** At a key that poses the whole body, the hips come about a frame early, the head and the hands a little late. Around a hit nothing is moved, because there they should land together.
- **It runs on.** A movement goes slightly past its key before it turns round, and slightly past the last pose before it settles. The second one needs a last stretch that is `smooth` and at least a third of a second long.
- **It never freezes.** A held pose breathes, and bounces or shifts its weight a little, as calm or as ready as `life` says.
- **In a loop, the upper body trails the legs** by one or two frames.
- **Fists clench for the hit** and loosen after it. The fingers of an open hand trail behind.
- **A blade turns its edge into the cut** round each hit, as far as the wrist can.
- **Elbows make room.** A forearm that would go through the belly goes round it, if the hand can stay where you put it. With both hands on one handle the forearms also go round each other.

The first and the last frame stay exactly your keys, so clips still join. All of it is small. A big overshoot, a clear delay or a real change of weight is yours to key. `"life": "none"` keeps only the swing with the chest and the clenching fists, and `--stepped` switches the whole list off.

## Habits that make it look right

1. Write feet and hips first. If the weight is wrong, no arm pose will save it.
2. In a strike the parts start one after another and arrive together: the hips are already moving forward while the hand still loads, and hips, chest and hand all get there on the hit. At big changes of direction elsewhere, key the hips first, the chest 1-2 frames later, the head and the free hand last. Parts that all stop on one frame look like a robot.
3. Put the whole body behind a strike, even a light one: a step or a push of the hips, a chest that turns 100 degrees or more from the load to the hit, a free hand that pulls back. A clip can be free of errors and still be an arm moving on a statue. [strikes.md](strikes.md) has the poses and the numbers.
4. Give a swing a key in the middle to choose its path. Across more than about 120 degrees it needs one. Between any two big poses, a key where the parts are not equally far looks better than none: hips nearly there, chest half way, hand only just leaving.
5. Aim the palms: a different side of the hand in the guard, the load and the contact. Then the forearm turns the way a real one does.
6. Put a small overshoot key after the contact, then a key drifting back 1-3 cm over the next 6-10 frames. That is the moving hold.
7. For a stepping foot: lift key (up 6-10), then the plant key. Hips move over the planted foot, not with the flying one.
8. For a loop, the last key equals the first, plus the distance travelled for `hips`, `feet` and `root`. Plants that cross the seam must match on both sides: if a foot is planted at 117 at the end of a 150 cm cycle, it starts at -33.

## Reading the result

- Fix everything under PROBLEMS, or say why it is intended.
- `the hit: hand_r 23 m/s, the shoulder behind it 11 m/s, elbow 9 deg from straight, hips 25 ms ahead of the hand` compares a strike with captured ones, whose ranges follow in brackets. Lower than those looks soft. A kick gets a line of its own, starting with `foot_r`.
- `the hit: weapon tip 61 m/s, edge 3 deg off the way it cuts` is about a held weapon. Up to 20 degrees is a clean cut.
- `shoulder line tips 21 deg up and down, hip line 10` says how far they see-saw. A body that turns with level shoulders looks like a turret.
- Numbers cannot see a dull pose. **Open the sheet** and ask: could I name this action from the outline alone, in the game camera row? Is the contact pose the strongest one?
- The game camera row looks from behind, which is how players see their own character. **Judge an enemy in the front 3/4 row**, because the player faces it.
- The red line is the path of the weapon tip, of the faster hand, or of the foot that kicks. Look for a clean curve.
- **Look at the two hand rows.** The inside of the hand and fingers is light, the back dark, the thumb yellow, and the white stripe is the thumb side of the forearm. [What to ask](joints.md#look-at-the-hands).
- `wrist_r: -13..9 deg to the palm, 8..12 to the thumb; forearm turns 54; ... shoulder moves 19` describes one arm over the whole clip. A minus is the other way: to the back of the hand, or to the little finger. On the striking arm the forearm should turn 40 or more and the wrist should bend through 10 or more.

**A combo** gets a report of its own after the clips, `=== the combo: a -> b -> c`. It says when each hit lands, from when a click takes over, and how fast the hits follow each other. Its problems are about the way from one hit to the next ([what to do](strikes.md#messages)), and its two films show quick clicks and late ones.

**A clip from elsewhere** goes through the same checks: `motion.py check clip.glb -o out`, with `--loop` for a cycle. It cannot say where it hits or what it holds, so tell the script: `--hits 9,24-27` (one frame, or the first and last of a window) and `--weapon r:90` (hand and cm, `r:110:both` for two hands on it). A combo of several files: `motion.py check a.glb b.glb c.glb --hits 5-8,5-8,6-9 --next 12,12`, with one entry in `--hits` for each file and one in `--next` for each but the last.

Limits: one humanoid, no face, cloth or second character.
