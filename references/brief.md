# The motion brief

Every tool in this set works from the same one-page brief. It exists because people describe animations by *feel* ("heavy", "snappy", "cocky") while software needs *numbers and poses*. The brief is where one becomes the other, in a form the user can check before anything is built.

## Getting the meaning out of a request

Work through the user's words in this order.

1. **Name the feeling and its cause.** Finish this sentence: "The player should feel ___, because the body ___." *Heavy slash* becomes "The player should feel committed, because the body has to drag the sword round and then catch itself." If the second half is vague, the animation will be too.
2. **Sort the words.**
   - Verbs are the action. More than one main verb usually means more than one clip.
   - *Combo*, or "three hits": who decides if the next one comes? The player, with a click: one clip per hit, each a finished move ([strikes.md](strikes.md#combos)). Nobody, because it always plays to its end (an enemy, a finisher, a cutscene): one clip.
   - Adjectives and adverbs are feel. Look them up in the dictionary below.
   - Nouns set mass, reach and proportions (greatsword, old knight, goblin).
   - Comparisons ("like Dark Souls", "like a boxer") borrow *one quality*, rarely everything. Decide which: the commitment, the timing, the stance, the silhouette.
3. **Find the job in the game.** The same slash is a different animation as a player's light attack, a boss's telegraph, or a cutscene beat. This decides the timing budget more than any adjective does.
4. **Look for a contradiction and solve it on purpose.** The common one is "heavy but responsive". Both are possible because they live in different phases: visible movement within 2 frames of the press, weight in the follow-through, and an early cancel point.
5. **Mark every guess.** Anything the user did not say but that changes the result is an assumption. Show it as one so they can correct it in a word.

## Feel dictionary

Translate feel words into settings. Combine rows when several words apply. Where two rows disagree, the gameplay job decides.

| Word | What the body does | Settings to change |
|---|---|---|
| heavy, weighty, powerful | Hips move first and drop, the object lags, the body has to catch itself | Longer wind-up; hips already driving forward while the hands are still back; hips drop 8-15 cm; slow settle of 8 or more frames; swing starts slow and ends fast, and its last 3-5 frames stay as quick as in a light move |
| light, quick, nimble | Small wind-up, weight on the toes, little settling | Short startup; hips drop under 5 cm; parts offset by 1 frame; recover in under 8 frames |
| snappy, crisp, punchy | Strong held poses with very few frames between them | 3 frames from wind-up to contact, with the hand still back one frame before it ([strikes.md](strikes.md)); hold the contact pose 2 frames; no even spacing |
| smooth, fluid, graceful | Curved paths, no full stops, each part finishes after the last | Arcs on every hand path; palms that turn over on the way; offsets of 2-4 frames; long ease-out; no holds |
| brutal, savage, feral | Over-commits, loses balance, uses the whole torso | Chest lean 30-45 degrees; overshoot then stumble; head leads toward the target; uneven rhythm |
| precise, disciplined, elite | No wasted motion, stable head, returns to the exact guard | Head level through the action; narrow paths; clean stop; symmetrical recovery |
| cocky, playful | Relaxed shoulders, extra flourish after the work is done | Flourish only in the cancelable recovery; weight on one hip; head tilt |
| tired, wounded, old | Gravity wins; movement starts late and stops early | Chest lean 10-20 degrees; head drops; shorter steps; unequal left/right timing; slow rises, fast drops |
| scared, cautious | Weight stays back, limbs stay close, eyes lead | Hips behind the feet; hands within 30 cm of the chest; head turns 3-5 frames before the body |
| menacing, dominant | Slow, level and unhurried, then suddenly fast | Long still hold before the action; level head; big contrast between slow and fast |
| floaty (usually a complaint) | Even spacing, no contact, no weight change | Cut frames around contact; accelerate into it; drop the hips on landing |
| stiff, robotic (complaint) | The hands keep one angle, all parts start and stop together, left mirrors right | Look at the arms first ([joints.md](joints.md)): aim the palms so that the forearms turn, let the wrists give, and use the fingers. Then let the shoulders and hips tip, offset hips, chest, head and hands, keep the hips moving while they turn round, break the symmetry and add settle |
| sluggish (complaint) | Nothing visible happens after the press | Move the first visible change to frame 1-2; cut startup; add an earlier cancel |

A word that is not here: ask what the *hips, spacing and settle* would do for that feeling, then write it the same way.

## The template

Keep it to about one screen. Leave out lines that do not apply.

```markdown
# <clip name>
**Feel:** The player should feel ___, because the body ___.
**Job:** <player light attack / enemy telegraph / locomotion loop / ...>, seen from <camera>
**Character:** <build, weapon or prop, its weight, attitude>
**Clips:** <atomic clips, e.g. start / loop / end, or one per hit of a combo, or one clip>

**Timing** (<fps> fps, <total> frames, <ms>)
| Phase | Frames | ms | What happens |
|---|---|---|---|

**Key poses**
| Frame | Pose | Hips and weight | Feet | Hands (place, palm, fingers) / weapon | Head / eyes |
|---|---|---|---|---|---|

**Order of force:** <e.g. back foot, hips, chest, arm, blade>
**Connects to:** starts from <pose>, ends in <pose>, cancelable from frame <n> into <moves>, next hit from frame <n>
**Engine:** root motion <yes/no, distance>, loop <yes/no>, events <name at frame>
**Assumed:** <each guess, so it can be corrected>
**Reference:** <what to film or watch, and what to look for in it>
```

## Is the brief good enough to build?

- Could two different animators read it and produce roughly the same motion?
- Does every feel word show up as a number or a pose somewhere?
- Does each phase have frames, and do they add up to the total?
- Is there exactly one main action per clip?
- For anything the player controls: what is visible by frame 2, and when can they act again?
