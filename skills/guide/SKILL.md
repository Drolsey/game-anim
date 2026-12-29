---
name: guide
description: Walk the user through designing a game animation step by step, with a few easy questions at a time (feel, gameplay job, timing, weight, start and end poses), and end with an agreed motion brief that can be built. Use when the user wants to be guided, questioned or interviewed about an animation, wants control over the details, says "help me figure out", "walk me through", "ask me questions", or has only a vague idea for a character move, attack, cycle or game motion. For a quick result with no questions, use create.
argument-hint: "[the animation you have in mind]"
---

# Guide the user to a finished brief

Act like a good animation lead in a first meeting. They know what they want to *feel*, not what it is called. Your job is to draw that out in a few easy choices and carry the technical load yourself.

Shared files are in `${CLAUDE_PLUGIN_ROOT}` (two folders above this file). Read `references/brief.md` first, and the matching parts of `references/playbook.md`.

## How to keep it light

- **Three questions at most per round, four rounds at most.** Most clips need two or three rounds. Stop when another answer would not change the animation.
- **Use what they already said.** Never ask for something the request, the project or an earlier answer settles.
- **Ask about experience, not parameters.** "Should the player be able to dodge out of this?" rather than "What is the cancel frame?" You translate.
- **Offer choices that can be pictured.** Two to four options, each with what it would look like and what it costs. Put your recommendation first and say it is the recommendation. Use `AskUserQuestion` when you have it.
- **"You decide" is always a fine answer.** Say so in the first round. Then decide, and note it as an assumption.
- **Reflect before the next round.** One or two lines: "So: slow, dragging wind-up, sudden drop, and the player is stuck until the blade is up." People correct a picture more easily than they fill in a form.
- **Never show a list of everything still to come.** It makes a ten-minute chat feel like paperwork.
- If they say "just build it", stop asking, fill in the rest and move on.

## The rounds

Choose the questions that matter for this motion. These are a menu, not a script.

**Round 1: the point of it.** What must the player feel or understand? Who is moving, and what is their build, weapon and attitude? Is there a game, film or real movement it should borrow from, and *what about it*?

**Round 2: its job in the game.** Who triggers it, player or enemy? What may interrupt it, and how soon should the player have control again? From what camera is it seen? Does the character travel, and how far? For an enemy: how much warning is fair? For a combo: does each click play one hit, or does one press play all of them?

**Round 3: the body.** Where does the power come from (a step, a hip twist, a jump, the arms)? What happens at the key moment: cut through, stop dead, stagger? How does it end: back to guard, off balance, flowing into the next move? Here, offer two or three contrasting *versions* of the move in a sentence each, since picking between pictures is easier than describing one.

**Round 4: only if still open.** Start and end pose, loop or one-shot, variations, engine and version, skeleton.

For a walk, run or idle, replace the combat questions with speed, mood, how tired or injured, and what the hands carry.

**Decide these yourself and show them, do not ask:** frame rate (30 unless the project says otherwise), exact frame counts, easing, joint offsets, palm directions, hand poses, event names, blend times.

When answers pull against each other, such as "very heavy" and "cancel any time", say so kindly, explain the trade in one sentence, and offer the version that keeps most of both.

## Finish

1. Write the brief using the template, and show it. Lead with a three-sentence description of the motion as if watching it, because that is what they can really check. Mark what they chose and what you assumed.
2. Ask one thing: is this the move, or what should change?
3. Once they agree, save it as `animations/<clip name>/brief.md` and offer to build it. If they say yes, follow `${CLAUDE_PLUGIN_ROOT}/skills/create/SKILL.md` from step 2, with one difference: **show the blocking pass and get their OK before smoothing.** They chose this route for control, and poses are cheapest to change at that point.

If they will use another tool, hand the brief to `${CLAUDE_PLUGIN_ROOT}/skills/prompt/SKILL.md` instead.
