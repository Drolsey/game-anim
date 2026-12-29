# Getting the animation into Unreal Engine 5

What is written here was tried in UE 5.9. Facts marked (docs) are from Epic's documentation only. Other engine versions can differ, so test one clip first.

## Onto a mannequin: one line

Does the character have the bone names of Unreal's own mannequins (UEFN, Manny, Quinn, UE4, MetaHuman)? Then `scripts/to_unreal.py` writes the clip straight onto it. There is nothing to import or to retarget, and the wrists, fists and feet stay as you made them. All 23 examples were put onto the UEFN, Manny, Quinn and UE4 mannequins and read back out of Unreal: every bone sat within 0.2 cm and 0.2 degrees of its place, on every frame.

1. Edit > Plugins: turn on *Python Editor Script Plugin*, and restart if Unreal asks for it.
2. Type this into the console at the bottom of the editor, with full paths. For the path of the mesh, right-click the character's skeletal mesh > Copy Reference.

```
py "C:/game-anim/scripts/to_unreal.py" "C:/clips/cross_punch.glb" --mesh /Game/Characters/Hero/SKM_Hero --to /Game/Anim/Combat
```

3. Read the Output Log. It says what was written, how far the character moves, and `read back`: how far Unreal is from the clip. It also says why, if it did nothing.

Several files, or `C:/clips/*.glb`, go in one line. `--prefix AS_` goes in front of the names. `--export C:/out` writes the result as a `.glb` too, for `motion.py check`.

After a change, run the same line again. The sequence is written over, so its events and your montages stay. That only happens to sequences this script made itself: anything else of that name stays as it is, and the script says so.

What you get:
- An Animation Sequence on the character's own skeleton, with root motion switched on if the clip travels. Longer or shorter legs take longer or shorter steps, and the soles stay on the floor. A leg in the air keeps the angles of the clip, so a kick stretches out as far as you made it.
- **The frame rate of the clip**, also if the project runs at another one.
- **A weapon** belongs on the bone `weapon_r` (or `weapon_l`). The script puts that bone in the middle of the fist and turns it with the grip, so a sword tilts in the hand the way the clip has it. Attach the mesh there with location 0, if its pivot is in the middle of the grip. The blade runs along the Z axis of the bone, towards the thumb (on `weapon_l` that is minus Z). Manny, Quinn and the UE4 mannequin have no weapon bones. Give their `hand_r` a socket in the middle of the fist. The sword then keeps one angle in the hand.
- **Palm bones** (`*_metacarpal_*`) and **twist bones** go along with the hand and the arm.
- **A clip for this one body.** Manny and Quinn share a skeleton, so each of them can also play the clip of the other. Then the feet stand up to 1 cm too high or too low and up to 3 cm beside their place, and the second hand is up to 5 cm off a long weapon (measured on Quinn). If that shows, write the clip once for each of them, into two folders.

## Any other skeleton: import and retarget

1. Drag the `.glb` into the Content Browser, or import it through the connection ([connections.md](connections.md)). You get a skeletal mesh, a skeleton, a physics asset and the sequence, `<clip>_Anim`. The next clip can use the same skeleton: choose it in the import window. Clips made before version 1.5 have no fingers, so do not mix those with newer ones.
2. The bone names match Unreal's mannequins, but the rest pose is a T-pose and the joint axes differ. **Retarget it, do not assign another skeleton directly.** Right-click the sequence > Retarget Animations, with the imported mesh as source and your character as target. Unreal 5.9 knows these bone names and sets up both sides by itself.
3. If you build the IK Retargeter yourself, align the rest poses *chain to chain*. With *mesh to mesh*, or without aligning, the hands came out turned round.
4. **Switch root motion on.** It is off after an import and after a retarget: tick Enable Root Motion in the sequence, or use the Python below.
5. **When the clip changes,** import it again under the same name and retarget it again. A montage goes on with the new version. Put events on the imported sequence: there they survive the import, and every retarget takes them along. Events that are only on the result are gone after the next one (seen in 5.9).
6. `weapon_l` and `weapon_r` sit under the hands and turn with the grip. In the imported clip the blade runs along their Y axis. Map them to your character's weapon bones, or use them to line up a socket.
7. **Keep to the frame rate of the project, 30 as a rule** (Project Settings > Animation > Default Frame Rate). Unreal plays a new sequence at that rate, whatever the file has. In 5.9 a clip of 60 fps lost every second frame in the import, and a sequence whose length does not fit the rate can crash the editor.
8. Unreal does not import `.bvh` files. For takes from Kimodo, `scripts/kimodo.py best` writes a `.glb` with these same bones.
9. If the import looks wrong (one-frame clips and missing bones have been reported in some versions), go through Blender:

```
blender -b --python-expr "import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath='clip.glb'); bpy.ops.export_scene.fbx(filepath='clip.fbx', add_leaf_bones=False)"
```

Unreal expects FBX 2020.2 (docs).

What to expect: retargeted to the UEFN mannequin, the moves came out right, but the hands hung about 12 degrees further to the palm, joints sat up to 10 cm from where the direct way puts them, and the weapon bone was off by 22 to 44 degrees. So use the direct way where the bone names allow it.

## Look at the wrists again on your character

A clip can leave here with good wrists and lose them on the way to another skeleton.

1. **Measure the sequence in Unreal.** Export it as `.glb` (next section). Run `python scripts/motion.py check file.glb -o out` on it and on the original `.glb`, and compare the two reports. The script knows the mannequin's bone names. Written straight onto the character, the wrist numbers come back within 3 degrees. After a retarget, up to 12 degrees more to the palm is normal, because mannequins rest with hands that hang down a little. A fault that the original does not have, such as OVER-TURNED HAND, means that the two rest poses do not match: align them in the IK Retargeter, hands included. Compare the hand rows of the two sheets as well, because a hand that is only 40 degrees off passes every check.
2. **Twist bones** (`lowerarm_twist_01_l` and its kind) stay at rest in a normal retarget (docs). Clips from this set can live with that, because the forearm bone makes most of the turn itself. The wrist is left with 26 degrees at most in the examples, and 59 in the shove. On the mesh of the UEFN mannequin the skin at the base of the hand then keeps 95% of its area (measured outside Unreal).
3. **Motion capture** can leave the whole turn to the hand bone, up to 130 degrees, and then the base of the hand is squeezed. Soft skin shows it sooner than a mannequin. There are two cures. Use one of them, not both:
   - Unreal 5.9 has a retarget op for it, **Twist Chains**, in the experimental plugin `RelativeIKOp`. Put it after FK Chains in the IK Retargeter. It finds the twist bones by name and spreads the turn over them (docs, not tried). It needs a mesh whose forearm hangs on its twist bones. On the UEFN mannequin nearly all of that skin hangs on `lowerarm` itself, so there it has little to work with (measured).
   - Epic's Manny does it while the game runs, with the post-process Animation Blueprint `ABP_Manny_PostProcess` ([forum](https://forums.unrealengine.com/t/manny-twist-bones-how/1906562)). Check what your own character has. In the UEFN mannequin's we found nothing for twist (5.9).

## Getting a clip out, to audit it

- Unreal: right-click the Animation Sequence > Asset Actions > Export, and choose `.glb`. Keep "Export Vertex Skin Weights" on (docs).
- Blender, for an FBX or BVH file (use `import_anim.bvh` for BVH):

```
blender -b --python-expr "import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.fbx(filepath='clip.fbx'); bpy.ops.export_scene.gltf(filepath='clip.glb', export_format='GLB')"
```

## Events, a montage and a retarget from Python

For the console (`py "C:/file.py"`) or for a connected model. All three have been run in 5.9. Put in your own paths.

**A hit window.** Times are in seconds: frame / fps. This is the window of the cross, frames 7 to 10.

```python
import unreal
lib = unreal.AnimationLibrary
seq = unreal.load_asset("/Game/Anim/Combat/cross_punch")
window = unreal.load_class(None, "/Game/Anim/ANS_HitWindow.ANS_HitWindow_C")  # a Blueprint of yours, made from Anim Notify State
track = "HitWindow"  # a track of its own, so that a second run replaces the event
if track in [str(name) for name in lib.get_animation_notify_track_names(seq)]:
    lib.remove_animation_notify_events_by_track(seq, track)
else:
    lib.add_animation_notify_track(seq, track)
lib.add_animation_notify_state_event(seq, track, 7 / 30, 3 / 30, window)  # start, duration
unreal.EditorAssetLibrary.save_loaded_asset(seq)
[[lib.get_anim_notify_event_trigger_time(e), lib.get_anim_notify_event_duration(e)] for e in lib.get_animation_notify_events(seq)]
```

**A montage.** Unreal gives a new one 0.25 s of blend on both ends, which hides the wind-up of a fast attack.

```python
import unreal
folder, name = "/Game/Anim/Combat", "AM_cross_punch"
seq = unreal.load_asset(folder + "/cross_punch")
if unreal.EditorAssetLibrary.does_asset_exist(f"{folder}/{name}"):
    montage = unreal.load_asset(f"{folder}/{name}")
else:
    factory = unreal.AnimMontageFactory()
    factory.set_editor_property("target_skeleton", seq.get_editor_property("skeleton"))
    factory.set_editor_property("source_animation", seq)
    montage = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.AnimMontage, factory)
for end, seconds in (("blend_in", 0.08), ("blend_out", 0.2)):
    blend = montage.get_editor_property(end)
    blend.set_editor_property("blend_time", seconds)
    montage.set_editor_property(end, blend)
unreal.EditorAssetLibrary.save_loaded_asset(montage)
montage.get_play_length()
```

**A retarget** of an imported clip, for a character with other bone names. It does what the *Retarget Animations* window does, then switches root motion on. The rigs and the retargeter are made for the first clip, and later clips use them again.

```python
import unreal
clip = "/Game/Anim/Proto/jab/SkeletalMeshes/SK_jab"
hero = "/Game/Characters/Hero/SKM_Hero"
folder = "/Game/Anim/Retarget"
tools, assets, batch = unreal.AssetToolsHelpers.get_asset_tools(), unreal.EditorAssetLibrary, unreal.IKRetargetBatchOperation
source, target = unreal.load_asset(clip), unreal.load_asset(hero)
if assets.does_asset_exist(folder + "/RTG_clip_hero"):
    way = unreal.load_asset(folder + "/RTG_clip_hero")
else:
    way = tools.create_asset("RTG_clip_hero", folder, unreal.IKRetargeter, unreal.IKRetargetFactory())
    rigs = [tools.create_asset(name, folder, unreal.IKRigDefinition, unreal.IKRigDefinitionFactory()) for name in ("IK_clip", "IK_hero")]
    batch.auto_generate_retarget_assets(source, target, rigs[0], rigs[1], way)
made = batch.duplicate_and_retarget([assets.find_asset_data(clip + "_Anim")], source, target, way, suffix="_hero", target_path=folder, overwrite_existing_files=True)
seq = unreal.load_asset(str(made[0].package_name))
unreal.AnimationLibrary.set_root_motion_enabled(seq, True)
assets.save_directory(folder)
[seq.get_path_name(), unreal.AnimationLibrary.get_sequence_length(seq)]
```

## Choices that decide how it feels in the game

**Attacks and one-shot actions: a Montage**
- A **Notify State** for the hit window, the combo window and the cancel window. A single notify is only a moment, and a slow frame can step over it.
- Set Montage Tick Type to **Branching Point** for notifies that change gameplay. It is frame-accurate; the default Queued is cheaper and slightly late (docs).
- Short blend in for player attacks (0.05-0.1 s). A long one hides the wind-up. Blend out 0.15-0.25 s. Clips of this set fit both: their root waits meanwhile, so the feet do not slide.
- Start the hit trace from the weapon's last position to its current one, not just where it is now.

**A combo: one Montage per hit**
- Do not make one montage with a section per hit and jump between them. A section that is cut off there ends in the middle of the next wind-up, and it starts with the old arm still out ([why](strikes.md#combos)). It also has to be stopped by hand when the player stops, or the rest plays on under the stance and its root motion keeps walking the character forward (seen in 5.9).
- A click after the frame `next` of the hit that is playing: play the next montage from its start, with a blend in of 0.12 s. In the same slot group it stops the old one by itself (docs), which fades out meanwhile.
- A click before `next`: ignore it, or keep it and play the next hit on that frame. Never start a hit earlier, because the hit before has not landed or its arm is still out.
- No click: do nothing. The montage runs out and ends on guard, or in the stance. Start with hit 1 again when nothing has been clicked for about a second after that.
- From the same frame on, a dodge or a block may take over too.
- Keep hit times, `next` times and montages in one table or data asset, one row per hit. The builder prints the numbers under `=== the combo`.
- Two hands on one weapon: a fade moves each arm by itself, so for 2 or 3 frames the second hand is a few cm off the handle. A Two Bone IK node from that hand to the weapon closes the gap.

**Root motion**
- Turn on Enable Root Motion per sequence. The character only moves if the *root bone* moves (docs).
- If the clip travels but the character stays put, look at the order of its tracks. Unreal reads root motion only when the root bone's track comes first, and with another bone in front it finds no movement at all (seen in 5.9). The `.glb` files of this set start with the root. A script that writes tracks itself has to do the same.
- "Root Motion from Montages Only" is the usual choice: attacks drive the capsule, locomotion stays with the movement component.
- While walking, vertical root motion is ignored. Use Flying mode for climbs and vaults (docs).
- In multiplayer, replicate the Play Montage call yourself (docs).

**Motion Warping**, to land the hit on the target
- Needs the plugin, root motion on, and a Motion Warping notify state in the montage. Start the window early in the move and end it at contact. The target name must match the one set in Blueprint (docs).

**Locomotion**
- Blend Space: simplest. Feed it speed and direction, and author each clip at the speed you place it at.
- Motion Matching: Epic's current sample uses it. It needs root motion clips and more of them: loops, starts, stops, turns and pivots (docs). Worth it for realistic third person, heavy for a small game.
- Leave Z motion, foot IK and slope lean to the Animation Blueprint.

## When this session is connected to Unreal or Blender

Use [connections.md](connections.md): Epic's Unreal MCP in 5.9, Blender MCP, and a Llama model working in the project. On Unreal 5.4-5.7, which have no built-in server, community servers exist, such as [GenOrca/unreal-mcp](https://github.com/GenOrca/unreal-mcp) (5.6+) and [ue-mcp](https://ue-mcp.com/docs/getting-started) (5.4+).
