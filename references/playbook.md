# Animator playbook

How a game animator thinks, with starting numbers. Contents: [Working order](#working-order) · [Rules that differ from film](#rules-that-differ-from-film) · [Timing](#timing-starting-points) · [Body mechanics](#body-mechanics) · [By type of motion](#by-type-of-motion) · [Sources](#sources)

## Working order

1. **Job first.** What does this move do for the player, from which camera, and what interrupts it?
2. **Split into states.** One clip does one thing. Jump is start, air loop and land, because the game decides how long the air part lasts.
3. **Budget the frames** before posing. Give every phase a number, so the move cannot quietly grow sluggish.
4. **Reference.** Film yourself or find footage, with a prop of similar weight. Note the frame of each key moment and *what moves first*. Copy the mechanics, then push the poses.
5. **Block** the key poses in stepped mode, with no smoothing. Judge silhouette and timing here, while changes cost nothing. Put the rough version in the game.
6. **Breakdowns.** Add the in-between poses that choose the path (the arc) and the order (who leads).
7. **Spline** and repair what smoothing breaks: drifting feet, floaty spacing, popping elbows and knees.
8. **Polish.** Overlap, settle, moving holds, fingers and eyes, then face, cloth and hair. This is where a move stops looking basic, so give it as much time as the blocking.
9. **Hook up.** Events, root motion, blends and cancels. Then play it with the controls in hand, not in the viewer.

Gameplay clips are often changed or cut, so keep work rough until timing is proven in the game.

## Rules that differ from film

- **Anticipation is a cost for the player and a gift from the enemy.** Keep it short on moves the player triggers, and long on attacks the player must read.
- **Follow-through is where weight is cheap.** It happens after the game has answered the button. Make it long and cancelable instead of cutting it short.
- **The camera is not yours.** Poses must read from the gameplay camera and from all sides. Push poses further and hold them longer than real life.
- **It repeats hundreds of times.** A quirk that charms once grates by the fiftieth loop. Keep idles and walks modest.
- **Every clip is joined to another.** A slow crossfade into an attack hides its wind-up, so start the vital pose after the blend, or shorten the blend.
- **Nothing starts or stops all at once.** Parts that set off together are the classic beginner mistake. The one moment they may share is the hit.
- **Arcs, with exceptions.** Natural paths curve. Break the arc on purpose at an impact, such as a head snapping from a punch.

Five lenses to judge any game clip: **feel** (response, momentum, feedback), **fluidity** (blends, cycles, settling), **readability** (silhouette, camera, balance), **context** (does it stand out or repeat as it should), **elegance** (simplest set of clips that does the job).

## Timing starting points

Frames are at 30 fps. "Sourced" figures come from the pages listed below. "Convention" figures are sensible places to start; tune them in the game.

**Perception (sourced)**

| Fact | Time | Frames |
|---|---|---|
| Response to input feels tight | 50-100 ms | 2-3 |
| Delay becomes noticeable / feels sluggish | over 100 / about 200 ms | 3 / 6 |
| Fastest reaction to a simple expected cue | about 200 ms | 6 |
| Average reaction to one clear cue | about 265 ms | 8 |
| Reaction in a real fight | 400-500 ms | 12-15 |
| Shortest warning plus strike in one Dark Souls 3 study | 340 ms | 10 |

**Combat**

| Move | Startup | Active | Recovery | Can cancel from | Basis |
|---|---|---|---|---|---|
| Player light | 3-7 | 2-3 | 10-16 | about half way | Convention; one published slash (1 s long) used about 0.1 s wind-up, 0.17 s swing, cancel at half |
| Player medium | 8-12 | 3-4 | 14-20 | 60% | Convention |
| Player heavy | 12-20 | 3-5 | 20-30 | 60-70% | Convention |
| Normal enemy attack | 15-25 | 3-5 | 15-30 | - | Convention, above the reaction figures |
| Boss heavy or grab | 25-45 | 3-6 | 30-60 (the punish window) | - | Convention |
| Dodge or roll | 0-2 before it moves | travel 8-12 | 5-10 | last third | Convention |

- **Hit stop** varies by game: published values run from 7 to 16 frames *at 60 fps* (117-267 ms), rising with strength, for example 8 / 12 / 16 or 9 / 11 / 13. Action games with many enemies usually sit lower, from 2 to 6. It belongs in game code, not baked into the clip.
- **Hit windows** are a range, never one frame. Use 50 ms or more, and sweep the weapon between frames so a fast blade cannot skip a target.

**Locomotion** (full cycle, two steps)

| Gait | Frames | Speed | Basis |
|---|---|---|---|
| Walk | 30-40 | about 150 cm/s | Sourced |
| Jog | 20-24 | 250-350 cm/s | Convention |
| Run | 16-20 | about 400 cm/s | Sourced |
| Sprint | 12-16 | about 600 cm/s | Sourced |

Check the stride with: **stride in cm = speed x frames / fps**. Walking at 150 cm/s for 32 frames is 160 cm for two steps. If the stride looks impossible for the legs, the speed or frame count is wrong.

Idle loops run 60-150 frames. Breathing lifts the chest and the shoulders 1-2 cm and the hips less. For a fight stance, see [below](#by-type-of-motion).

## Body mechanics

- **Force travels from the ground up:** foot pushes, hips turn, chest follows, shoulder, elbow, hand, then the weapon tip. Each link starts a little after the one before. In a strike they all arrive together, within about a frame ([strikes.md](strikes.md)).
- **An arm is a chain as well.** The shoulder goes with the reach, the elbow leads, the forearm turns the palm over on the way, and the wrist gives a little at the end. [joints.md](joints.md) has the poses and the numbers.
- **Shoulders and hips are never level.** A raised arm lifts its shoulder, and a stepping leg lets its hip drop. In 20 captured strikes the shoulder line tipped through 24-45 degrees and the hip line through 8-18, middle half. Level ones look like a turret.
- **Balance:** standing still, the hips sit over the feet. Off balance means a step or a fall is coming.
- **Every step is a caught fall.** Lowest point just after contact, highest as the legs pass or push off.
- **Opposition:** shoulders turn against hips in a walk or run.
- **Mass shows in three places:** how long it takes to get moving, how much the body leans against it, and how long it takes to stop.
- **Contact is a fact.** A planted foot or gripping hand does not move. One sliding foot undoes the weight of the whole clip.
- **Eyes and head arrive first** when a character means to act. They arrive last when something is done to them.
- **Holds breathe.** Keep 1-2 cm of drift in a held pose, because a frozen one looks dead.
- **A body runs past its pose, then settles.** On the way back to the guard, captured strikes went 5-15% too far and corrected it in the last 0.1 seconds, in nearly every body part.
- **Hands finish the sentence.** Fingers open before a grab and close on it, clench for a hit and loosen after it.

## By type of motion

**Player attack.** Show change by frame 1-2. Ready, load, fire (hips and chest on their way, hand still back), hit, follow-through, settle, ready. [strikes.md](strikes.md) has the poses for eleven strikes, [weapons.md](weapons.md) for a cut in every direction, [kicks.md](kicks.md) for five kicks. Contact pose is the strongest silhouette. A straight overhead slash hides behind the character's own back in third person, so tilt the arc. A combo that the player clicks through is one clip per hit, each with its own way back to the guard, and the next hit starts from a marked point on that way ([how](strikes.md#combos)). When the weapon crosses a wide arc in one or two frames, the eye loses it: add a smear frame or a weapon trail, with sound, effects and camera shake as events on the contact.

**Enemy attack.** The warning pose has to be unlike every other pose that enemy has. Add sound and a held beat. Let it track the player during the wind-up, then stop tracking before the strike, so a dodge works. Recovery is the player's reward.

**Walk and run.** Contact, down, passing, up, for each side. A run adds a moment with both feet off the ground. Author at the real ground speed so feet do not slide. Make walk, jog and sprint separate clips, not one clip sped up.

**Starts, stops, turns.** The first step already faces the new direction, and the lean goes into the acceleration. These sell responsiveness more than the loop does.

**Jump.** Start, air loop, land. A player's jump leaves the ground within 1-3 frames, so put the crouch into the landing. Game code owns the height. Feet in the air hang on their shins (`"ankle_l": "loose"`), and the toes come up just before they land.

**Dodge.** Travel starts almost at once. Keep one clear shape (ball, slide, hop). Invulnerability is an event range.

**Hit reaction.** No wind-up, because the body did not choose it. Largest movement in the first 1-2 frames, away from the hit. Head and limbs lag behind the part that was struck. Then a slower recovery.

**Death.** Pick what gives way first (knees, spine, balance). The body hits the floor in pieces, not as one board. End in a pose that can blend to ragdoll.

**Idle.** One clear attitude in the pose, weight on one leg, breathing. The two arms and hands differ. Put fidgets in separate clips.

**Fight stance.** An idle out of breath: a light bounce once a second and a deep breath every two seconds. The hips go up and down 2-3 cm. With each breath the shoulders rise 3 cm, the chest opens 4 degrees and the fists ride along. **Almost nothing goes sideways:** a swaying hip, a knee that swings in and out, or a faster bounce reads as shaking. A back that leans far forward reads as crouching, not as ready. [stance.json](examples/stance.json) is a single pose with `"life": "ready"`, so change the pose and leave the movement to the script. Keep the length a multiple of 2 seconds, so that each breath comes out whole. Then name its file as `stance` in every strike, so that they [start and end in it](strikes.md#from-the-stance-and-back).

**Interaction and traversal.** The contact frame matters most: hand on ledge, foot on box. Say where the object is. Use motion warping in Unreal so one clip fits many distances.

**2D sprites.** Fewer drawings, stronger poses. 6-8 drawings for a walk or run, 4-8 for an attack. Uneven hold times carry the weight. Keep size, palette and light direction locked.

**Creatures and props.** Find the mass centre and what touches the ground, then use the same rules. A quadruped's spine does the work the hips do in a person.

**Code-driven motion** (doors, pickups, UI, recoil). Describe it as start, end, duration, curve and overshoot. Always scale by delta time, and run hit detection on a fixed step, so speed does not depend on frame rate.

## Sources

- Jonathan Cooper, [The 12 principles of animation in video games](https://www.gamedeveloper.com/production/the-12-principles-of-animation-in-video-games)
- Game Anim, [The five fundamentals of video game animation](https://www.gameanim.com/2020/04/04/the-five-fundamentals-of-video-game-animation/)
- Jerry Zhang, [Anatomy of an enemy attack in Dark Souls 3](https://www.gamedeveloper.com/game-platforms/anatomy-of-an-enemy-attack-in-dark-souls-3)
- Ben Ruiz, [The Amalur problem](https://aztez.com/blog/2012/05/24/the-amalur-problem/) (follow-through and cancels)
- [Combat cancelled](https://www.gamedeveloper.com/game-platforms/combat-canceled-i-god-of-war-i-action-game-design) (God of War: one animation per attack, and when the next may take over)
- MoCap Online, [Sword and melee animation guide](https://mocaponline.com/blogs/mocap-news/sword-melee-animation-guide) (every attack goes back to the ready pose, the combo window lies in its recovery)
- JC Delannoy, [Common mistakes in game animation](https://www.gamedeveloper.com/programming/common-mistakes-in-game-animation)
- [On reaction times](https://ki.infil.net/reaction.html) and [The limits of human reaction time](https://www.engadget.com/2013-09-11-the-art-of-wushu-the-limits-of-human-reaction-time.html)
- MoCap Online on [run](https://mocaponline.com/blogs/mocap-news/run-cycle-animation) and [walk](https://mocaponline.com/blogs/mocap-news/walk-cycle-animation) cycles (a vendor's figures)
- Hit stop: [Capcom](https://game.capcom.com/cfn/sfv/column/131545?lang=en), [Impact Freeze](https://sonichurricane.com/?p=1043)
