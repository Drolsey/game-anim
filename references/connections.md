# Working through Blender MCP, Unreal Engine 5.9 and Llama

The plan does not change when a tool is connected. Write the brief, build and check the clip with `motion.py`, then use the connection for what the script cannot do: put it on the user's real character, add events, look at it there.

Building first is deliberate. A clip that is already measured needs two or three calls in the editor. Keying dozens of bones through tool calls is slow, and mistakes are hard to see.

**Every time**
- Look at the connected tools first and use the names you find. The names below were right in December 2026 and these servers are young.
- Work on copies, in a folder such as `/Game/Anim/Proto`. Ask before replacing or deleting anything of the user's, and before the first run of code if they have unsaved work.
- One call at a time. Check each result by reading it back or looking at a picture, not by trusting "success".
- If the connection drops, say so and hand over the files. Do not pretend the step happened.

## Blender MCP

| | Official Blender Lab server | Community "MCP for Blender" (was blender-mcp) |
|---|---|---|
| Run Python | `execute_blender_code` | `execute_blender_code` (older: `execute_code`) |
| See the result | `get_screenshot_of_area_as_image`, `get_screenshot_of_window_as_image`, `render_viewport_to_path` | `look`, whose `frames` view shows an animation strip (older: `get_viewport_screenshot`) |
| Connect Claude Code | Add-on from lab.blender.org/mcp-server | `claude mcp add blender uvx mcp-for-blender`, then start it from the 3D View sidebar |

Neither has keyframe tools, so animation goes through Python.

1. Build the `.glb` with `motion.py`.
2. Import it and report what arrived:

```python
import bpy
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=r"C:\path\clip.glb")
rig = next(o for o in set(bpy.data.objects) - before if o.type == "ARMATURE")
act = rig.animation_data.action
scene = bpy.context.scene
scene.render.fps = 30
scene.frame_start, scene.frame_end = (round(v) for v in act.frame_range)
print(rig.name, act.name, scene.frame_start, scene.frame_end, [b.name for b in rig.pose.bones])
```

   Set the scene to the clip's frame rate **before** importing if it is not 30, or the keys land on fractions.
3. Look at the key frames: `scene.frame_set(f)`, then the picture tool.
4. Move it to the user's rig if they have one in the file: match the rest pose, add Copy Rotation constraints from matching bones (and Copy Location on the hips), bake with `bpy.ops.nla.bake`, then remove the constraints. If the target is in Unreal, skip this and retarget there.
5. Add what the script has no bones for, such as face, hair and cape, with `pose_bone.keyframe_insert(...)`. That call works in every version. To edit curves in Blender 5, go through the action's slot, because `action.fcurves` is gone:

```python
from bpy_extras import anim_utils
curves = anim_utils.action_get_channelbag_for_slot(act, rig.animation_data.action_slot).fcurves
```

6. Export only the rig and its mesh: FBX with `add_leaf_bones=False`, or `.glb`. To audit something made in Blender, export `.glb` and run `motion.py check` on it.

Safety: this runs any Python on the user's machine. Have them save the `.blend` first. The community server has a safe mode (`BLENDER_MCP_SAFE_MODE=1`) that still allows import and export.

## Unreal Engine 5.9

Epic ships its own server, the **Unreal MCP** plugin (`ModelContextProtocol`). Epic marks it Experimental. What is written here was run through it in 5.9.0.

**Connect (once).** Edit > Plugins: enable *Unreal MCP*, *Python Editor Script Plugin* and *All Toolsets*, then restart. The server starts with the editor, at `http://127.0.0.1:8000/mcp`. In the editor console, `ModelContextProtocol.GenerateClientConfig ClaudeCode` writes a `.mcp.json` into the project folder. Start Claude Code from there.

- No answer? The Output Log should say `Starting MCP server on port`. If it does not, run `ModelContextProtocol.StartServer`.
- Two editors need two ports. Start the second one with `-ModelContextProtocolPort=8001`.

**How its tools work.** You see four: `list_toolsets`, `describe_toolsets`, `describe_tools`, `call_tool`. Find a tool, read its arguments, then call it. The list is long. For a clip you need these:

| Job | Tool | Arguments |
|---|---|---|
| Nearly everything | `editor_toolset.toolsets.python_scripting.PythonScriptingTools.execute_python` | `{"script": {"content": "<python>"}}` |
| Import a clip, for a character with other bone names | `EditorToolset.SkeletalMeshToolset.ImportFile` | `{"folderPath": "/Game/Anim/Proto", "assetName": "SK_jab", "sourceFile": "C:/clips/jab.glb", "bReplaceExisting": false, "bSave": true}` |
| Find the window of an open sequence | `SceneCaptureToolset.SceneCaptureToolset.ListEditorViewports` | `{}` |
| Take a picture of it, here from the side | `SceneCaptureToolset.SceneCaptureToolset.CaptureEditorViewport` | `{"viewportId": "<from the list>", "captureTransform": {"translation": {"x": 540, "y": 30, "z": 95}, "rotation": {"pitch": 0, "yaw": 180, "roll": 0}}}` |

**Rules for `execute_python`** (all of them: `read_me` in the same toolset)
- Every call starts empty: names from the call before are gone.
- Imports at the top only. One inside a function is refused.
- Whatever would make the editor stand still is refused as well: `time.sleep`, `subprocess.run`, web requests.
- The value of the last line is what comes back. `print` only goes to the log.
- Not sure of a name in `unreal`? `search_symbols` and `get_symbol`, also in this toolset, show what this very editor has.
- The answer `Not run: the Unreal Editor is running a slow task` is no fault. Nothing has happened yet. Wait a few seconds, then send the same call again.
- Look whether an asset exists before you create it. For a name that is taken, Unreal can ask in a window, and the call then waits until somebody answers.
- Calls longer than about 2 minutes can time out in Claude Code.

**Steps**
1. Build the `.glb` and fix what the report names.
2. Find the character's skeletal mesh, if the user did not give its path:

```python
import unreal
registry = unreal.AssetRegistryHelpers.get_asset_registry()
meshes = registry.get_assets_by_class(unreal.TopLevelAssetPath("/Script/Engine", "SkeletalMesh"))
[str(mesh.package_name) for mesh in meshes if str(mesh.package_name).startswith("/Game/")]
```

3. **Put the clip on it.** With the bone names of Unreal's mannequins this is the whole job, root motion included. The first path is the `scripts` folder of this plugin:

```python
import sys
sys.path.append("C:/game-anim/scripts")
import to_unreal
to_unreal.report(["C:/clips/cross_punch.glb", "--mesh", "/Game/Characters/Hero/SKM_Hero", "--to", "/Game/Anim/Combat"])
```

   The answer says what was written, how far the character moves, and `read back`: how far Unreal is from the clip. `NOT DONE` comes with the reason. If the reason is a missing bone, go to step 4, otherwise to step 5.
4. **Another skeleton:** import the clip with `ImportFile`. The mesh, its skeleton and the sequence, `SK_jab_Anim`, land in `/Game/Anim/Proto/jab/SkeletalMeshes/`. `unreal.AnimationLibrary.get_sequence_length(seq)` should equal frames / fps. One frame long means the import failed: use the FBX route in [unreal.md](unreal.md#any-other-skeleton-import-and-retarget). Then retarget it with the [Python there](unreal.md#events-a-montage-and-a-retarget-from-python), and [look at the wrists again](unreal.md#look-at-the-wrists-again-on-your-character).
5. Add the hit window and the montage, with the same page. Read them back.
6. Offer the Blueprint hook-up. Show it before changing an existing Blueprint.
7. **Look at it.** Open the sequence, find it in the list of viewports by its `assetPath`, and take two or three pictures:

```python
import unreal
seq = unreal.load_asset("/Game/Anim/Combat/cross_punch")
unreal.get_editor_subsystem(unreal.AssetEditorSubsystem).open_editor_for_assets([seq])
```

   The clip plays on meanwhile. So the pictures show whether the character is whole and stands on the floor, but not a certain frame. For certain frames, write the sequence out (below) and look at the pictures of `motion.py check`. Close the window when you are done, with `close_all_editors_for_asset(seq)` of the same subsystem: Unreal 5.9 crashed when a script quit it with such a window open. How the move feels, only the user can say, so ask.

### Kimodo inside Unreal

Unreal 5.9 can run NVIDIA Kimodo in Sequencer, on the user's own character. Epic calls it GaiA and marks it Experimental; the plugins are *AnimGenOffline* and *Kimodo*. It takes target poses, so it can fill in the movement between the key poses of a clip without leaving the editor. Steps 1 and 2 below have been run in 5.9.0: every bone of the poses it stored sat where the clip has it. **No move has been generated with it yet by this set**, so go slowly from step 3 on and read every answer. The files from the `kimodo` skill are the other way, and they do not need the editor.

The user has to set it up:
- Enable both plugins and restart. Unreal then fetches about 66 Python packages into the project's `Intermediate` folder, PyTorch with its 3.3 GB among them. The first start takes several minutes (seen in 5.9).
- Enter their own Hugging Face token, with access to Llama 3 8B Instruct, in Editor Preferences > Plugins > Kimodo. That is for them to do: never ask for it. The first generation downloads about 18 GB more (docs).

Unreal brings its own guide for agents along, one part for the tool and one for Kimodo. Call `import animgenoffline_agent`, then `animgenoffline_agent.guide("")` or `animgenoffline_agent.guide("", "Kimodo")` for the list of sections, and put the name of one in the first quotes to read it. Go by it where it differs from this page.

1. Put the clip on their character, as above.
2. Hand over the key poses. Five are a good start, 20 are the most, and one sentence covers up to 10 seconds:

```python
import json
import unreal
clip = unreal.load_asset("/Game/Anim/Combat/cross_punch")
mesh = unreal.load_asset("/Game/Characters/Hero/SKM_Hero")
frames, fps, before = [0, 5, 8, 12, 28], 30, 30  # the key poses, the frame rate, and one second to get into the first pose
seconds = (before + frames[-1] + fps / 2) / fps
maker, off = unreal.get_editor_subsystem(unreal.AnimGenOfflineScriptingSubsystem), unreal.AnimGenOfflineCharacterFeature.DISABLED
sequence = maker.open_or_create_level_sequence("/Game/Anim/Proto/LS_cross_punch", fps, seconds)
section = maker.add_character(sequence, mesh, create_spline=off, setup_control_rig=off)
maker.set_section_options(section, json.dumps({"auto_generate_on_change": False}))  # or it can start by itself after every change
maker.set_section_duration(section, seconds)
maker.set_movement_source(section, unreal.AnimGenOfflineMovementSource.GENERATED_ANIMATION)  # or it stays on its spot
maker.set_anim_description(section, "A person in a fighting stance throws a hard right cross and returns to the stance.")
maker.set_pose_generator_properties(section, json.dumps({"NumVariations": 4}))
maker.add_target_pose_keys(section, [before + f for f in frames])
bones = json.loads(maker.get_targets(section))["bone_names"]
options = unreal.AnimPoseEvaluationOptions()
options.set_editor_property("optional_skeletal_mesh", mesh)
for f in frames:
    pose = unreal.AnimPoseExtensions.get_anim_pose_at_frame(clip, f, options)
    places = [unreal.AnimPoseExtensions.get_bone_pose(pose, bone, unreal.AnimPoseSpaces.WORLD) for bone in bones]
    maker.set_target_pose_bone_transforms(section, before + f, bones, places, [])
[section.get_path_name(), maker.get_generation_status(section)]
```

The answer gives the path of the section. In later calls, get it back with `section = unreal.find_object(None, path)`. Sending the block again puts a second character into the same sequence. To start over, take the first one out with `maker.remove_character(section)`.

3. Generate with `await maker.generate_animations_async([section], False, 90)` in a call of its own, then ask `get_generation_status` until its state is `idle`. Leave the quality at Medium or High, because at Low the poses are only approximated.
4. `get_target_errors` says how far the result is from each pose. `export_all_variations(section, "/Game/Anim/Proto/cross_punch_take", True)` makes one sequence per take. Export them to `.glb` and compare them with `scripts/kimodo.py best <folder> --clip clip.json`. Files like these are ranked, not repaired, so look at the wrists first.

**To audit something in their project:** write the sequence out, then run `motion.py check` on the file.

```python
import sys
import unreal
sys.path.append("C:/game-anim/scripts")
import to_unreal
to_unreal.write_glb(unreal.load_asset("/Game/Path/Sequence"), "C:/clips/out/sequence.glb")
```

`True` means the file is there. This works for every sequence, whoever made it. Read its events and root motion as well: `unreal.AnimationLibrary.get_animation_notify_events(seq)` and `is_root_motion_enabled(seq)`.

## A Llama model connected to Unreal 5.9

Llama cannot load Claude skills, but Unreal 5.9 has its own skill folder that any connected model can read: `<Project>/Skills/<name>/SKILL.md`. [llama/SKILL.md](../llama/SKILL.md) is this whole set rewritten for that: shorter, stricter, one step at a time.

**Install it** when the user asks, or gives their Unreal project folder. Create `<Project>/Skills/game-anim/` and copy in:
- `llama/SKILL.md`
- `scripts/motion.py`
- `scripts/to_unreal.py`
- the folder `references/examples/`

Unreal then lists it by itself, as `/Skills/Project/game-anim` (seen in 5.9).

**Connect the model.** Llama needs a program between it and Unreal that can call tools *and* run a terminal command, such as OpenCode, Cline or Kilo Code, pointed at `http://127.0.0.1:8000/mcp` (Streamable HTTP).
- Use a 70B Llama 3.3, Llama 4 or larger where possible. Meta's tool-calling guidance covers these; small ones often invent tools.
- Give it a long context. Local servers often default to a short one that silently drops the instructions. 32k tokens or more is a sensible start, with the same number in the client.
- Turn parallel tool calls off. Unreal runs one at a time.
- Enable only the toolsets needed (Editor Toolset) instead of All Toolsets. Fewer choices, fewer wrong ones.
- Start each animation in a fresh chat with: *"Read the game-anim skill, then follow it. Create: ..."* If it cannot find the skill, have it call `GetSkills` in `ToolsetRegistry.AgentSkillToolset` with `{"skillPaths": ["/Skills/Project/game-anim"]}`, or open `Skills/game-anim/SKILL.md` as a file.
- Llama 3.3 reads text only and cannot see the preview pictures. A person has to look at them.

**Good split:** let Claude or the user agree the brief, and let Llama do the building and importing. Local models follow exact steps better than they plan.
