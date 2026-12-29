---
name: game-anim
description: Create, plan, improve or audit a character animation for this Unreal Engine project. Use for any request about an attack, combo, dodge, jump, walk, run, idle, hit reaction, death or enemy move.
---

# Game animation

You build animations by writing key poses in a JSON file. The script `motion.py` in this folder turns the file into a `.glb` and measures it. Then `to_unreal.py` puts the `.glb` on the user's character in Unreal.

## Rules

1. Do one step at a time. Wait for each result before the next step.
2. Use only tools that exist. Find them with `list_toolsets`, then read their arguments with `describe_tools`. Never guess a tool name.
3. Say a step worked only after you have read the result back.
4. If the same step fails twice, stop. Tell the user the exact error and what you tried. One answer is not an error: `the Unreal Editor is running a slow task`. Send the same call again a little later.
5. Never overwrite or delete the user's assets. Put new ones in `/Game/Anim/Proto`.

## Choose the job

| The user wants | Do |
|---|---|
| An animation made | CREATE |
| To be asked questions, or has only a vague idea | GUIDE, then CREATE |
| A better prompt | PROMPT |
| A check or critique | AUDIT |

## CREATE

**Step 1. Write the plan.** Fill in every line and show it to the user:

```
Feel: the player should feel ___, because the body ___
Used by: player or enemy
Frames at 30 fps: wind-up __, strike __, recovery __, total __
Force order: foot, hips, chest, arm, weapon
Cancel from frame: __
I assumed: ___
```

One clip has one action. If the user asked for two actions, plan two clips and build the first.

**A combo is one clip per hit.** The player may stop after any hit, so every hit needs its own way back to the guard. Plan all clips and build all of them, see COMBO. Make one clip with several hits only for an enemy, a finisher or a cutscene.

Frame budget:

| Move | Wind-up | Strike | Recovery |
|---|---|---|---|
| Player light attack | 3-7 | 2-3 | 10-16 |
| Player heavy attack | 12-20 | 3-5 | 20-30 |
| Normal enemy attack | 15-25 | 3-5 | 15-30 |
| Boss attack | 25-45 | 3-6 | 30-60 |
| Walk loop, two steps | 30-40 total, 150 cm/s | | |
| Run loop, two steps | 16-20 total, 400 cm/s | | |

What feel words mean:

| Word | Change |
|---|---|
| heavy | Longer wind-up and slow settle. Hips drop 8-15 cm. Keep the last 3-5 frames before the hit as fast as they are |
| fast, light | Short wind-up. Hips drop under 5 cm. Short recovery |
| snappy | 3 frames from wind-up to hit. Hold the hit pose 2 frames |
| smooth | Hips, chest and hand offset by 2-4 frames. No holds |
| scary | Long still hold before the strike, then very fast |
| tired | Chest lean 10-20. Slow rise, fast drop |

**Step 2. Copy the closest example** from the `examples` folder to a new file, then change its numbers. Do not write the file from nothing.
- `jab.json`, `cross_punch.json`, `lead_hook.json`, `rear_hook.json`, `uppercut.json`, `body_shot.json`, `overhand.json`: punches. Use `cross_punch.json` for anything else with empty hands
- `front_kick.json`, `low_kick.json`, `roundhouse.json`, `side_kick.json`, `spin_kick.json`: kicks with the right leg
- `fists_1_jab.json`, `fists_2_cross.json`, `fists_3_hook.json`, `fists_4_low_kick.json`: a combo for the player, one clip per hit
- `shove.json`: push with both hands
- `slash.json`, `backhand.json`, `thrust.json`: one-handed sword, cut from the right, cut from the left, stab
- `greatsword_heavy.json`: heavy attack with a two-handed weapon
- `katana_1_down_left.json`, `katana_2_rising_right.json`, `katana_3_level_left.json`, `katana_4_straight_down.json`: a combo for the player with a sword in two hands, one clip per cut
- `flurry_fists.json`, `flurry_katana.json`: the same hits in one clip, for an enemy or a cutscene
- `ogre_slam.json`: enemy attack with a long warning
- `walk.json`, `idle.json`: loops
- `stance.json`: fight stance, a loop made of one pose. Change the pose and keep `"life": "ready"`, which adds the bounce and the breathing. To make a strike start and end in it, put both files in one folder and add `"stance": "stance.json"` to the strike, next to `"name"`

Positions are `[forward, right, up]` in cm. Left side is negative right.

| Control | Meaning | Normal values |
|---|---|---|
| `hips` | Hip position in the world | up: standing 90, fighting 86, deep lunge 72 |
| `hips_rot`, `chest_rot`, `head_rot` | `lean` forward, `tilt` right, `turn` right, in degrees. Leave `tilt` out: the script works it out | turn of the hips -40 to 50, of the chest -80 to 90 |
| `foot_l`, `foot_r` | Ball of the foot in the world. Up 0 is on the ground | Same numbers at two keys means it stays planted |
| `foot_l_rot`, `foot_r_rot` | `lean` 35 lifts the heel. In a kick, `turn` of the standing foot follows the hips | |
| `ankle_l`, `ankle_r` | How a foot hangs in the air | `"point"` (toes away: round kick), `"flex"` (toes up: push or side kick), `"loose"` (on the way up and down). Key it from the frame the foot leaves the floor. It does nothing on the floor |
| `hand_l`, `hand_r` | Hand, measured from the middle of the shoulders | guard `[22, 18, 5]`, overhead `[5, 14, 35]`, hanging `[4, 26, -52]`. A straight punch lands at `[70, 10, 6]` |
| `palm_l`, `palm_r` | Where the palm of an empty hand faces | `"in"` (to the other hand), `"down"`, `"up"`, `"back"` (to yourself), `"forward"`, `"out"` |
| `fingers_l`, `fingers_r` | What the fingers of an empty hand do | `"fist"`, `"relaxed"`, `"open"`, `"flat"`, `"spread"` (a push), `"claw"`, `"point"`, `"grip"`. Key it where the hand opens or closes |
| `blade_r` | Direction the weapon points. It does not turn with the chest. The edge turns into the cut by itself | `[1, 0, 0]` is forward |
| `wrist_r` | Bends an empty hand a little: `{"bend": 10}` to the palm, `-10` to the back | -10 to 15 |
| `elbow_r` | Direction the elbow points | Leave it out. For a hook use `[-0.3, 1, 0.1]`, then `null` at the next key |
| `root` | Ground position of the character | Moves with the hips. It waits for the first 2 frames, and reaches its last place 8 frames before the end |

- **An attack uses the whole body.** Keep the foot, hip and chest keys from the example and scale them down for a light move. Do not delete them.
- **Do not change the 3 frames before the hit.** The strike examples have a key named `load`, then `fire` one frame before the hit, then `hit`. In `fire` the hips are already moving and the hand is still back. That gives the hit its power. In a kick it is 2 frames, from the key `fold` to `hit`: the knee is up and the foot is still back. For a longer wind-up, add the same number to every frame from 3 on, to `length` and to the events.
- **Hands do not turn with the chest.** When the chest turns, move the guard hand too. For a chest turned 40 to the right, guard is right `[6, 28, 7]` and left `[37, -13, 5]`.
- **Turn the palms, or the arms look stiff.** Give an empty hand a different palm in the guard and at the hit:

| Pose | Right palm | Left palm |
|---|---|---|
| Guard | `"in"` | `"in"` |
| Straight punch, at the hit | `[0, -0.4, -1]` | `[0, 0.4, -1]` |
| Hook, at the hit | `"in"`, with `elbow_r` `[-0.3, 1, 0.1]` | `"in"`, with `elbow_l` `[-0.3, -1, 0.1]` |
| Uppercut, at the hit | `"back"` | `"back"` |
| Block with an open hand | `"forward"` | `"forward"` |

- A key lists only what changes at that frame.
- **A blade trails the hand.** One frame before the hit it still points to the side the cut comes from. At the hit it is still 15 to 30 degrees behind, and it passes the hand after that. If it already points at the target when it lands, the flat side slaps.
- `weapon.length` is the distance from the fist to the tip in cm. Use the real one, because the edge and the tip are measured with it. For a club or a staff add `"edge": false`.
- `weapon.offhand` locks the second hand to the handle. Keep it for a two-handed weapon. **Remove it for a one-handed weapon**, then pose the free hand yourself.
- `ease` is `smooth`, `accelerate` (into a hit), `settle` (after a hit), `linear` or `hold`. It sets how the body moves from this key to the next. `settle` starts at full speed, so use it only on the hit key.
- `events` holds `hit_start`, `hit_end` and `cancel`. For several hits in one clip: `hit1_start`, `hit1_end`, `hit2_start`, `hit2_end`. The hit window is 2 frames or longer. `cancel` comes after `hit_end`. A hit of a combo has `next` as well, see COMBO.
- For a loop, the last key is the first key plus the distance travelled.

**Step 3. Build it.** Run in a terminal, from this folder:

```
python motion.py build clip.json -o out
```

It needs Python with numpy and Pillow. If you have no terminal tool, give the user the file and this command, and ask for the text it prints.

**Step 4. Fix it.** Read the list under PROBLEMS. Fix one problem at a time, then build again. Stop when the list says "none found".

| Message | Fix |
|---|---|
| OUT OF REACH | Move that hand closer, or the hips forward |
| FOOT SLIDE | Use the same foot numbers at both keys, or lift the foot (up 8) between them |
| SOFT HIT | If it names a number of cm, move the hand or foot that far out. Then compare your keys before the hit with the example, and copy back the numbers and the frames that differ |
| ARM LEADS THE BODY | Move the hips key of the load 2 frames earlier |
| EVERYTHING AT ONCE | The same |
| LEVEL SHOULDERS | Take `tilt` out of every `chest_rot` |
| ARM ONLY | Change each thing it names: turn the chest, move the hips, pull back the free hand, set one foot ahead |
| LEG ONLY | Change each thing it names: turn the hips and the standing foot, lean the chest, swing the arms |
| KNEE TWIST | Give the standing foot the same change of `turn` as the hips, in `foot_l_rot` or `foot_r_rot` |
| KNEE FOLDS TOO FAR | Move that foot away from its hip by the cm it names |
| KNEE JUMPS | Add a key at the frame it names. Give that foot an `up` that is 50 lower than the `up` of the hips |
| OFF BALANCE | Move the hips over the standing foot at the hit |
| BROKEN ANKLE | Add `ankle_r` (or `ankle_l`) at the keys where that foot is in the air |
| HIT WINDOW MISSES THE SWING | Move `hit_start` and `hit_end` so the fastest hand frame is between them |
| HIT WINDOW TOO SHORT | Make `hit_end` at least 2 frames after `hit_start` |
| CANCEL BEFORE THE HIT | Move `cancel` to a frame after `hit_end` |
| ENDS HALFWAY | Add a last key 15 frames after the hit or later, with all the numbers of the guard plus the distance travelled. In a combo, remove the last key: it is worked out |
| NEXT BEFORE THE HIT | Set `next` to the frame of the hit plus 6 |
| TOO CLOSE | Move that hand 15 cm or more from its shoulder. The shoulders are at `[0, 18, 0]` right and `[0, -18, 0]` left |
| BLADE OUT OF REACH | Move that hand further forward and lower, or turn `blade_r` less at that frame |
| FLAT BLADE | Copy `hand_r` and `blade_r` from a cut in the same direction in `slash.json`, `backhand.json` or one of the four `katana_` files: at the key before the hit and at the hit. For a club add `"edge": false` to `weapon` |
| THROUGH THE BODY | An arm: move that hand 5 cm further forward at those frames. With two hands on the handle, move `hand_r`. One arm in the other after a cut to the left: add `"elbow_l": [0.3, -0.7, -0.7]` at the finish of that cut and `"elbow_l": null` after the next hit. The weapon: turn `blade_r` away from the body at that frame |
| TIP JUMPS | Look at the key at that frame. Give `blade_r` a direction halfway between the keys around it, or remove it there |
| HAND OFF THE HANDLE | Move `hand_r` closer to the body, so that the other hand can reach the handle |
| PALM OUT OF REACH | Choose another palm from the table above |
| BROKEN WRIST | Make the numbers in `wrist_r` or `wrist_l` smaller. If there are none, move that hand |
| SPINNING HAND | Put more frames between the two palm keys around that frame |
| WELDED WRIST | Give that hand a different palm at two keys |
| ELBOW FLIPS | Move that hand 15 cm or more from its shoulder at that frame |
| ELBOW STICKS OUT | Move that hand 40 cm or more from its own shoulder at those frames |
| ROBOT STOPS | At the listed frames, move the hips key 2 frames earlier and the free hand and head keys 2 frames later. Lower the hips 2-3 cm there |
| POP | Fix TOO CLOSE first. Then look at the key before that frame: if it says `accelerate` and nothing is hit there, change it to `settle`. If the key at that frame says `settle` and is not the hit, change it to `smooth`. If it stays, add a key for that body part halfway between the keys around that frame |
| THROUGH THE FLOOR | A foot: set its up value to 0 or more. The weapon: raise `hand_r` 10 cm at that frame |
| OVER-TWIST | Turn the hips the same way as the chest, at least a third as far |
| NEEDS A BREAKDOWN | Add a hand key between the two frames |
| LOOP POPS | Make the last key equal the first plus the travel |
| ROOT LEFT BEHIND | Add `root` keys that follow the hips |
| ROOT DRAGS THE FEET | Add a `root` key on the frame it names. If it says *last place*, copy the numbers of the last `root` key, otherwise those of the first |

Then ask the user to open the `.gif` in `out` and say if it looks right.

**COMBO.** Copy the four `fists_` or the four `katana_` files into one folder and change them there. Remove a hit from the end if the user wants fewer. Three words tie the hits together:
- `"next": 12` in `events`: the first frame on which the next click may start the next hit. It is the frame of the hit plus 5 to 7. At this frame the hand that hit is nearly home, and both feet and `root` are on their last places.
- `"after": "fists_1_jab.json"` next to `"name"`: the file of the hit before. Every hit has it except the first.
- `"stance"`, if you use one: only in the first hit.

The first pose of a file with `after` is worked out, so frame 0 may be missing. Its `root` starts at `[0, 0]` again.

**Other hits:** copy single strikes instead. Change nothing in them, only add these words. Take one from group 1, then one from group 2, then one from group 1 again. The number is its `next`, and the last hit has none:

- Group 1: `jab.json` 13, `lead_hook.json` 17
- Group 2: `cross_punch.json` 13, `uppercut.json` 14, `body_shot.json` 14, `overhand.json` 15, `rear_hook.json` 16, `shove.json` 19, `front_kick.json` 21, `low_kick.json` 22, `roundhouse.json` 24, `side_kick.json` 26, `spin_kick.json` 29
- With a one-handed sword, group 1 is `backhand.json` 15, and group 2 is `slash.json` 13 and `thrust.json` 12

Build all files in one command:

```
python motion.py build fists_1_jab.json fists_2_cross.json fists_3_hook.json fists_4_low_kick.json -o out
```

Fix the problems of each file first. Then fix the ones under `=== the combo`:

| Message | Fix |
|---|---|
| JUMPS INTO THE NEXT | Add `after` to that file |
| STILL OUT | Make `next` of the hit before 2 frames later |
| LANDS TOO SOON | Add 2 to every frame of that file from 3 on, to `length` and to the events |
| BETWEEN TWO HITS | Read which part it names. In the hit before, move that part closer to its guard numbers at the frame of `next` |

Two previews show the whole combo: `quick_clicks` and `late_clicks`. Ask the user to look at both.

**Step 5. Put it on the character.** You need the path of the character's skeletal mesh, such as `/Game/Characters/Hero/SKM_Hero`. Ask for it if you do not know it. Then use the `execute_python` tool. Change the four paths:

```python
import sys
sys.path.append("C:/PROJECT/Skills/game-anim")
import to_unreal
to_unreal.report(["C:/PROJECT/Skills/game-anim/out/NAME.glb", "--mesh", "/Game/PATH/SKM_HERO", "--to", "/Game/Anim/Proto"])
```

Read the answer:

| The answer says | Do |
|---|---|
| `WROTE` and `read back` | It worked, root motion included. Go to step 6 |
| `NOT DONE` and `has no bone` | Do step 5b |
| `NOT DONE` and something else | Do what it says, then run it once more |

**Step 5b. Only for a character with other bones.** Find the tool named `ImportFile` in the skeletal mesh toolset. Read its arguments, then call it with the full path of the `.glb`, folder `/Game/Anim/Proto`, and replace set to false. Then tell the user: "Right-click the new sequence, choose Retarget Animations, pick your character, and send me the path of the result." Wait for that path. Use it in step 6, and tick Enable Root Motion with this:

```python
import unreal
seq = unreal.load_asset("/Game/PATH/NAME")
unreal.AnimationLibrary.set_root_motion_enabled(seq, True)
unreal.EditorAssetLibrary.save_loaded_asset(seq)
```

**Step 6. Add the hit window.** Only for an attack. The window is a Blueprint of the user, made from Anim Notify State. Ask for its path. Skip this step if there is none. Change the names and the numbers:

```python
import unreal
lib = unreal.AnimationLibrary
seq = unreal.load_asset("/Game/Anim/Proto/NAME")
window = unreal.load_class(None, "/Game/PATH/ANS_HitWindow.ANS_HitWindow_C")
lib.add_animation_notify_track(seq, "HitWindow")
lib.add_animation_notify_state_event(seq, "HitWindow", 7 / 30, 3 / 30, window)
unreal.EditorAssetLibrary.save_loaded_asset(seq)
[[lib.get_anim_notify_event_trigger_time(e), lib.get_anim_notify_event_duration(e)] for e in lib.get_animation_notify_events(seq)]
```

`7 / 30` is `hit_start` / 30. `3 / 30` is (`hit_end` - `hit_start`) / 30. For a combo, do this for every hit, and tell the user the time of each `next` (`next` / 30): from then on a click may start the next hit. The last line is what you get back: one pair of these two numbers. Run it only once, because a second run adds a second window.

**Step 7. Report.** List: the files made, the frames of each phase, the event times, what you assumed, and what you did not check.

## GUIDE

Ask these in order, one message at a time, with your suggestion first. Skip any the user already answered. "You decide" is a good answer.

1. What should the player feel when this happens? Who does it, and with what weapon?
2. Is it the player's move or an enemy's? Can it be interrupted?
3. Where does the power come from: a step, a twist, a jump, or only the arms? How does it end?

Then show the plan from CREATE step 1 and ask: "Is this the move, or what should change?" Build only after they agree.

## PROMPT

1. Find the main action. Split several actions into several prompts.
2. Replace each feel word with what the body does.
3. Say the start pose, the action with its direction, and the end pose.
4. Say what should be there, not what should not.

Answer with: the new prompt in a code block, then two lines on what you changed. For text-to-motion tools, start with "A person", stay under 60 words, and leave out cameras, clothes and frame numbers.

## AUDIT

1. Get a `.glb`. In Unreal: right-click the sequence, Asset Actions, Export.
2. Run `python motion.py check FILE.glb -o out` (add `--loop` for a loop).
3. Compare its numbers with the frame budget for that kind of move.
4. Report up to five problems, worst first, in this form:

```
1. PROBLEM (frames): what is wrong
   Why it matters: ...
   Fix: exact change in frames, cm or degrees
```

Use only numbers the script printed. Say what you could not check.
