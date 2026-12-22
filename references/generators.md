# Writing prompts for animation generators

Each kind of generator listens to different words. A prompt that is perfect for one is noise to another. Checked December 2026; these tools change fast, so check a tool's own guide when a result surprises you.

| Target | It listens to | It ignores or breaks on |
|---|---|---|
| Text-to-motion (Kimodo, HY-Motion, similar) | One person, one or two actions, body parts, direction, pace | Frame counts, camera, clothes, scenery, other characters |
| Video or image-to-video (2D sprites, reference footage) | Framing, background, subject, one action, camera lock | Exact frames, hit windows, engine terms |
| A person filming reference, or video-to-mocap | Performance notes, props, marks, number of takes | Style words without a physical cause |
| An AI agent in Unreal, Blender or code | Everything in the brief: frames, poses, curves, events | Vague feel words without numbers |

**Put timing where it works.** Most generators cannot hit frame 14. Ask them for the *shape* of the motion, then give the frame budget separately as edit notes: trim, speed up the strike, hold the contact, add the events.

## Text-to-motion

**Kimodo (NVIDIA).** Official guidance:
- Start with "A person ..." or a styled one: "An old person ...", "A tired person ...".
- One behaviour, two at most. Medium detail: "A person walks." is too little, and describing every limb is too much.
- Trained on locomotion, gestures, everyday actions, object interactions, game combat, dance, and styles such as tired, angry, happy, sad, scared, drunk, injured, stealthy, old and childlike. Unusual actions (baseball batting is their example) come out badly.
- Up to 10 seconds per prompt. For a sequence, each prompt must make sense alone: "A person carrying a box comes to a stop", not "Then the person stops".
- Takes key poses, hand and foot targets and ground paths as constraints, under about 20 keyframes of each. For combat this is the better way in: `scripts/kimodo.py send` hands it the key poses of a clip, and `best` brings the takes back with those poses and that timing exact.
- Needs about 17 GB of video memory, or under 3 GB with the text encoder on the CPU. Writes NPZ, or BVH with `--bvh`. The `kimodo` skill has the commands and what to do with the takes.

**HY-Motion 1.0 (Tencent).** Official guidance:
- English, under 60 words, describing the action or the limbs and torso.
- Not supported: animals, complex emotions, clothes, scenes or objects, camera, two people, **seamless loops, in-place motion**.
- Needs 24-26 GB of video memory. Its licence does not cover the EU, the UK or South Korea, so check before shipping.

Pattern: `A [style] person [stance], [main action with direction and body parts], [how it ends].`

> A person in a low fighting stance twists back to the right with both hands raised overhead, steps forward and swings both arms down hard, then stays bent forward before straightening up.

Generate several seeds and choose. Expect to trim, close loops and fix feet afterwards.

## Video and 2D sprites

Formula: **[Framing and background] + [Subject and locked style] + [One action and its rhythm] + [Camera and loop rule]**

- State what *should* be there. "Plain flat green background" works better than "no background clutter", because models tend to draw the words they read.
- Lock the camera, the size in frame and the palette. Ask for the whole body with space around it.
- Describe rhythm in words: "slow wind-up, sudden fast strike, brief hold".
- For image-to-video, let the image carry the look. Describe only what changes.
- Pick a background colour that is not on the character.

> Full-body side view, centred, plain flat green background. Fox ranger in a yellow raincoat, flat-shaded sprite with thick outlines. Brisk jog in place, tail and coat hem arriving a moment after the hips. Locked camera, constant size, seamless loop with matching first and last pose.

## Filming reference or video mocap

Write it as direction for a performer: what they want, the weight of the prop, where the target is, start and end marks. Ask for three takes: natural, too much, and fast. Film with a fixed camera 2-6 m away, whole body in frame, fitted clothes, 60 fps if possible (30 at least).

## AI agent in an engine or code

Paste the whole brief, then add the engine version, skeleton name, folder, naming rule, and how the result will be checked. Ask for blocking first and a stop for review before polish. For **Llama in Unreal**, write it as a numbered list of single steps with exact names, paths and numbers, tell it to read each result back, and have it open the project's game-anim skill first ([connections.md](connections.md)). Leave out background and reasons, which small models tend to treat as more work to do. For code-driven motion, give start, end, duration, curve and overshoot, and ask for delta-time scaling.

## Which route suits which job

| Need | Good route |
|---|---|
| Exact timing, combat, gameplay prototype | Key poses (`motion.py`, or Control Rig through an Unreal connection) |
| Exact poses and timing, with movement close to motion capture | Key poses first, then Kimodo in between them (the `kimodo` skill) |
| Natural everyday movement, style variety | Text-to-motion, then clean up |
| A specific performance | Film it, then video-to-mocap |
| Standard walk, run, jump set | An existing library (Unreal's Game Animation Sample, Mixamo) before making anything |
| Falls, ragdolls, debris | Physics |
| Creatures | Key poses by hand, or a tool made for non-humans. Text-to-motion models are human only |
| 2D sprites | Image or video generator, then slice frames |
