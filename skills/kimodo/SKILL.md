---
name: kimodo
description: Make a game animation with NVIDIA Kimodo, an AI model trained on motion capture. Hands it the key poses of a clip so that it fills in natural movement between them, or writes a prompt for it, and gives the exact command to run. Then picks the best take, repairs its wrists and feet and writes a .glb for Unreal with trim points and hit windows. Use when the user mentions Kimodo, wants AI-generated or motion-capture-like movement for a character, or has a .bvh from Kimodo to check, fix or bring into Unreal. Does not install or run Kimodo unless the user asks.
argument-hint: "[what the character does], [a clip.json] or [the .bvh files from Kimodo]"
---

# Make an animation with Kimodo

Kimodo knows how bodies move, because it learned from motion capture. It does not know your timing, its hands have no working fingers, and about one take in four has a broken wrist. So this skill does what comes before and after it: it gives Kimodo the poses or the prompt, and finishes what comes back.

Shared files are in `${CLAUDE_PLUGIN_ROOT}` (two folders above this file).

**Do not install or run Kimodo unless the user asks in this conversation.** It is a large download and may run on another machine. Hand over the command instead.

| They have or want | Start at |
|---|---|
| A strike, a kick, a dodge, every hit of a combo: anything where the poses and the frames matter | 1. Key poses |
| A walk, an idle, an everyday action, a loop, or just ideas | 2. Prompt only |
| `.bvh` files from Kimodo | 3. Finish the takes |

## 1. Key poses

You pose, Kimodo moves. The poses, the timing, the hands and the root come back exactly as they are in the clip, so they have to be right first.

1. Build the clip with the `create` skill until nothing is reported. Kimodo copies your poses exactly, so a broken wrist in one of them is in every take. The polish pass can wait: the movement between the poses is what Kimodo is for.
2. Hand it over, with one sentence that says what happens and how it ends:

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/kimodo.py send clip.json "A person in a fighting stance throws a quick straight punch with the left hand and returns to the stance." -o <folder>
```

It writes the two files Kimodo reads, and prints the command to run and the command for afterwards. Give the user both. If it says FIX THIS FIRST, change the clip and send it again before anyone runs Kimodo. `--takes` sets how many takes to make (8).

- Every key with a name goes along, or every key if there are fewer than three names. Pick others with `--frames 0,5,8,28`. The first and the last one always go too.
- The fewer poses, the more Kimodo decides. Start with stance, load, contact, follow-through and stance. Seventeen is the most, and 8.5 seconds.
- Kimodo works at 30 fps. A clip at another rate works too, as long as no two poses fall on the same one of its frames.
- It makes no loops, so a loop is refused. Use a prompt and cut one cycle out.
- **A combo** goes hit by hit, each clip by itself. The pose on `next` goes along by itself, so the hit after it still starts where this one is. Check the finished hits together with `scripts/motion.py check` afterwards, as in the `audit` skill.

## 2. Prompt only

Read the Kimodo part of `references/generators.md`, and `references/brief.md`. Write a short brief with the frame budget, then one prompt per clip.

- **One sentence, one full stop.** Kimodo splits on full stops and expects one duration per sentence, so a second sentence becomes a second clip.
- Say how the move starts and ends. Leave out frame numbers, camera and clothes.
- Ask for more time than the move needs, usually 1-2 seconds extra. It is cut afterwards.
- It moves the body only. A sword or gun is attached to the hand in the engine.

Give the command for their shell. PowerShell:

```powershell
kimodo_gen "A stealthy person in a low crouch dashes forward and stands up tall." --model Kimodo-SOMA-RP-v1.2 --duration 4 --num_samples 4 --seed 1 --bvh --bvh_standard_tpose --output dash
```

For both ways:

- Keep `--bvh --bvh_standard_tpose`: the next step needs them. BVH works with the SOMA models only.
- With several takes the files land in a folder named after `--output`.
- Under about 17 GB of video memory, run `$env:TEXT_ENCODER_DEVICE = "cpu"` first (bash: `export TEXT_ENCODER_DEVICE=cpu`). It then needs under 3 GB.
- First-time setup, only if they ask: a Python 3.10+ environment, PyTorch, then `pip install git+https://github.com/nv-tlabs/kimodo.git`. The text encoder is a gated model, so they must accept the Llama 3 8B Instruct terms on Hugging Face and log in with `hf auth login` themselves. It was developed on Linux, and NVIDIA suggests Docker on Windows. It has also run on Windows without Docker.

## 3. Finish the takes

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/kimodo.py best <folder or .bvh files> --clip clip.json --sent <folder from send> -o <folder>
```

Leave `--clip` and `--sent` out for takes from a prompt. Every take is put on the skeleton of this set, with wrists that stay human, working fingers, toes above the floor and planted feet that hold still (slips up to 8 cm). With a clip, a foot that stands on one spot in two poses in a row stays there, and it lifts where the clip takes a step. The takes are ranked by the checks, and the best one is written as `.glb` with a GIF and a sheet.

**Open the `_takes.png` and look.** It has one row per take, on the same frames. The ranking counts faults and jitter, not beauty. If another row moves better, run `best` on that file alone. Say in a line why you chose it.

- **FOOT SLIDE, POP** that are left are in the take itself. Use another take, or a new seed.
- **With a clip:** a SOFT HIT or a weak pose is yours, so fix it in the clip and run `best` again. The same goes for timing: move the keys, and the takes stretch along ("a longer wind-up" does not need Kimodo again). It is the number of poses that has to stay the same. The list says how far each take was off before it was pulled to them. Past about 30 cm, make new takes.
- **Without a clip:** the root follows the hips over the ground, waits where both feet stand at the start or the end, and does not turn. `--first 32 --last 80` cuts the part you want, and `--hands fist` (or `grip`, `open` and the others) poses the fingers. **possible hits** lists where a hand speeds up. Match each to a strike on the sheet, because a wind-up can also be fast. Set the hit window about one frame either side, 50 ms or more.

To see a take as Kimodo made it, use `scripts/motion.py check take.bvh`. ROOT LEFT BEHIND is normal there. Of 26 real takes from prompts, 7 had a BROKEN WRIST or a SPINNING HAND. `best` repaired all of them.

For a take from a prompt, add edit notes: which frames to keep, what to speed up or hold to meet the brief, the hit windows, the cancel point and the footsteps. Give the times after cutting. If the result is wrong, use the fault table in the `prompt` skill, change one thing, and give a new command.

## 4. Into Unreal

The result is a `.glb` like every other clip of this set, so it goes in the same way, root motion included: [references/unreal.md](../../references/unreal.md). No plugin or Blender step is needed. If an Unreal or Blender connection is in this session, follow `references/connections.md` and do it there.

Unreal 5.9 can also run Kimodo itself, inside Sequencer. That part is experimental: see "Kimodo inside Unreal" in [references/connections.md](../../references/connections.md).

## Hand over

Say what was checked and what was not. Kimodo has run folders from `send` for a punch, a kick and a combo, four takes each. The takes came back 2 to 5 cm from the poses, and 11 of the 12 were clean after `best`. If Kimodo refuses a folder, ask for the message.

Licences differ by model: SOMA and G1 models use the NVIDIA Open Model licence, SMPL-X an R&D one. Tell them to read the page of the model they ship with.
