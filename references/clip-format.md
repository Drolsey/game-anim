# Clip format for motion.py

You pose the way an animator does: put the hips, feet, hands and head where they should be, and the script works out the knees, elbows and joint rotations. Planted feet stay planted because they are placed in the world, not rotated into place.

```
python <plugin>/scripts/motion.py build clip.json -o out            # final
python <plugin>/scripts/motion.py build clip.json -o out --stepped  # blocking pass
```

It writes `<name>.glb` (skeleton with Unreal mannequin bone names, simple box body), `<name>.gif`, `<name>_sheet.png` (each key pose from the side, front 3/4 and game camera), and prints measurements and problems. The character is always 180 cm tall; retargeting handles other sizes.

Working examples: [greatsword_heavy.json](examples/greatsword_heavy.json) (player attack with a step), [ogre_slam.json](examples/ogre_slam.json) (enemy attack with a long warning) and [walk.json](examples/walk.json) (loop). Read the closer one before writing a clip.

## File

```json
{"name": "jab", "fps": 30, "length": 18, "loop": false,
 "weapon": {"hand": "r", "length": 90, "offhand": 22},
 "events": {"hit_start": 5, "hit_end": 7, "cancel": 10},
 "keys": [{"frame": 0, "name": "guard", "ease": "smooth", "pose": {"hips": [0, 0, 88]}}]}
```

- `length` is the last frame. A 30-frame clip has frames 0 to 30.
- `weapon` is optional. `length` is only drawn in the preview. `offhand` locks the other hand to the grip, that many cm below the main hand, so leave it out for one-handed weapons and do not key that hand when it is set.
- `events` are any names. `hit_start` and `hit_end` are checked against the swing.
- A key lists **only the controls that change there**. Each control has its own timeline, which is how you offset parts: key the hips at frame 10 and the hand at frame 13.
- Two entries may share a frame, when controls need different easing.
- A control you never key stays in a relaxed standing pose. One you stop keying holds its last value.

## Axes

`[forward, right, up]` in cm, as the character sees it at frame 0. So right hand and foot are usually **+right**, left are **-right**.
Rotations are degrees: `lean` forward, `tilt` to the character's right, `turn` to the character's right. Use negatives for back and left. Missing ones are 0.

## Controls

| Control | Value | Notes |
|---|---|---|
| `hips` | `[f, r, up]` in the world | Standing about 94, relaxed 90, fighting stance 84-88, deep lunge 70-76. The most important control |
| `hips_rot`, `chest_rot`, `head_rot` | `{lean, tilt, turn}` | Each is measured against the **world**, not its parent. Opposing hips and chest is just opposite `turn` values. Chest follows the hips if never keyed; the head looks forward |
| `foot_l`, `foot_r` | `[f, r, up]` in the world | The **ball** of the foot, 14 cm ahead of the ankle. `up: 0` is planted. Repeat the same value at two keys to hold a plant |
| `foot_l_rot`, `foot_r_rot` | `{lean, tilt, turn}` | `lean: 35` lifts the heel and pivots on the toes. `lean: -20` lifts the toes for a heel strike (raise the ball to 5) |
| `hand_l`, `hand_r` | `[f, r, up]` from the **middle of the shoulder line** | Travels with the body but does not turn with it. Arms reach 54 from the shoulder, which is 18 to the side. Hanging is about `[4, 26, -52]`, guard `[28, 14, -15]`, overhead `[5, 14, 35]` |
| `blade_l`, `blade_r` | direction `[f, r, up]` | Where a held weapon points. Any length. `[1, 0, 0]` is a thrust |
| `elbow_l`, `elbow_r` | direction the elbow points | Automatic. Key it only if an elbow looks wrong |
| `root` | `[f, r]` in the world | The capsule. Key it to travel with the hips when the move uses root motion |
| `root_turn` | degrees | For turns in place |

Set `"hands_space": "world"` on the clip when hands hold something fixed, such as a ledge or ladder.

## Easing (how the motion leaves a key)

| Value | Use |
|---|---|
| `smooth` | Default. Flows through keys, never overshoots them |
| `accelerate` | Into a strike or a landing: starts slow, arrives fast |
| `settle` | Out of a strike: starts fast, dies away. From a resting pose it pops, so use `smooth` there |
| `linear` | Steady travel, such as the root in a loop |
| `hold` | Stays, then jumps on the next key |

## Habits that make it look right

1. Write feet and hips first. If the weight is wrong, no arm pose will save it.
2. For an attack, key the hips arriving 2-3 frames before the hands, while the hands are still back.
3. Put the whole body behind a strike, even a light one: one foot ahead, chest turning 25 degrees or more, the free hand pulling back. A clip can be free of errors and still be an arm moving on a statue.
4. Give a swing a key in the middle to choose its path. Across more than about 120 degrees it needs one.
5. Put a small overshoot key after the contact, then a key drifting back 1-3 cm over the next 6-10 frames. That is the moving hold.
6. For a stepping foot: lift key (up 6-10), then the plant key. Hips move over the planted foot, not with the flying one.
7. For a loop, the last key equals the first, plus the distance travelled for `hips`, `feet` and `root`. Plants that cross the seam must match on both sides: if a foot is planted at 117 at the end of a 150 cm cycle, it starts at -33.

## Reading the result

- Fix everything under PROBLEMS, or say why it is intended.
- `peak speed order` should run hips, chest, hand for a powerful strike.
- Numbers cannot see a dull pose. **Open the sheet** and ask: could I name this action from the outline alone, in the game camera row? Is the contact pose the strongest one?
- The game camera row looks from behind, which is how players see their own character. **Judge an enemy in the front 3/4 row**, because the player faces it.
- The red line is the path of the weapon tip (or right hand). Look for a clean curve.

Limits: one humanoid, no fingers, face, cloth or second character.
