# game-anim

A Claude Code plugin for making game animations with more control. It works the way a game animator does: work out what the move should *feel* like, turn that into frames, weight and key poses, then build it and measure the result.

A combo is one animation per hit. Here every click comes as early as it can:

![Stick-figure preview of a jab, cross, hook and low kick, four clips played one after the other](docs/fists_quick_clicks.gif)

![Stick-figure preview of four katana cuts with two hands, four clips played one after the other](docs/katana_quick_clicks.gif)

| Greatsword heavy attack | Ogre slam with a long warning |
|---|---|
| ![Stick-figure preview of a heavy greatsword swing](docs/greatsword_heavy.gif) | ![Stick-figure preview of an ogre slam](docs/ogre_slam.gif) |

| Roundhouse kick | Spinning kick |
|---|---|
| ![Stick-figure preview of a roundhouse kick](docs/roundhouse.gif) | ![Stick-figure preview of a spinning kick](docs/spin_kick.gif) |

| Shove with open hands | Walk loop |
|---|---|
| ![Stick-figure preview of a shove, with the fingers spreading](docs/shove.gif) | ![Stick-figure preview of a walk loop](docs/walk.gif) |

## The five tools

| Command | What it does |
|---|---|
| `/game-anim:create` | Turns a plain-language prompt into an animation: a short brief, rough key poses, then smooth motion |
| `/game-anim:guide` | Walks you through the choices that matter, three easy questions at a time. "You decide" is always a fine answer |
| `/game-anim:prompt` | Rewrites your animation prompt for the tool you will paste it into |
| `/game-anim:audit` | Reviews an animation and gives ranked fixes, each with the frame, the cause and the change |
| `/game-anim:kimodo` | Hands your key poses, or a prompt, to NVIDIA Kimodo. Then it picks the best take, repairs its wrists and feet, and gives you a `.glb`. You install and run Kimodo yourself |

`create` gives you a `.glb` with Unreal mannequin bone names, a preview GIF, a sheet of the key poses with a close-up of each hand, and a list of measured problems such as sliding feet, broken wrists, pops, or a hit window that misses the swing.

## Bodies that flow

You, or Claude, write the important poses. In between, the script adds what a real body does anyway. Shoulders and hips tip over instead of staying level. Hands and swords swing round with the chest. The hips arrive a little before the head and the hands. A held pose keeps breathing, and the last move runs slightly past its end and settles. A fight stance needs just one pose: the bounce and the deep breaths come by themselves, without swaying sideways. Name that stance in a punch or a kick, and it starts and ends in it, so no foot slides when your game blends between them. The first and last frame stay exactly as posed, so clips still join, and `"life": "none"` switches it all off.

## Hands and joints

Arms are planned over the whole move, the way they work in a body: the shoulder goes with the reach, the elbow leads, the forearm turns the palm over, and the wrist bends a little and never spins. Wrists and forearms stay inside the average adult range. You can also say it in plain words, such as "palm down at the hit" or "elbow level in the hook".

Each hand has all its fingers and eight poses to open and close between: fist, grip, relaxed, open, flat, spread, claw and point. Fists clench for the hit and loosen after it.

`audit` looks for the same things in any clip: broken, spinning or frozen wrists, locked shoulders, flipping elbows, a body that stops all at once like a robot, and shoulders that stay level through a strike. The advice and the pose tables are in [references/joints.md](references/joints.md).

## Hits that land

A strike is built the way captured ones work: the hips drive first, the hand stays back until the last moment, then everything arrives together with the arm nearly straight. There are eleven finished strikes to start from (jab, cross, hooks, uppercut, body shot, overhand, shove, slash, backhand and thrust). They are all in [references/strikes.md](references/strikes.md) with the numbers behind them.

Kicks have their own page, [references/kicks.md](references/kicks.md), and five finished ones: front, low, roundhouse, side and spinning. The knee folds and opens, the standing foot turns with the hips, the foot points or flexes, and the body leans away and stays over one leg.

Every hit is compared with captured ones, and one that lands softly is called out with the reason: too slow, arm or leg too bent and by how many cm, or the body not behind it.

## Combos, one click at a time

Ask for a combo and you get one clip per hit. Each one is a finished move that comes all the way back to the stance, so it looks right when the player stops after it. Each also has a marked frame, shortly after the hit, from which the next click may take over, and the next hit starts in exactly that pose. So fast clicks flow and slow ones do not look cut off.

After building, the script plays the combo the way a game does, with every clip fading into the next. It shows you quick clicks and late ones, and says where two hits do not fit: an arm that is still out, a jump, a foot that slides. Every single punch and kick of the examples can be a hit of a combo as it is, so new ones are quickly put together. The four hits at the top are `fists_1` to `fists_4` and `katana_1` to `katana_4` in the examples. The same hits in one long clip, for an enemy or a cutscene, are `flurry_fists` and `flurry_katana`. How it works is in [references/strikes.md](references/strikes.md#combos).

## Swords that cut

A sword cuts only when its edge goes first, and for that the blade has to trail the hand. Round every hit the script turns the edge into the cut, as far as a real wrist can, and it tells you when a blade would still slap with its flat side. [references/weapons.md](references/weapons.md) has a tested pose for a cut in every direction, with one hand and with two.

Arms and weapons stay out of the body, too. Elbows make room by themselves, also for each other when both hands hold one handle. Whatever still goes through the trunk, the head, a leg or the other arm is reported with its frame and depth. So is a second hand that leaves the handle, a tip that dips into the floor, and a blade that jumps for a single frame.

All of this also works on clips made elsewhere, once you say what the hand holds and when it hits: `motion.py check flurry.glb --weapon r:78:both --hits 10,19,29,46`, or for a combo with one clip per hit `motion.py check a.glb b.glb c.glb --hits 6,6,7 --next 12,12`.

## Your poses, movement from motion capture

NVIDIA's Kimodo learned from motion capture how bodies move, but it does not know your timing, it has no fingers, and some of its takes have broken wrists. This set and Kimodo fill each other's gaps:

1. You make the key poses here, with the timing you want.
2. `scripts/kimodo.py send` checks them, puts them on Kimodo's skeleton and prints the command to run.
3. Kimodo makes several takes of the movement in between.
4. `scripts/kimodo.py best` ranks the takes, repairs them and writes the best one as a `.glb`, next to a picture that compares them all.

Your poses, timing, hands, fingers and hit windows come back exactly as you made them. Change a pose or make the wind-up longer afterwards, and the same takes still fit.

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

## Onto your Unreal character

Does your character have the bone names of Unreal's own mannequins (UEFN, Manny, Quinn, UE4, MetaHuman)? Then one line in the Unreal console puts a clip straight onto it, wrists, fists and planted feet as you made them, with root motion on:

```
py "C:/game-anim/scripts/to_unreal.py" "C:/clips/cross_punch.glb" --mesh /Game/Characters/Hero/SKM_Hero --to /Game/Anim/Combat
```

No import, no IK Rig, no Retargeter. Run it again after a change and the sequence is updated. For every other skeleton, import the `.glb` and retarget it. Both ways are in [references/unreal.md](references/unreal.md).

## Unreal, Blender and Llama

- **Unreal Engine 5.9 and Blender:** connect their MCP server and use the same commands. Set-up is in [references/connections.md](references/connections.md).
- **Llama connected to Unreal 5.9:** create `<Project>/Skills/game-anim/` and copy in `llama/SKILL.md`, `scripts/motion.py`, `scripts/to_unreal.py` and the folder `references/examples/`.
- **Any other engine:** import the `.glb`.

## What has and has not been tested

Tested:

- In Unreal 5.9, on the UEFN, Manny, Quinn and UE4 mannequins: the 23 examples of version 1.8, put on with `to_unreal.py`. Read back out of Unreal, every bone sat within 0.2 cm and 0.2 degrees of its place, on every frame. Importing and retargeting works too, but is less exact: hands up to 12 degrees and joints up to 10 cm off.
- The live connection to Unreal 5.9: every code example of the guides, sent exactly as it stands there. Key poses handed to the Kimodo inside Unreal come back out of it exactly. Unreal also finds the Llama version and lists it as a skill of the project.
- Building and measuring clips. The `.glb` files pass the Khronos validator, and in Blender 5.3 every bone lands where the script put it.
- The joint and hit checks: 20 motion-captured strikes pass all of them, and each fault is noticed when it is put into a good clip. Of 33 captured kicks, 31 pass the kick checks. The other two are a jumping knee and a flying twist.
- The weapon checks: each fault is noticed when it is put into a good clip. The check for arms in the body stays quiet on the 53 captured strikes and kicks.
- The eleven strikes, the five kicks, the combos, the loops, the hand poses, and the poses in the joint and weapon guides, on a mannequin.
- Combos, one clip per hit: each hit starts within 1 cm of the pose in which the one before it hands over, with no joint turned more than 7 degrees, fingers aside. Played with quick clicks, late ones and some in between, the two combos show no fault, and neither do 240 random ones of four single punches and kicks, from four different fight stances. The check finds each fault that is put into them, and the pieces of a long combo that was cut up.
- What the body does by itself: strikes rebuilt from a few of their own poses came closer to the captured ones than with version 1.4.
- 43 real Kimodo takes. Of the 26 from prompts, 7 had a broken or spinning wrist. So had all 17 from key poses, because those poses came from version 1.2 and were broken themselves, and Kimodo copies a pose exactly. Every wrist and ankle came out clean. Slides that are left are reported.
- 14 of those takes together with the clip they were made for. The eight slashes came out without slides, pops or broken joints. The six dashes kept the broken ankles of their clip, so `send` now warns about those.
- The hand-over to Kimodo, both ways: a punch, a kick and a combo from `send`, four takes each. The takes came back 2 to 5 cm from the poses, and 11 of the 12 were clean after `best`. With 20 captured strikes as takes, the movement between the poses came out four times closer to the captured one than the clip alone.
- `create`, `prompt` and `audit` in fresh Claude Code sessions, with version 1.2. The Llama version was followed by a small Claude model, not by Llama itself.

Not tested yet: MetaHumans (they have the same bone names), the combos of version 1.10 inside Unreal, a montage in a running game (the blends were filmed in Sequencer), a live Blender connection, making a move with the Kimodo inside Unreal 5.9, a real Llama model, a full `guide` conversation, and auditing from video. Try one simple clip first, and please open an issue if something breaks.

Limits: one humanoid on a plain skeleton. No face, cloth or second character. The checks find faults, not dull poses, so watch every preview.

## Use the script on its own

```
python scripts/motion.py build references/examples/walk.json -o out
python scripts/motion.py build references/examples/fists_*.json -o out        # a combo, one clip per hit
python scripts/motion.py check your_clip.glb -o out      # or a .bvh in centimetres
python scripts/motion.py check sword_flurry.glb -o out --weapon r:78:both --hits 10,19,29,46
python scripts/motion.py check hit_1.glb hit_2.glb hit_3.glb -o out --hits 6,6,7 --next 12,12
python scripts/kimodo.py send references/examples/jab.json "A person throws a quick jab."
python scripts/kimodo.py best jab_takes --clip references/examples/jab.json --sent jab_kimodo -o out
python scripts/motion.py selftest
```

The file format is in [references/clip-format.md](references/clip-format.md). Older clips still build. Since 1.3 their arms look more natural, and a hand or blade out of human reach is reported. Since 1.4 their arms speed up into a hit, and a soft hit is reported. Since 1.5 the skeleton has fingers, shoulders and hips tip unless you give a `tilt`, and nothing stops dead. Since 1.6 a foot can hang in the air (`ankle_l`, `ankle_r`), and kicks are checked. Since 1.8 a root that drags the standing feet along is reported. Since 1.9 a blade turns its edge into the cut, elbows go round the body, and a flat cut or something inside the body is reported. Clips without a weapon, and with their arms outside the body, came out as before. Since 1.10 a combo is one clip per hit, tied together with `after` and `next`, and a strike that stops halfway home is reported. Clips of 1.9 come out exactly the same. The timing figures and their sources are in [references/playbook.md](references/playbook.md).

## License

[MIT](LICENSE). The proportions of Kimodo's skeleton in `scripts/kimodo.py` are from [nv-tlabs/kimodo](https://github.com/nv-tlabs/kimodo) (Apache-2.0).
