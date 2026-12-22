# Getting the animation into Unreal Engine 5

Facts marked (docs) are from Epic's documentation for UE 5.8-5.9. The code has not been run against every engine version, so test it on one clip first.

## Import and retarget

1. Drag the `.glb` into the Content Browser, or import it through the connection ([connections.md](connections.md)). You get a skeletal mesh, a skeleton and an animation sequence.
2. Bone names match the Unreal mannequin, but the rest pose is a T-pose and the joint axes differ. **Retarget it, do not assign the mannequin skeleton directly.** Right-click the sequence > Retarget Animations, with the imported mesh as source and your character as target. If it is off, build an IK Rig for each and an IK Retargeter, and match the T-pose to your character's rest pose there.
3. Each hand has three bones per finger, `thumb_01_l` to `pinky_03_r`, named like the mannequin's. The mannequin's own `*_metacarpal_*` bones have no partner and stay at rest. Clips made before version 1.5 have a skeleton without fingers, so let a new clip bring its own skeleton instead of choosing an older one.
4. `weapon_l` and `weapon_r` sit under the hands and turn with the grip. In the `.glb` their Z axis runs along the blade. Map them to your character's weapon bones, or use them to line up a socket.
5. Unreal does not import `.bvh` files. For takes from Kimodo, `scripts/kimodo.py best` writes a `.glb` with these same bones.
6. If the import looks wrong (one-frame clips and missing bones have been reported in some versions), go through Blender:

```
blender -b --python-expr "import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath='clip.glb'); bpy.ops.export_scene.fbx(filepath='clip.fbx', add_leaf_bones=False)"
```

Unreal expects FBX 2020.2 (docs).

## Look at the wrists again on your character

A clip can leave here with good wrists and lose them on the way to another skeleton.

1. **Measure the retargeted sequence.** Export it as `.glb` (next section). Run `python scripts/motion.py check file.glb -o out` on it and on the original `.glb`, and compare the two reports. The script knows the mannequin's bone names. If the new one has a fault that the original does not have, such as OVER-TURNED HAND, first match the two rest poses in the IK Retargeter, hands included. Compare the hand rows of the two sheets as well, because a hand that is only 40 degrees off passes every check.
2. **Twist bones** (`lowerarm_twist_01_l` and its kind) stay at rest in a normal retarget (docs). Clips from this set can live with that, because the forearm bone makes most of the turn itself. The wrist is left with 26 degrees at most in the examples, and 59 in the shove. On the mesh of the UEFN mannequin the skin at the base of the hand then keeps 95% of its area (measured outside Unreal).
3. **Motion capture** can leave the whole turn to the hand bone, up to 130 degrees, and then the base of the hand is squeezed. Soft skin shows it sooner than a mannequin. There are two cures. Use one of them, not both:
   - Unreal 5.9 has a retarget op for it, **Twist Chains**, in the experimental plugin `RelativeIKOp`. Put it after FK Chains in the IK Retargeter. It finds the twist bones by name and spreads the turn over them (docs, not tried yet).
   - Epic's Manny does it while the game runs, with the post-process Animation Blueprint `ABP_Manny_PostProcess` ([forum](https://forums.unrealengine.com/t/manny-twist-bones-how/1906562)). Check what your own character has. In the UEFN mannequin's we found nothing for twist (5.9).

## Getting a clip out, to audit it

- Unreal: right-click the Animation Sequence > Asset Actions > Export, and choose `.glb`. Keep "Export Vertex Skin Weights" on (docs).
- Blender, for an FBX or BVH file (use `import_anim.bvh` for BVH):

```
blender -b --python-expr "import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.fbx(filepath='clip.fbx'); bpy.ops.export_scene.gltf(filepath='clip.glb', export_format='GLB')"
```

## Events and root motion from Python

Run in the editor. The function names are from Epic's Python API (docs). Times are in seconds: frame / fps.

```python
import unreal
lib = unreal.AnimationLibrary
seq = unreal.load_asset("/Game/Anim/greatsword_heavy")
lib.set_root_motion_enabled(seq, True)
lib.add_animation_notify_track(seq, "Combat")
hit = unreal.load_class(None, "/Game/Anim/ANS_HitWindow.ANS_HitWindow_C")   # your AnimNotifyState blueprint
lib.add_animation_notify_state_event(seq, "Combat", 14 / 30, 3 / 30, hit)   # start, duration
unreal.EditorAssetLibrary.save_loaded_asset(seq)
```

## Choices that decide how it feels in the game

**Attacks and one-shot actions: a Montage**
- Sections for combo steps (docs). One section per swing, linked at run time when the player presses again.
- When the player stops after one hit, stop the montage as well. If the stance only blends over it, the rest of the combo plays on underneath, and its root motion keeps walking the character forward (seen in 5.9).
- A **Notify State** for the hit window, the combo window and the cancel window. A single notify is only a moment, and a slow frame can step over it.
- Set Montage Tick Type to **Branching Point** for notifies that change gameplay. It is frame-accurate; the default Queued is cheaper and slightly late (docs).
- Short blend in for player attacks (0.05-0.1 s). A long one hides the wind-up. Blend out 0.15-0.25 s.
- Start the hit trace from the weapon's last position to its current one, not just where it is now.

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
