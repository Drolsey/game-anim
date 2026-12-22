---
name: kimodo
description: Make a game animation with NVIDIA Kimodo. Writes the Kimodo prompt and the exact command to run, then checks the exported .bvh and gives trim points, hit windows and Unreal import steps. Use when the user mentions Kimodo, wants AI-generated or motion-capture-like movement for a character, or has a .bvh from Kimodo to check, fix or bring into Unreal. Does not install or run Kimodo unless the user asks.
argument-hint: "[what the character does] or [path to a Kimodo .bvh]"
---

# Make an animation with Kimodo

Kimodo turns a sentence into body motion. It gives natural weight and steps, but not exact timing. This skill covers what comes before and after it: the prompt and command, then the check and the game timing.

Shared files are in `${CLAUDE_PLUGIN_ROOT}` (two folders above this file).

**Do not install or run Kimodo unless the user asks in this conversation.** It is a large download and may run on another machine. Hand over the command instead.

If they gave a `.bvh`, go to step 2.

## 1. Before: prompt and command

Read the Kimodo part of `references/generators.md`, and `references/brief.md`. Write a short brief with the frame budget, then one prompt per clip.

- **One sentence, one full stop.** Kimodo splits on full stops and expects one duration per sentence, so a second sentence becomes a second clip.
- Say how the move starts and ends. Leave out frame numbers, camera and clothes.
- Ask for more time than the move needs, usually 1-2 seconds extra. It is cut afterwards.
- It moves the body only. A sword or gun is attached to the hand in the engine.
- Fast combat with exact hit frames suits the `create` skill better. Say so, then do what they asked.

Give the command for their shell. PowerShell:

```powershell
kimodo_gen "A stealthy person in a low crouch dashes forward and stands up tall." --model Kimodo-SOMA-RP-v1.2 --duration 4 --num_samples 4 --seed 1 --bvh --bvh_standard_tpose --output dash
```

- Keep `--bvh --bvh_standard_tpose`: the check needs them. BVH works with the SOMA models only.
- With several samples the files land in a folder named after `--output`.
- Under about 17 GB of video memory, run `$env:TEXT_ENCODER_DEVICE = "cpu"` first (bash: `export TEXT_ENCODER_DEVICE=cpu`). It then needs under 3 GB.
- First-time setup, only if they ask: a Python 3.10+ environment, PyTorch, then `pip install git+https://github.com/nv-tlabs/kimodo.git`. The text encoder is a gated model, so they must accept the Llama 3 8B Instruct terms on Hugging Face and log in with `hf auth login` themselves. It was developed on Linux; NVIDIA suggests Docker on Windows.

## 2. After: check the .bvh

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/motion.py check <file.bvh> -o <temp folder>
```

Run it on every sample, **open each sheet**, and recommend one. Say why in a line. Then:

- **ROOT LEFT BEHIND** is normal here. Kimodo keeps the `Root` bone still and puts all travel on the hips. Step 3 deals with it.
- **FOOT SLIDE, POP, THROUGH THE FLOOR** are real faults. Try another sample or seed before repairing by hand.
- **BROKEN WRIST, SPINNING HAND** are real faults too, and the usual ones in Kimodo clips: three of the four exports this check was tried on had them. Look at the hand rows of every sample and prefer the one with clean wrists. To repair one, move the turn from the hand bone to the forearm bone in Blender.
- **possible hits** lists where the hand speeds up. Match each to a strike on the sheet; a wind-up can also be fast. Set the hit window about one frame either side, 50 ms or more.

Give the result as edit notes: which frames to keep, what to speed up or hold to meet the brief, the hit windows, the cancel point and the footsteps. These are times in the **original** file; give the times after trimming too if anything is cut.

If the result is wrong, use the fault table in the `prompt` skill, change one thing, and give a new command.

## 3. Into Unreal

Unreal does not import `.bvh` files itself. Choose one:

- A plugin such as [Kimodo Importer](https://www.fab.com/listings/c77fd26e-39fe-4355-b607-cce8c37de491) (third party, not tested with this set).
- Blender: import the `.bvh` at scale 0.01, export FBX, import that. The command is in `references/unreal.md`; use `import_anim.bvh(filepath='clip.bvh', global_scale=0.01)`.

Then retarget to their character, and:

1. **Root motion:** because `Root` never moves, Enable Root Motion does nothing on its own. Have the retargeter build root motion from the pelvis, or move the hips' ground travel onto the root bone in Blender. Skip this if code moves the character.
2. Trim, then add the notifies (`references/unreal.md`).

If an Unreal or Blender connection is in this session, follow `references/connections.md` and do it there.

## Hand over

Say what was checked and what was not. Licences differ by model: SOMA and G1 models use the NVIDIA Open Model licence, SMPL-X an R&D one. Tell them to read the page of the model they ship with.
