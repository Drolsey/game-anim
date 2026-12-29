---
name: prompt
description: Rewrite a rough game animation prompt into a much better one for the tool it will be pasted into, such as text-to-motion models (Kimodo, HY-Motion), image or video generators for 2D sprites, video mocap, or an AI agent (Claude, Llama) working in Unreal Engine 5 or Blender. Use when the user pastes or describes an animation prompt and wants it improved, fixed, expanded or made clearer, asks why a generator gave a bad motion, or asks for a prompt for an animation. Produces text to copy, not the animation itself.
argument-hint: "[your animation prompt] [for which tool]"
---

# Improve an animation prompt

The user's prompt holds an intention and some words. Keep the intention, and replace the words with ones the target tool can act on.

Shared files are in `${CLAUDE_PLUGIN_ROOT}` (two folders above this file). Read `references/brief.md` (meaning and feel dictionary) and `references/generators.md` (what each kind of tool listens to).

## Steps

1. **Find the intention.** Complete "The player should feel ___, because the body ___." Keep anything distinctive the user wrote. Do not sand a strange idea into a standard one.
2. **Find the target tool.** If they did not name one and nothing in the conversation tells you, do not stop to ask. Give two versions: one for text-to-motion, one for an AI agent in their engine (Unreal if unknown). Say which is which.
3. **Find what is missing or fighting.** Usual faults: several actions in one prompt, feel words with no physical cause, no start or end pose, no statement of who moves first, instructions the tool cannot follow (frame numbers for a text-to-motion model), "no X" wording, and missing camera or loop rules for sprites.
4. **Rewrite for that tool**, within its limits. Better is rarely longer: a text-to-motion prompt over its word limit is worse than the original.
5. **Split when needed.** Several actions become several prompts, each able to stand alone, with the end pose of one matching the start of the next. The hits of a combo that the player clicks through are different: each prompt starts in the same stance and ends back in it, because the player may stop after any hit.
6. **Move what the tool cannot do into edit notes:** frame budget, hit window, loop closing, cancel point. Numbers come from `references/playbook.md`.

## Answer in this shape

**What I understood:** one sentence, the feeling and its cause.

**Prompt for <tool>** in a code block, ready to paste. One block per clip.

**After generating:** a few short lines with the timing and events to apply, and the one thing to look at first in the result. Leave this out when the tool takes frame numbers directly.

**What changed:** two to four lines, each an original weakness and the reason for the fix, so their next prompt starts better.

**I assumed:** only the guesses that would change the motion.

Offer a second version only if there is a truly different reading of the request. Do not give a menu of near-copies.

## When a result came out wrong

Ask for, or look at, the result, then match the fault to its cause before rewriting:

| They got | Usual cause | Change |
|---|---|---|
| Floaty, weak hit | No wind-up, no weight, no ending stated | Name the step, the drop of the hips and the pose after contact |
| A blend of several moves | More than one action | Split it |
| Ignored details | Too long, or outside what the model knows | Cut to the main action, use plainer movement words |
| Wrong mood | Emotion word the model does not support | Describe the posture that shows the mood |
| Sprite drifts or changes size | Camera and framing not locked | Fix framing, size, background and a matching last pose |
| Does not loop | The model cannot make loops | Generate longer, cut one cycle, close it in an editor |
