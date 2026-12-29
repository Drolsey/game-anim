---
name: audit
description: Review a game animation like a lead animator and give ranked, specific fixes. Accepts a .glb, .fbx or .bvh file, a video, GIF, screenshots or sprite sheet, an Unreal montage or asset, animation code, frame data, or just a description. Measures foot sliding, loop seams, pops, wrists, elbows and shoulders, whether a blade cuts with its edge, arms or weapons inside the body, who leads the motion and hit window timing when there is a file. Use when the user asks to audit, review, critique, check or improve an animation, or says one feels floaty, stiff, slow, weak, robotic or "off", or that the wrists or joints look wrong, even if they do not ask for a review.
argument-hint: "[file, video or description]"
---

# Audit a game animation

Find what stops this animation from doing its job, and say exactly how to fix it. A useful note names the frame, the body part, the cause and the change. "Needs more weight" is not a note.

Shared files are in `${CLAUDE_PLUGIN_ROOT}` (two folders above this file). Read `references/playbook.md`, `references/strikes.md` for any attack, `references/kicks.md` for a kick, `references/weapons.md` for a sword or anything else that is swung, `references/joints.md` for hands and arms, and `references/brief.md` for the feel dictionary.

## 1. Know what it is for

An animation is only wrong compared with its purpose. Look for a `brief.md` beside it. Otherwise work out from the request and file name: player or enemy, what the move is, the camera, loop or not, and the intended feeling. Ask one question only if the verdict depends on it: a 25-frame wind-up is right for a boss and broken for a jab. State what you took it to be.

## 2. Look at the evidence

| You have | Do this |
|---|---|
| `.glb`, `.gltf`, `.bvh` | `python ${CLAUDE_PLUGIN_ROOT}/scripts/motion.py check <file> -o <temp folder>` (add `--loop` for cycles), then open the sheet image. Its last two rows are close-ups of the hands. **For an attack, run it again with what the file cannot say:** the hits (`--hits 9,24-27`: a frame, or a window) and the weapon (`--weapon r:90`: hand and cm, `r:110:both` for two hands). Then each hit is measured by itself, and the edge and the handle too. Take the hits from the user, the notifies or the list of possible ones that the first run prints. Without them a strike looks like a POP. **A combo of several clips:** give all files in their order, `check a.glb b.glb c.glb --hits 5-8,5-8,6-9 --next 12,12`, where `--next` is the frame from which the next click takes over. Then it is also played as in the game, with quick and with late clicks |
| `.fbx`, or a `.bvh` the script refuses | Convert to `.glb` with Blender, or ask for a `.glb` export from Unreal. Commands are in `references/unreal.md` |
| Video | If ffmpeg is available: `ffmpeg -i clip.mp4 -vf "fps=15,scale=320:-1,tile=6x4" sheet_%02d.png`, then read the images. For a fast strike, use `fps=30` on that stretch. If not, ask for a GIF or screenshots of the key moments |
| GIF, images, sprite sheet | Read them. Pull GIF frames with Pillow, and use the frame durations for timing |
| Unreal or Blender connection | Export the clip to `.glb` and measure it, then read notifies, montage and root motion settings through the connection. See `references/connections.md` |
| Code or frame data | Check the timing, delta-time scaling, hit window and cancel rules |
| Description only | Give likely causes ranked by probability, each with a quick test that would confirm it |

Leave the user's file as it is. Write sheets and conversions to a temporary folder.

**Say what you could not see.** Screenshots show poses, not spacing. Measurements show sliding, not boredom. Never report a frame number you did not measure or see, and mark a judgement as a judgement.

Measurements point to places to look; they are not verdicts. A "pop" at a landing may be right, and a foot pivot is not a slide.

## 3. Judge it in this order

Earlier faults matter more. There is no use polishing overlap on a move that answers the button too late.

1. **Purpose.** Does it say what it should? Does each word of the brief show?
2. **Response and timing.** First visible change, startup, active, recovery, cancel point, against the playbook's table for its job.
3. **Readability.** Silhouette at the key pose from where the player really sees it: from behind for their own character, from the front for an enemy. Wind-up unlike other moves. Is the strongest pose the important one?
4. **Weight and body mechanics.** Order of force from the ground up, hips, balance, contacts, opposition, how it stops. For an attack, does the hit land hard? The line `if this is a strike:` gives the speed of the hand and of the shoulder behind it, how straight the arm gets and how far the hips are ahead, next to the ranges of captured strikes. With `--hits` it says `the hit:` and names what is too soft. Without, it does not judge a bare file, so compare the numbers yourself with `references/strikes.md`. No such line means that the hand never passed 6 m/s, far too slow for a strike. For a kick the line is `if this is a kick:`, and the ranges are in `references/kicks.md`: does the knee fold and open, does the standing foot turn with the hips, does the body lean away and stay over that foot? Do the shoulders and hips tip up and down? The line `shoulder line tips` has the numbers: captured strikes tip 16-54 and 6-39 degrees, and a body that turns with level shoulders looks like a turret.
5. **Joints.** Does the forearm turn between the poses, or does the hand keep one angle? Does the shoulder go with the reach? Do the wrists bend a little, and never spin or break? Clips that feel stiff often fail here, and it is hard to see from a distance, so look at the hand rows. Do the fingers open, close and relax with the action, or are they frozen? `references/joints.md` has the questions and the ranges of real strikes. With a weapon: does the blade trail the hand and land on its edge, does the second hand stay on the handle, and does nothing pass through the body? `references/weapons.md` has the poses for each cut.
6. **Spacing and polish.** In-between poses, arcs, offsets, holds that breathe, settle, pops, left-right mirroring.
7. **Fitting the game.** Loop seam, start and end poses, root motion against capsule, blend lengths, notify states, hit window coverage, frame-rate independence. In a combo that the player clicks through: is every hit a clip of its own that ends on guard, or was a long one cut into pieces (ENDS HALFWAY, STILL OUT)? Does the next hit start in the pose in which the click arrives (JUMPS INTO THE NEXT)? `references/strikes.md` has the way to do it, under Combos.

## 4. Report

Lead with the verdict in one or two sentences: does it work, and what is the one change that would help most.

Then the findings, most important first, usually three to seven:

> **1. The hit has no weight** (f12-f16, must fix)
> *See:* the hands reach 9 m/s where captured strikes reach 14 or more, the elbow stays bent 60 degrees, and the hips stop moving 92 ms before the hands land.
> *Why it matters:* the arm swings alone, so a heavy weapon reads as a toy.
> *Fix:* let the hips drive on until f16 instead of stopping at f13, keep the hands back until f15, and place them 12 cm further forward at the hit.

Grade each as **must fix** (breaks the job), **should fix** (visible to players) or **polish**.

After that:
- **Keep:** one or two things that work, so they survive the next pass.
- **Timing now and suggested**, as a small table, if timing is part of the problem.
- **Not checked:** what the evidence could not show.

If the animation is good, say so and stop. Do not invent findings to fill a list.

If the clip came from this set (a `clip.json` is beside it), offer to apply the fixes. If it came from a generator, offer an improved prompt. Otherwise the report is the deliverable.
