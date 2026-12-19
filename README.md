# game-anim

A Claude Code plugin for making game animations with more control. It works the way a game animator does: work out what the move should *feel* like, turn that into frames, weight and key poses, then build it and measure the result.

| Greatsword heavy attack | Ogre slam with a long warning |
|---|---|
| ![Stick-figure preview of a heavy greatsword swing](docs/greatsword_heavy.gif) | ![Stick-figure preview of an ogre slam](docs/ogre_slam.gif) |

## The five tools

| Command | What it does |
|---|---|
| `/game-anim:create` | Turns a plain-language prompt into an animation: a short brief, rough key poses, then smooth motion |
| `/game-anim:guide` | Walks you through the choices that matter, three easy questions at a time. "You decide" is always a fine answer |
| `/game-anim:prompt` | Rewrites your animation prompt for the tool you will paste it into |
| `/game-anim:audit` | Reviews an animation and gives ranked fixes, each with the frame, the cause and the change |
| `/game-anim:kimodo` | Writes the prompt and command for NVIDIA Kimodo, then checks the `.bvh` it exports and gives trim points, hit windows and Unreal steps. You install and run Kimodo yourself |

`create` gives you a `.glb` with Unreal mannequin bone names, a preview GIF, a sheet of the key poses, and a list of measured problems such as sliding feet, pops, or a hit window that misses the swing.

## Install

In Claude Code:

```
/plugin marketplace add Drolsey/game-anim
/plugin install game-anim@game-anim
```

Then start a new session. Building and measuring clips needs Python with two packages:

```
pip install numpy pillow
```

Try it:

```
/game-anim:create a heavy greatsword slash for my player, third person, UE5
```

## Unreal, Blender and Llama

- **Unreal Engine 5.9 and Blender:** connect their MCP server and use the same commands. Set-up is in [references/connections.md](references/connections.md).
- **Llama connected to Unreal 5.9:** create `<Project>/Skills/game-anim/` and copy in `llama/SKILL.md`, `scripts/motion.py` and the folder `references/examples/`.
- **Any other engine:** import the `.glb`.

## What has and has not been tested

Tested: building and measuring clips, the glTF files against the Khronos validator, and `create`, `prompt` and `audit` in fresh Claude Code sessions. The Llama version was followed by a small Claude model, not by Llama itself.

The `.bvh` reader was tested on files written in Kimodo's layout, not on a real Kimodo export.

Not tested yet: running Kimodo, a live Unreal or Blender connection, importing and retargeting in either one, a real Llama model, a full `guide` conversation, and auditing from video. Try one simple clip first, and please open an issue if something breaks.

Limits: one humanoid on a plain skeleton. No fingers, face, cloth or second character. The checks find faults, not dull poses, so watch every preview.

## Use the script on its own

```
python scripts/motion.py build references/examples/walk.json -o out
python scripts/motion.py check your_clip.glb -o out      # or a .bvh in centimetres
python scripts/motion.py selftest
```

The file format is in [references/clip-format.md](references/clip-format.md). The timing figures and their sources are in [references/playbook.md](references/playbook.md).

## License

[MIT](LICENSE)
