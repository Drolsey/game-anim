# Hands, wrists, elbows and shoulders

Stiff clips usually fail in the arms: the hand travels but keeps one angle, the shoulder stays bolted to the chest, and everything stops at once. Read this page before posing a strike, a swing or a reach. For how hard a strike lands, read [strikes.md](strikes.md) as well. For feet and ankles in the air, [kicks.md](kicks.md#the-foot-in-the-air). Contents: [How an arm works](#how-an-arm-works) · [What to set](#what-to-set-and-what-to-leave) · [Fingers](#fingers) · [Empty-hand poses](#empty-hand-poses) · [Weapon poses](#weapon-poses) · [Nothing stops together](#nothing-stops-together) · [Look at the hands](#look-at-the-hands) · [Messages](#messages)

## How an arm works

Work from the shoulder out.

1. **Shoulder.** It goes with the hand: forward on a punch, back on a pull, up under a raised arm.
2. **Elbow.** It only bends, like a hinge. Where it points is a choice: down in a guard, level with the fist in a hook.
3. **Forearm.** It does the turning, from palm up to palm down, and it turns *during* the move, not before it.
4. **Wrist.** It only bends, and not far. It never spins.

So turning a hand is the forearm's job, and the wrist adds a small bend on top. Two things give a clip away: a wrist that is dead straight from start to end, and a wrist that does the forearm's turning.

| | Average adult | The most `motion.py` will do |
|---|---|---|
| Forearm, from thumb up to palm up or palm down | 80 / 80 | 80 / 80 |
| Wrist to the palm / to the back | 70 / 60 | 60 / 55 |
| Wrist to the thumb / to the little finger | 20 / 30 | 20 / 30 |

## What to set and what to leave

The script plans the shoulder, elbow, forearm and wrist over the whole move. Leave them alone until you have seen the result, with one exception: **aim the palm of an empty hand at each important pose.** It cannot be guessed. In 20 motion-captured strikes, neither the place of the hand nor its speed told how far the forearm was turned, because that is technique.

- `palm_l`, `palm_r`: `in` (towards the other hand), `out`, `down`, `up`, `back` (towards yourself), `forward`, or a direction such as `[0, 0.4, -1]`, down and a little to the right. Two poses with different palms are what makes a forearm turn. A palm faces sideways from its forearm, so a hook is `in`, not `back`.
- `elbow_l`, `elbow_r`: only when the technique needs it, as in a hook. Write `null` at a later key to give it back to the script, or it stays out for the rest of the clip.
- `wrist_l`, `wrist_r`: an accent, `{"bend": 10}` to the palm or `{"side": 10}` to the thumb. Cock a fist 5-10 back in the load (`-8`), and let it give 5-15 to the palm just after contact.
- `hands`, `fingers_l`, `fingers_r`: what the [fingers](#fingers) do. It changes the wrist as well. A closed hand stays firm. An open one trails its forearm a little, and bends at the wrist to meet the palm you asked for: a palm strike, a shove, a stop sign, a hand flat on a table.
- **With a weapon, `blade` decides the forearm and the wrist.** Add a palm there only to roll the blade, for example to show its flat side to the camera in a wind-up.

## Fingers

Hands show what a character means, and dead ones give a clip away. Set the pose for the whole clip with `hands`, and key `fingers_l` or `fingers_r` where it changes.

| Pose | What it looks like | For |
|---|---|---|
| `fist` | Closed, the thumb across the outside | Punches, guards, anger |
| `grip` | Closed round a handle | A held weapon does this by itself. Ropes, rails, a ledge |
| `relaxed` | Half open, each finger bent a little more than the one before | Walking, standing, talking |
| `open` | Nearly straight, not stiff | Reaching, balancing, the free hand in a sword fight |
| `flat` | Straight and together | A chop, a salute, a palm on a wall |
| `spread` | Stretched apart and bent back | A shove, a stop sign, a shock, landing on the hands |
| `claw` | Spread and hooked | Monsters, a grab that is about to close |
| `point` | Index finger out, the rest closed | Pointing, casting, giving an order |

- A number blends from `0`, flat, to `1`, a fist: `"fingers_r": 0.7` is a loose fist.
- Fingers are the end of the arm, so they act last. A hand opens on the way to a target and closes 1-2 frames before it gets there.
- The two hands rarely do the same. While one works, let the other open for balance or stay half closed.
- By itself, a fist clenches just before `hit_start` and loosens soon after `hit_end`, the index finger most. Fingers of an open hand trail the movement.

## Empty-hand poses

Built with the script and checked on a mannequin. The left foot is ahead, the hips turn about half as far as the chest, and the free hand is back at its guard. `palm` and `elbow` are seen from the chest, hands are not. To mirror a pose, swap `l` and `r` and change the sign of every *right* number, `tilt` and `turn`.

| Pose | Chest `turn` | Hand | Palm | Elbow |
|---|---|---|---|---|
| Guard | 40 | right `[6, 28, 7]`, left `[37, -13, 5]` | `in` | |
| Jab lands | 80 | left `[70, -5, 8]` | `[0, 0.3, -1]` | |
| Cross lands | -36 | right `[70, 10, 6]` | `[0, -0.3, -1]` | |
| Lead hook lands | 68 | left `[66, -4, 8]` | `in` | `[-0.3, -1, 0.1]` |
| Rear hook lands | -44 | right `[64, 6, 6]` | `in` | `[-0.3, 1, 0.1]` |
| Uppercut lands | -48 | right `[63, 2, 11]` | `back` | |
| Body shot lands | -36 | right `[68, 10, -8]` | `[0, -0.3, -1]` | |
| Hammer fist, raised | 40 | right `[-6, 26, 38]` | `in` | `[0.4, 1, 0]` |
| Hammer fist, lands | -30 | right `[58, 8, -8]` | `in` | `[-0.2, 0.5, -1]` |
| High block | 10 | left `[26, -2, 20]` | `forward` | `[0.3, -1, -0.3]` |
| Push, or "stop" | 0 | right `[60, 13, 0]`, left `[60, -13, 0]` | `forward` | |
| Carry a tray | 0 | right `[34, 22, -22]`, left `[34, -22, -22]` | `up` | |

**A hand key does not turn with the chest, so turn it yourself.** (Only on the way from one key to the next does the hand swing with the chest.) This is the usual reason for an elbow that sticks out. A fist belongs in front of its own shoulder. If the chest turns and the numbers stay, the fist ends up in front of the breastbone. The same right guard hand, for different turns of the chest:

| Chest `turn` | -50 | -20 | 0 | 20 | 40 | 60 |
|---|---|---|---|---|---|---|
| Right hand `[forward, right]` | `[28, -5]` | `[27, 9]` | `[22, 18]` | `[15, 24]` | `[5, 28]` | `[-5, 28]` |

For any hand *a* ahead of the chest and *b* to its right, with the chest turned *t*: forward = *a* cos *t* - *b* sin *t*, right = *a* sin *t* + *b* cos *t*.

## Weapon poses

- A handle crosses the palm, so a blade leans away from the forearm, to the thumb side: 45-65 degrees is comfortable. At full stretch the wrist and the grip bring that down to about 20, never to 0.
- **Place the hand so that the forearm helps.** To level a blade, reach forward and keep the hand lower than the elbow. A raised hand with the elbow under it holds a blade up, not forward.
- When a cut lands, the arm is almost straight and the blade is still 10-30 degrees above level, a little behind the hand. The tip passes the hand and drops afterwards.
- The edge leads a fast cut by itself.

| One-handed pose | Chest `turn` | `hand_r` | `blade_r` |
|---|---|---|---|
| Ready | 25 | `[30, 22, -20]` | `[0.6, -0.25, 0.75]` |
| Wind-up, right side | 84 | `[-22, 32, 20]` | `[-0.75, 0.1, 0.65]` |
| Cut lands | -32 | `[66, 10, -6]` | `[0.85, 0.4, 0.15]` |
| Cut finishes, low left | -78 | `[26, -42, -27]` | `[0.2, -0.95, -0.15]` |
| Wind-up, left side | -68 | `[4, -34, 6]` | `[-0.6, -0.5, 0.6]` |
| Backhand lands | 8 | `[52, 20, -4]` | `[0.85, -0.2, 0.4]` |
| Backhand finishes | 58 | `[4, 56, -4]` | `[0.1, 0.95, 0.3]` |
| Thrust lands | -40 | `[70, 10, -6]` | `[1, -0.2, 0.15]` |
| Block overhead | 5 | `[30, 22, 22]` | `[0.15, -1, -0.15]` |
| Resting on the shoulder | 20 | `[16, 26, -14]` | `[-0.55, 0.1, 0.85]` |

For two hands on one handle, start from [greatsword_heavy.json](examples/greatsword_heavy.json).

## Nothing stops together

- When the body changes direction or settles, the hips go first, the chest 1-2 frames later, and the hands and the head last. The script does a little of this [by itself](clip-format.md#what-the-body-does-by-itself). In a big move, key the parts apart for more.
- In a strike they still set off one after another, but they **arrive together**, on the hit. That shared moment reads as impact.
- **Let the hips scoop.** Keep them sinking or drifting sideways while they reverse. They carry the chest, head and legs, so hips that stop dead stop the whole body, whatever the arms do.
- The free hand pulls back, and may arrive 1-2 frames after the hit. Keep it 40 cm or more from its own shoulder, or tucked at the chin with the elbow down. In between, the elbow sticks out like a wing.

[cross_punch.json](examples/cross_punch.json) does all of this.

## Look at the hands

The two bottom rows of the sheet show each hand, large, from the front 3/4 view. The inside of the hand and fingers is light, the back is dark, the thumb is yellow, and the white stripe is the thumb side of the forearm. At each key pose ask:

1. Does the palm face where a person's would? Compare it with the tables above, or with your own hand.
2. Is it a different side of the hand in the guard and at the contact? If not, the forearm never turned.
3. Does the stripe run towards the thumb? If not, the wrist is doing the forearm's job.
4. Is the wrist slightly bent, without a sharp corner?
5. Do the fingers match the moment: closed at a hit, open in a reach, loose at rest? Do they change at all?

## Messages

| Message | What to do |
|---|---|
| BLADE OUT OF REACH | Move the hand so that the forearm points nearer to where the blade should go, or turn the blade less |
| PALM OUT OF REACH | The forearm points the way you aimed the palm. Aim it to one side of the forearm, or open the hand |
| BROKEN WRIST | Turn the forearm or move the hand. In your own clip, aim the palm or take out some `wrist` |
| SPINNING HAND | Start the turn earlier and spread it over more frames |
| OVER-TURNED HAND | Only in clips made elsewhere. If it is off all the time, the rest poses did not match when the clip was put on this skeleton: line up the hands there and do it again. If it happens now and then, let the elbow go round with the hand |
| WELDED WRIST | Aim the palm at two or more poses, differently |
| LOCKED SHOULDER | Only in clips made elsewhere: turn the shoulder bone (clavicle) with the reach |
| ELBOW FLIPS | Keep the hand 15 cm or more from its shoulder, or key the elbow around that frame |
| ELBOW STICKS OUT | Move that hand 40 cm or more from its own shoulder, or aim its palm so that the elbow can drop |
| ROBOT STOPS | See [Nothing stops together](#nothing-stops-together) |
| LEVEL SHOULDERS | Leave `tilt` out of `chest_rot`, or give it: the striking shoulder up in the load, down at the hit and after it |
| BROKEN ANKLE, KNEE TWIST, KNEE FOLDS TOO FAR, KNEE JUMPS | See [kicks](kicks.md#messages). They can come up in any move that lifts a foot or turns the hips a lot |

In a clip made elsewhere, the first repair for a broken or spinning wrist is to move the turn from the hand bone to the forearm bone.

These checks were set so that 20 motion-captured strikes pass them all. Passing is the least a clip should do. It does not mean the hands look good, so look at them.

**What a good striking arm measures.** In the middle half of those 20 strikes, the forearm turned 40-75 degrees, the wrist bent through a range of 10-30, and the shoulder moved 20-45. Straight punches sit at the low end, hooks and swings at the high end.

## Sources

- Brian LeMay, [Successive breaking of joints](https://brianlemay.com/Pages/animationschool/animation/1stsemesteranimation/successivebreaking.html): shoulder, elbow, wrist, fingers
- Animated Spirit, [Arms and hands](https://animatedspirit.com/arms-hands): shoulders drive the arms, and are often under-animated
- AnimSchool, [on hands](https://blog.animschool.edu/?p=1069): "a perfectly straight wrist breaks the illusion of life"
- Expert Boxing, [Corkscrew punch](https://expertboxing.com/corkscrew-punch-technique): the turn starts at the shoulder and elbow, during the punch
- Guy Windsor, [You're holding the sword wrong](https://guywindsor.net/2022/02/youre-holding-the-sword-wrong-heres-why/): the handle moves in the grip when the arm reaches out
- 80 Level, [Weapon attacks in God of War](https://80.lv/articles/tips-on-weapon-attack-animation-from-god-of-war-animator): turning the blade so more of it shows
- Australian DVA, [Average ranges of joint movement](https://clik.dva.gov.au/revocation-garp-4/medical-impairment/part-system-specific-assessment/chapter-3-impairment-spine-and-limbs/part-35-ranges-joint-movement/table-351-average-ranges-joint-movements)
