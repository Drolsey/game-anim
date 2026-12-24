# How to make a hit land

Read this page before any attack, and also [kicks.md](kicks.md) before a kick or [weapons.md](weapons.md) before anything with a weapon. A hit looks soft when the arm does it alone, when it opens at an even pace, or when it stops short of the target. Contents: [What a hard hit measures](#what-a-hard-hit-measures) · [The five poses](#the-five-poses) · [The step](#the-step) · [Eleven strikes](#eleven-strikes-to-start-from) · [Combos](#combos) · [Weapons and heavy hits](#weapons-and-heavy-hits) · [What the game adds](#what-the-game-adds) · [Messages](#messages)

## What a hard hit measures

From 19 motion-captured strikes made for games: jabs, crosses, hooks, uppercuts, back fists and wide swings. The checker complains past the last column. For the chest, the hips and the free hand it takes two at once.

| | Middle half of the 19 | Too weak |
|---|---|---|
| Top speed of the hand, seen from the hips | 17-24 m/s | under 13 |
| Top speed of the shoulder behind it | 10-12 m/s | under 5.5 |
| Elbow at full reach, away from straight | straight punch 9-21 degrees, hook or swing 14-42 | over 50 |
| Chest turn from the load to the hit | 105-165 degrees | under 45 |
| Hips turn from the load to the hit | 60-85 degrees | |
| Hips travel in the last half second | 60-80 cm with a step, 15-20 in place | under 14 |
| Free hand, going the other way | 55-95 cm | under 30 |
| Shoulder line, tipping up and down | 24-45 degrees | under 6 |
| Hip line, tipping up and down | 8-18 degrees | |
| From the load to the hit | 100 ms, which is 3 frames at 30 fps | |
| Hips ahead of the hand, when each is half way | 20-35 ms, about 1 frame | under 5 or over 75 |
| Fist back from the target, 4 frames later | 42-57 cm | |

These are game speeds. In a lab, the fastest punch of amateur boxers averaged [12 m/s](https://ideas.repec.org/a/taf/rpanxx/v18y2018i5p835-854.html), about half as fast.

**The parts start one after another and arrive together.** The hips set off about 5 frames before the hit. Hips and chest turn in the last 3, and the arm opens in the last 2. Then everything gets there on the same frame. Hips that arrive early and wait leave the arm to hit alone, and that is what makes a big move look weak.

## The five poses

Frames are at 30 fps, as in the examples below.

| Pose | Frame | What has to be true |
|---|---|---|
| Guard | 0 | Knees bent, feet about 70 cm apart |
| **Load** | 5, three before the hit | Wound up, hand as far back as it goes, and **the hips are already moving forward**. This key leaves with `accelerate` |
| **Fire** | 7, one before the hit | The hips have turned three quarters of the way and the chest half, but **the hand is still back at its own shoulder**. Leave this pose out and the arm drifts forward evenly, so nothing snaps |
| **Hit** | 8 | It all arrives: the front foot lands, the chest is past square, the arm is long, the back heel is up, the free hand is home |
| Follow | 10 | The hips go on 5 cm and the hand 1-3. Then the fist snaps back, half way home by frame 12. A hook or a cut swings on past the target instead |

- **Reach through the target.** Key the hand 1-3 cm further than the arm can go: the elbow ends 9 degrees from straight and nothing is reported. Only 4 cm nearer, it is still bent 29.
- **Lean in.** Real chests lean 40-55 degrees on a straight punch and about 30 on a hook. An upright one looks polite.
- **Tip the shoulders.** The striking shoulder rises a little in the load, is lower than the other at the hit, and drops further just after it. Leave `tilt` out of `chest_rot` and it follows from the hands. Give it when you want more.
- **Drop to load, then push up into the hit.** The hips rise 6-16 cm in a jab, a hook or an uppercut. In a body shot, a thrust or a cut they stay down or sink.
- **Keep the free hand away from its shoulder**, 40 cm or more, or tucked at the chin with the elbow down. In between, the elbow sticks out like a wing.
- **Close the hand on the target.** Fists clench for the hit by themselves. For a grab, a slap or a palm strike, key `fingers_l` or `fingers_r` ([hand poses](joints.md#fingers)).
- For a light move, make the load and the step smaller. Keep the three frames, the turn and the reach.

## The step

Every strike below stands on the same step, give or take a few cm, so you can swap one for another. Forward, in cm:

| Frame | 0 | 5 | 7 | 8 | 10 | 12 | 28 |
|---|---|---|---|---|---|---|---|
| Hips | 0 | 8 | 28 | 44 | 50 | 50 | 46 |
| Front foot | 40, leaves at 3 | | 80, up 4, toes up 14 | 86, flat | 86 | 86 | 86 |
| Back foot | -34 | heel up 20 | -30, up 3, heel 48 | -14, up 5, heel 56 | 0, up 4, heel 44 | 12, down, heel 26 | 12 |
| `root` | 0, to frame 2 | | | | 44 | | 46, from frame 17 |

**In place:** take out every foot and `root` key after frame 0. Move the hips to -2, 8, 14, 17, 15 and back to 0 on those frames, and let the back foot pivot on its toes (heel up 20, 44, 54, 50, 34, then 12). A jab, a cross and a body shot need nothing else. In the others, clear what the checker reports. The hips often want to be a few cm lower.

End on the first pose, with one travel added to the hips, both feet and `root`. Then any strike with the same guard can follow any other. `root` waits for the first 2 frames and is on its last place 8 frames before the end, because feet that stand slide with it while the game blends.

## From the stance and back

While nobody attacks, the game plays a fight stance such as [stance.json](examples/stance.json). It is rarely the guard of the strike: the feet stand closer together, or the hands are higher. Then the feet slide while the game blends from one to the other. So name the stance in the clip:

```json
{"name": "jab", "stance": "../stance/clip.json", "...": "everything else as before"}
```

The strike now starts in exactly that pose and comes back to it. Change the stance later, build again, and every strike follows. This works for kicks, combos and weapons too.

- **The hit stays as it is,** and so does the load. The front foot still lands where you put it. From a shorter stance it steps further, and the body ends up further on: with this stance the jab travels 62 cm instead of 46.
- **Does your game have its own stance? Then make the stance file match it, the feet first.** Every centimetre between the feet of the two is a centimetre of slide in each blend. The numbers in a clip are centimetres on the skeleton of this set, whose legs are 87 cm long from hip to ankle. Measure the same legs on your character in Unreal, and scale what you measure there by 87 / that length. For the UEFN mannequin that is times 1.07.
- The stance needs the same foot in front, and the same weapon. If it has no weapon, the arm with the weapon keeps its own pose.
- A clip that does not come back to its guard, such as the first half of a combo in two files, only starts in the stance.
- A stance that is much wider or lower can pull the back foot out of reach at the hit. The builder says so. Lift that foot earlier or bring its spot forward.

## Eleven strikes to start from

Each one is a finished clip, free of problems and checked on a mannequin. **Copy the closest file and change it.** Numbers in pairs are the load, then the hit. The hand is at the load, one frame before, and at the hit.

| Strike | Hips up | Hips `turn` | Chest `turn` | Chest `lean` | Hand | What makes it this strike |
|---|---|---|---|---|---|---|
| [Jab](examples/jab.json) | 76, 84 | 10, 56 | -10, 80 | 30, 28 | `[4, -40, -4]` `[24, -44, 2]` `[70, -5, 8]` | The hips rise and the lead shoulder shoots out. Straight out, straight back, elbow down |
| [Cross](examples/cross_punch.json) | 79, 80 | 44, -17 | 84, -36 | 18, 38 | `[-28, 27, 6]` `[4, 44, 8]` `[70, 10, 6]` | The back hip and shoulder drive through. The palm turns down in the last frame |
| [Lead hook](examples/lead_hook.json) | 72, 84 | -2, 46 | -20, 68 | 32, 20 | `[-6, -52, -8]` `[6, -58, 2]` `[66, -4, 8]` | Drops, then the legs push up while the elbow comes level with the fist. Swings on past the target |
| [Rear hook](examples/rear_hook.json) | 74, 80 | 46, -20 | 72, -44 | 28, 30 | `[-38, 36, -10]` `[8, 58, 2]` `[64, 6, 6]` | The widest path: the fist is still out to the side one frame before it lands |
| [Uppercut](examples/uppercut.json) | 70, 86 | 46, -20 | 66, -48 | 38, 10 | `[-26, 34, -24]` `[16, 32, -42]` `[63, 2, 11]` | The lowest load. The fist dips to the waist, then the legs stand up under it |
| [Body shot](examples/body_shot.json) | 74, 67 | 46, -17 | 82, -36 | 32, 56 | `[-26, 30, -4]` `[6, 45, -4]` `[68, 10, -8]` | The hips sink into the hit instead of rising, and the chest leans the furthest |
| [Overhand](examples/overhand.json) | 78, 77 | 46, -20 | 80, -44 | 12, 42 | `[-34, 30, 2]` `[6, 38, 34]` `[66, 4, 10]` | The fist goes over the top, and the chest falls after it |
| [Shove, both hands](examples/shove.json) | 76, 78 | 14, -3 | 24, -10 | -4, 34 | `[-3, 25, -15]` `[15, 22, -9]` `[62, 11, 3]` | Hardly any turn: the step and the lean do the work. The fingers spread and the wrists give |
| [Slash](examples/slash.json) | 79, 77 | 43, -20 | 84, -32 | 8, 22 | `[-22, 32, 20]` `[14, 46, 12]` `[66, 10, -6]` | Hand high and back. The blade still points up one frame before it lands, then cuts through to the far side |
| [Backhand cut](examples/backhand.json) | 78, 79 | -28, 18 | -68, 8 | 16, 18 | `[6, -34, 14]` `[28, -22, -2]` `[52, 20, -18]` | Wound up across the body, which takes 3 frames more: load at 8, hit at 11 |
| [Thrust](examples/thrust.json) | 77, 75 | 42, -20 | 80, -40 | 8, 30 | `[-14, 25, -8]` `[9, 48, -18]` `[70, 10, -6]` | The point faces the target all the way, and the free arm opens behind |

To mirror a strike, swap `l` and `r` and change the sign of every *right* number, `tilt` and `turn`.

## Combos

[combo.json](examples/combo.json) is a jab, a cross and a lead hook in 1.5 seconds. It is one move instead of three, for these reasons:

- **Each hit winds up the next.** When a jab lands, the chest is turned 80 degrees to the right, and that is the load of a cross. So never go back to the guard in between. Go from the follow-through straight to the next load.

  | After one of these | The body is wound up for |
  |---|---|
  | Jab, lead hook, backhand cut | Cross, rear hook, uppercut, body shot, overhand, slash, thrust, a kick with the back leg |
  | Cross, rear hook, uppercut, body shot, overhand, slash, thrust, a kick with the back leg | Jab, lead hook, backhand cut |

- **Hits are 7-8 frames apart:** 4-5 from a hit to the next load, then the usual 3 to the hit. Shorten the first part if you must, never the second.
- **The arms swap places.** The fist that landed comes home while the other one loads, so no arm ever waits.
- **The feet keep going.** The jab steps, the cross stands and pushes off its back foot, the hook steps again. Three big steps in a row would look like fencing.
- **The last hit is the biggest:** the lowest load, the widest swing and the longest settle. Hits of equal size look like a machine.
- **A kick needs a little longer.** [kick_combo.json](examples/kick_combo.json) puts a low kick behind the same three punches, 11 frames after the hook. The front foot steps and turns out while the hook is still swinging through, and then the [kick](kicks.md) goes as it does alone.
- **With a sword** the same rules hold, and the blade needs a way round between two cuts: [katana_combo.json](examples/katana_combo.json), four cuts with two hands ([how](weapons.md#combos)).

Name the windows `hit1_start`, `hit1_end`, `hit2_start` and so on, and every hit is measured by itself.

For one hit per button press, cut the clip just after each follow-through, at frames 8 and 15 here, and make the parts sections of one montage. When the next press does not come, play the way back to the guard from the single strike instead.

## Weapons and heavy hits

- **The blade trails the hand,** or it slaps instead of cutting. It still points to the side it comes from one frame before the hit, is 15-30 degrees behind at the hit, and passes the hand after it. Then the tip is by far the fastest part: 50-70 m/s in the examples. [weapons.md](weapons.md) has the poses for a cut in every direction, with one hand and with two.
- **Two hands on one handle** keep the arms bent and slow them down. In the three examples the hands reach 14-19 m/s, and at most hits the elbow stays 30-50 degrees from straight. There was no captured swing of this kind to measure, so the checker is more lenient with weapons.
- **Heavy is not slow.** Give it a longer wind-up and a longer settle, and keep the last 3-5 frames just as fast. The contrast is what reads as weight. See [greatsword_heavy.json](examples/greatsword_heavy.json) and [ogre_slam.json](examples/ogre_slam.json).
- **To give a strike from the table a longer wind-up,** move every key from frame 3 on, and the events, later by the same number of frames. Never stretch the three frames before the hit.

## What the game adds

The clip carries the body. The other half of an impact happens in the game, on the frame of `hit_start`: a short freeze of both fighters ([hit stop](playbook.md#timing-starting-points)), a big reaction in the one who is hit, camera shake, sound and sparks. Do not bake those into the clip. If a clip measures well and still feels weak in the game, look there first.

## Messages

| Message | What to do |
|---|---|
| SOFT HIT: the hand reaches only ... | Load it further back, and put 3 frames between the load and the hit |
| SOFT HIT: the shoulder behind it ... | Turn the chest more between the load and the hit, and let the step land on the hit |
| SOFT HIT: the arm stays bent ... | Put the hand further out, by as many cm as it says. For more reach, turn the chest further |
| SOFT HIT: the hips are ... ahead | Add the fire pose. One frame before the hit, the hips should have only a little more than half of their way behind them |
| ARM LEADS THE BODY | Hips first. Move their load key 2 frames earlier than the hand's |
| EVERYTHING AT ONCE | The same. Let the hips set off while the arm is still going back |
| LEVEL SHOULDERS | Leave `tilt` out of `chest_rot`, or let one shoulder drop in the load and the other at the hit |
| ARM ONLY | Change everything it names. Two of them together make a statue with a moving arm |
| ROOT DRAGS THE FEET | Key `root` on the frame it names too, at the same place as on the first or the last frame |

For the messages about blades, handles and arms in the body, see [weapons.md](weapons.md#messages). SOFT HIT needs a `hit_start` event. A spell, a throw or a slow push may be soft on purpose: then say so.
