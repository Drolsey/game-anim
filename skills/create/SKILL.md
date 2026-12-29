---
name: create
description: Create a game animation from a plain-language prompt. Works out what the user means, plans it like a game animator (states, frame budget, key poses, weight), then builds a real animation file (.glb for Unreal Engine 5, Blender, Unity, Godot) with a preview, hit windows and engine settings, and places it through Blender MCP or Unreal MCP when connected. Use whenever the user asks to make, animate, generate or prototype a character or game motion, such as an attack, combo, dodge, jump, walk or run cycle, idle, hit reaction, death, enemy telegraph or traversal move, or to change one made earlier ("make it heavier"), even if they never say "skill" or "Unreal". Not for app, website or UI transitions.
argument-hint: "[describe the animation]"
---

# Create a game animation

Turn the request into a finished clip without making the user do the planning. They gave one sentence; the craft is in working out what it implies.

Shared files are in `${CLAUDE_PLUGIN_ROOT}` (two folders above this file).

## 1. Understand it

Read `${CLAUDE_PLUGIN_ROOT}/references/brief.md`, and the matching parts of `references/playbook.md` (timing, and the type of motion). Write the brief.

Make the decisions yourself and list them under "Assumed". Ask only when two readings would give *different animations* and nothing in the request or the project settles it (is this the player's attack or the boss's?). Then ask one question. If the user wants to decide the details themselves, that is the `guide` skill.

If the request holds several actions, split it into atomic clips. Build the one that carries the idea first, and list the others.

**A combo is one clip per hit.** The player clicks through it and may stop after any hit, so every hit has to be a finished move with its own way back to the guard. Build all of them, tied together as in `references/strikes.md` under Combos, and say so in your reading. One clip with several hits is only for a move that nobody can stop in the middle (an enemy's attack, a finisher, a cutscene), or when the user asks for one. Never offer to cut a long clip into pieces: the same page says how to turn one into single hits.

Tell the user your reading in two or three lines before building: the feeling, the timing, and the biggest assumption. Keep going without waiting.

## 2. Pick the route

| Situation | Route |
|---|---|
| One humanoid, body motion (the usual case) | Build it here with `scripts/motion.py` |
| The same, and Blender MCP or Unreal MCP tools are in this session | Build and check it here first, then follow `references/connections.md` to put it on their character, add events and look at it there. Search for the tools if they are not listed yet |
| They want a Llama model in Unreal to do it | Set that up with `references/connections.md` |
| User names Kimodo | Use the `kimodo` skill. For combat it starts from the key poses you build here |
| They want movement like motion capture | Build it here first. Then say that Kimodo can fill in the movement between these poses (the `kimodo` skill), and what it needs on their side |
| User names another generator | Write the prompt with `references/generators.md`, plus edit notes for timing and events |
| 2D sprites, creatures, faces, two characters, video | The brief plus the right prompt from `references/generators.md`. Say plainly that this set does not build those files |
| Doors, pickups, UI, recoil | Code for their engine, with a curve, scaled by delta time |

## 3. Build it in passes

For the `motion.py` route, read `${CLAUDE_PLUGIN_ROOT}/references/clip-format.md`, `references/joints.md` and the closest example in `references/examples/`. **For any attack, read `references/strikes.md` first and start from the closest of its eleven strikes. For a combo, start from its four linked hits, or tie any of the single strikes together with the table under Combos. For a kick, read `references/kicks.md` too and start from one of its five. For anything with a weapon, read `references/weapons.md` too: it has a cut for every direction, with one hand and with two, and a combo of four cuts.** Change the copy to fit the brief; a strike written from nothing usually comes out soft. If the project has a fight stance made here, name its file as `stance` in the clip: the strike then starts and ends in it, and no foot slides in the blend. Work in `animations/<clip name>/` in the project (or the current folder): `brief.md`, `clip.json`, and the output. A combo gets one folder with one brief and one file per hit, numbered in their order: `sword_1_slash.json`, `sword_2_backhand.json`.

1. **Block.** Write the key poses and build with `--stepped`. **Open the sheet image and look at it.** Judge the poses as an animator would: can you name the action from the outline, in the game camera row for the player's character or the front 3/4 row for an enemy? Is the weight over the right foot? Is the contact pose the strongest? In a strike the arm is long there and the chest has turned past square. In a kick the leg is long and the standing foot has turned with the hips. In the two hand rows, does each palm face the way a person's would, and does it change between the guard and the contact? Does a blade still trail the hand at the hit? Fix poses now, before any smoothing. For a fighter without a hit in the clip, such as a stance or a dodge, set `"hands": "fist"`, or `"life": "ready"` if the hands are open.
2. **Spline.** Build normally. Clear everything under PROBLEMS, and look at the sheet again. Check that the hit window matches the brief. For a strike, compare the line that starts with `the hit:` with the ranges behind it: a clean clip can still land softly. **Build all hits of a combo in one call,** `motion.py build a.json b.json c.json -o out`. Then it is also played the way the game plays it, one hit per click. Clear what stands under `=== the combo`, and open both films: quick clicks and late clicks. Does every hit look finished when the next click never comes?
3. **Polish.** This pass is what separates a professional clip from a basic one, so do it even when nothing is reported. Small offsets, breathing and the final settle are already in ("What the body does by itself" in `references/clip-format.md`). Add what the script cannot know, one group per build:
   - **In-betweens.** One key between every two big poses, where the parts are not equally far: the hips nearly there, the chest half way, the hand only just leaving. It also chooses the path.
   - **Hands.** Fingers that open on the way to a target and close on it. A wrist that cocks in the load and gives just after the contact. Two hands that do different things.
   - **Head.** The eyes find the target before the body turns, and stay on it during the strike.
   - **After the hit.** A small overshoot, then a slow drift. The free arm and the back foot finish last.
   - **Something uneven.** Weight on one leg, a pause before the fast part, one shoulder higher. Even timing and mirrored sides look like a machine.

   Then re-read the "Feel" line: does each feel word show up in what was built? A clip can pass every measurement and still be dull.

Four to seven builds is normal. If a problem survives that, say so instead of hiding it.

The script needs Python with numpy and Pillow. If those are missing, ask before installing.

## 4. Hand it over

Show the preview: use `SendUserFile` with the `.gif` if you have it, otherwise link it. Then, in this order:

- What it does and how it reads, in one or two sentences.
- A small table of phases with frames and ms, and the events with their times. For a combo, one row per hit: when it lands, from when the next click may take over (`next`), its length. Those are the numbers that the game needs, and `references/unreal.md` says what it does with them.
- How to put it in their engine, only the steps they need (`references/unreal.md`), or what you already did there through the connection and read back. A character with the bone names of Unreal's mannequins needs only the one line at the top of that page. Fill in every path (the script is `${CLAUDE_PLUGIN_ROOT}/scripts/to_unreal.py`).
- What you assumed, as things they can change in a word ("say *faster wind-up* or *more lean*").
- For an attack: the freeze on the hit, the camera shake, the sound and the reaction of the one who is hit happen in the game, not in the clip. Offer to help set those up, because they are half of the impact.
- What this is: hand-keyed body motion on a plain skeleton, good for gameplay timing and as a base. Face and cloth are not in it, and it has not been tried in their game.

## Changing it later

Edit `clip.json`; do not start over. Turn the note into settings with the feel dictionary, change those only, rebuild, and say which numbers moved ("heavier: wind-up 10 to 14 frames, hips 6 cm lower at contact"). That teaches the user which knobs exist.
