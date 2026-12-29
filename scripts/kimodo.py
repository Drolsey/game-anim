"""Hand the key poses of a clip to NVIDIA Kimodo, then pick the best of the takes it makes and finish it.

  python kimodo.py send clip.json "A person throws a quick jab." [-o folder] [--takes 8] [--seed 1] [--frames 0,5,8,28]
  python kimodo.py best takes [--clip clip.json --sent folder] [-o outdir]
  python kimodo.py selftest

send: puts the poses on Kimodo's own skeleton, writes a folder that Kimodo reads and prints the command. It does not run Kimodo.
best: puts every take on the skeleton of motion.py, gives it human wrists and working fingers, ranks the takes by the checks and writes
the winner as .glb. With --clip the key poses, the timing, the hands and the root come from the clip, and the movement between them from the take.
--sent tells it on which frames the poses were handed over, so that the clip can be changed and re-timed afterwards.
Same space and units as motion.py, which does the posing and the measuring.
"""
import argparse, json, tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from motion import (FWD, H, HANDS, LEFT, NAMES, PARENT, REST, UP, WRIST_LIMITS, across, angles, basis, curve, fail, limb, measure, mix, norm, painter, pictures,
                    quats, read_bvh, read_clip, report, rot, shoulder, soften, solve, spans, turned, ungl, unit, windows, write_glb)

FPS, MOST, LONGEST = 30, 19, 300                          # Kimodo's own rate, and what it was made for: fewer than 20 poses, up to 10 seconds
LEAD, HOLD, TAIL = 30, 6, 15                              # frames before a clip (Kimodo starts facing forward and needs time to get into the first pose), at rest on both ends, and after it
MODEL = "Kimodo-SOMA-RP-v1.2"
SIDES = ("Left", "l", 1), ("Right", "r", -1)
POSED = "BROKEN", "SPINNING", "KNEE", "ELBOW", "THROUGH"      # the faults that sit in the poses themselves. Kimodo keeps those as exactly as the rest

# Kimodo's SOMA skeleton: joint: (parent, the bone of ours that turns with it, where it sits at rest from its parent: left, up, forward, in metres).
# It rests in the same T-pose as ours. The numbers are from github.com/nv-tlabs/kimodo (Apache-2.0), where these 30 joints come in this order.
SOMA = {"Hips": (None, "pelvis", (0, 0, 0)), "Spine1": ("Hips", "spine_01", (-.0001, .05, -.0005)), "Spine2": ("Spine1", "spine_02", (0, .0713, -.0003)),
        "Chest": ("Spine2", "spine_03", (0, .0755, -.0082)), "Neck1": ("Chest", "neck_01", (-.0018, .2631, -.0055)), "Neck2": ("Neck1", "neck_01", (0, .0771, .023)),
        "Head": ("Neck2", "head", (0, .0613, .0195)), "Jaw": ("Head", "head", (0, .0048, .0309)),
        "LeftEye": ("Head", "head", (.0321, .0538, .0759)), "RightEye": ("Head", "head", (-.0322, .0536, .0756))}
ARM = (("Shoulder", "Chest", "clavicle", (.0162, .2324, .0511), (-.0138, .2318, .0521)), ("Arm", "Shoulder", "upperarm", (.1492, 0, -.055), (-.1504, 0, -.0555)),
       ("ForeArm", "Arm", "lowerarm", (.2874, 0, 0), (-.2874, 0, 0)), ("Hand", "ForeArm", "hand", (.2709, 0, 0), (-.2713, 0, 0)),
       ("HandThumbEnd", "Hand", "hand", (.1227, -.0322, .0483), (-.1227, -.0321, .048)), ("HandMiddleEnd", "Hand", "hand", (.1901, -.0032, -.0003), (-.19, -.0031, -.0003)))
LEG = (("Leg", "Hips", "thigh", (.1004, -.0843, .026), (-.1005, -.083, .0262)), ("Shin", "Leg", "calf", (0, -.4322, -.008), (0, -.4336, -.0081)),
       ("Foot", "Shin", "foot", (0, -.4216, -.0348), (0, -.4212, -.0348)), ("ToeBase", "Foot", "ball", (0, -.0506, .1323), (0, -.0508, .1328)))
for part in (ARM, LEG):
    for i, (side, s, _) in enumerate(SIDES):
        SOMA |= {side + j: (p if p in SOMA else side + p, f"{bone}_{s}", at[i]) for j, p, bone, *at in part}
OFF = {j: np.array(at, float) for j, (_, _, at) in SOMA.items()}
THEIRS = {bone: j for j, (_, bone, _) in reversed(SOMA.items())}      # the first joint that goes with a bone of ours
BODY = [b for b in NAMES if b in THEIRS]
TRUNK = [b for b in BODY if b.startswith(("pelvis", "spine", "neck", "head", "foot", "ball"))]      # these keep the turn they have in a take
OURS = {b: REST[NAMES.index(b)] - REST[PARENT[NAMES.index(b)]] for b in NAMES[1:]}


# ---------- turns ----------
back = lambda m: np.swapaxes(m, -1, -2)


def rotvec(m):
    """Turns as axis times angle (radians)."""
    q = quats(m)
    q *= np.where(q[:, 3:] < 0, -1, 1)
    size = norm(q[:, :3])
    return q[:, :3] * (2 * np.arctan2(size, q[:, 3]) / np.maximum(size, 1e-9))[:, None]


def turns(v):
    """And back."""
    a = norm(v)[:, None, None]
    x, y, z = unit(v).T
    k = np.stack([0 * x, -z, y, z, 0 * x, -x, -y, x, 0 * x], -1).reshape(-1, 3, 3)
    return np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * (k @ k)


# ---------- from one skeleton to the other ----------
def stand(X, D, leg, hip, toe):
    """Where the hips and the feet go when another skeleton takes this pose: planted toes stay put, and every leg stays as straight as it was.

    X, D: where joints are and how far they are turned, by our names, one row per frame. leg: how long the other's legs are. hip, toe: where its
    hip joints sit on its pelvis and its toes on its foot, per side. Returns its pelvis and its ankles."""
    size = leg / (norm(X["calf_l"] - X["thigh_l"]) + norm(X["foot_l"] - X["calf_l"]))[0]
    floor, ankle, firm, up = .02 * UP, {}, {}, 0      # both skeletons carry the ball of a planted foot 2 cm above the floor
    pelvis = size * (X["thigh_l"] + X["thigh_r"]) / 2 - D["pelvis"] @ ((hip["l"] + hip["r"]) / 2)
    for s in "lr":
        ball = X[f"ball_{s}"]
        firm[s] = np.clip((.12 - ball[:, 1]) / .07, 0, 1)
        ankle[s] = floor + size * (ball - floor) - D[f"foot_{s}"] @ toe[s]
        gap = pelvis + D["pelvis"] @ hip[s] - ankle[s]
        up = up + firm[s] * (np.sqrt(np.maximum((size * norm(X[f"foot_{s}"] - X[f"thigh_{s}"])) ** 2 - norm(gap * [1, 0, 1]) ** 2, 0)) - gap[:, 1])
    pelvis = pelvis + np.clip(up / (firm["l"] + firm["r"] + .05), -.04, .04)[:, None] * UP
    for s in "lr":
        free = pelvis + D["pelvis"] @ hip[s] + size * (X[f"foot_{s}"] - X[f"thigh_{s}"])
        ankle[s] = free + firm[s][:, None] * (ankle[s] - free)
    return pelvis, ankle


def bend(a, end, axis, upper, lower, pole0):
    """limb() for bones that do not run dead straight at rest. axis: what the knee or the elbow turns on. Returns the turns of both."""
    pole = np.cross(end - a, axis)
    mid, tip = limb(a, end, pole, norm(upper), norm(lower), upper, pole0)[2:4]
    side = across(pole, unit(end - a))
    return basis(unit(mid - a), side) @ basis(unit(upper), pole0).T, basis(unit(tip - mid), side) @ basis(unit(lower), pole0).T


def on_soma(clip, W, P):
    """Poses of a clip on Kimodo's skeleton: how far each of its joints is turned in world axes, where they are, in metres."""
    X, D = ({b: v[:, j] for j, b in enumerate(NAMES)} for v in (P, W))
    G, weapon = {j: D[bone] for j, (_, bone, _) in SOMA.items()}, clip.get("weapon", {})
    pelvis, ankle = stand(X, D, norm(OFF["LeftShin"]) + norm(OFF["LeftFoot"]), *({s: OFF[side + j] for side, s, _ in SIDES} for j in ("Leg", "ToeBase")))
    size = pelvis[:, 1:2] / X["pelvis"][:, 1:2]
    at = {"Hips": pelvis}

    def place(*joints):
        for j in joints:
            at[j] = at[SOMA[j][0]] + G[SOMA[j][0]] @ OFF[j]

    place(*list(SOMA)[1:10])
    main = weapon.get("hand", "r")
    for side, s, k in sorted(SIDES, key=lambda q: q[1] != main):
        place(side + "Leg", side + "Shoulder", side + "Arm")
        G[side + "Leg"], G[side + "Shin"] = bend(at[side + "Leg"], ankle[s], D[f"thigh_{s}"] @ LEFT, OFF[side + "Shin"], OFF[side + "Foot"], FWD)
        if clip.get("hands_space") == "world":        # hands on a wall or on the floor stay on it
            hand = size * X[f"hand_{s}"]
        elif weapon.get("offhand") and s != main:     # and the second hand on its grip
            hand = at[("Left" if main == "l" else "Right") + "Hand"] + X[f"hand_{s}"] - X[f"hand_{main}"]
        else:
            hand = None
        if hand is None:                              # its elbow is a hinge: its hand bone carries the whole turn of the forearm
            G[side + "ForeArm"] = basis(D[f"lowerarm_{s}"] @ LEFT * k, D[f"upperarm_{s}"] @ UP) @ basis(k * LEFT, UP).T
        else:
            G[side + "Arm"], G[side + "ForeArm"] = bend(at[side + "Arm"], hand, D[f"upperarm_{s}"] @ UP * -k, OFF[side + "ForeArm"], OFF[side + "Hand"], -FWD)
        place(*(side + j for j in ("ForeArm", "Hand", "HandThumbEnd", "HandMiddleEnd", "Shin", "Foot", "ToeBase")))
    return tuple(np.stack([v[j] for j in SOMA], 1) for v in (G, at))


def parts(X, D):
    """What we keep of a body: how its trunk and feet are turned, where hips, ankles and hands are, and which axis knees and elbows turn on (arms as the chest
    sees them). The axis hardly moves while a leg swings through. The way a knee points turns right round with it, and cannot be blended."""
    pelvis, ankle = stand(X, D, .87, *({s: OURS[f"{b}_{s}"] for s in "lr"} for b in ("thigh", "ball")))
    places, chest = {"pelvis": pelvis}, back(D["spine_03"])
    for _, s, k in SIDES:
        long = norm(X[f"lowerarm_{s}"] - X[f"upperarm_{s}"]) + norm(X[f"hand_{s}"] - X[f"lowerarm_{s}"])
        places |= {f"foot_{s}": ankle[s], f"knee_{s}": D[f"thigh_{s}"] @ LEFT, f"elbow_{s}": turned(chest, D[f"upperarm_{s}"] @ UP) * -k,
                   f"hand_{s}": turned(chest, X[f"hand_{s}"] - X[f"upperarm_{s}"]) * (.54 / long)[:, None]}
    return {b: D[b] for b in TRUNK}, places


def read_take(path, at):
    """A take at those of its frames: where its joints are and how far they are turned, by our names."""
    names, parent, M, rest, _ = read_bvh(path, FPS)
    lost, rest = [j for j in THEIRS.values() if j not in names], rest[:, :3, 3]
    if lost or abs(rest[names.index("LeftHand"), 1] - rest[names.index("LeftArm"), 1]) > .05:
        fail(f"{path} is not a Kimodo SOMA file with a T-pose at rest" + (f" (it has no {', '.join(lost[:4])})" if lost else "") + ". Make it with --bvh --bvh_standard_tpose.")
    at = np.arange(at.start, len(M) if at.stop is None else at.stop + 1) if isinstance(at, slice) else at
    if len(at) < 5:
        fail(f"that leaves {len(at)} of the {len(M)} frames in {path}, which is too short to be a movement")
    if at[-1] > len(M) - 1:
        fail(f"{path} ends at frame {len(M) - 1}: it does not hold the frames that are needed ({at[0]:.0f} to {at[-1]:.0f})")
    i = np.minimum(at.astype(int), len(M) - 2)
    u, X, D = at - i, [], []
    for j, p in enumerate(parent):                    # between two frames of the take its joints turn, so that no bone gets shorter
        D.append(mix(M[i, j, :3, :3], M[i + 1, j, :3, :3], u))
        X.append(X[p] + D[p] @ (rest[j] - rest[p]) if p >= 0 and names[j] != "Hips" else M[i, j, :3, 3] + u[:, None] * (M[i + 1, j, :3, 3] - M[i, j, :3, 3]))
    return tuple({b: v[names.index(j)] for b, j in THEIRS.items()} for v in (X, D))


def human(D, X, s):
    """Where the hand of a take faces (chest axes), and on which frames a wrist could do that. Kimodo breaks wrists now and then."""
    k = 1 if s == "l" else -1
    fore, fingers, thumb, palm = unit(X[f"hand_{s}"] - X[f"lowerarm_{s}"]), D[f"hand_{s}"] @ LEFT * k, D[f"hand_{s}"] @ FWD, D[f"hand_{s}"] @ -UP
    x, y, z = ((fore * v).sum(-1) for v in (fingers, thumb, palm))
    bent, side = -np.degrees(np.arctan2(z, x)), -np.degrees(np.arctan2(y, np.hypot(x, z)))
    a, b, c, d = WRIST_LIMITS
    level = across(palm, fore)
    spin = np.degrees(np.arccos(np.clip((level[1:] * level[:-1]).sum(-1), -1, 1)))
    bad = (bent > a) | (bent < -b) | (side > c) | (side < -d) | (np.r_[0, spin] > 45) | (np.r_[spin, 0] > 45)
    return turned(back(D["spine_03"]), palm), bad


def ease(a, free, most):
    """Angles that stay as they are up to free, and never get past most."""
    over = np.maximum(np.abs(a) - free, 0)
    return np.sign(a) * (np.minimum(np.abs(a), free) + (most - free) * np.tanh(over / (most - free)))


def plant(turn, at, fps, poses=()):
    """Toes stay out of the floor, and planted feet do not slip. A foot that stands on one spot in two poses in a row stays there in between.
    Any other foot is held if it slips up to 8 cm: more is a real slide. What it is moved by goes away while it is in the air."""
    level = lambda v: v * [1, 0, 1]
    for s in "lr":
        toes, moved = turn[f"foot_{s}"] @ OURS[f"ball_{s}"], {f: 0 * UP for f in poses}
        ball = at[f"foot_{s}"] + toes
        ball[:, 1] = np.maximum(ball[:, 1], .02)

        def hold(a, z, known):
            now = np.arange(a, z + 1)
            spot = np.stack([np.interp(now, known, ball[known, i]) for i in range(3)], 1) if known else ball[a:z + 1].mean(0)
            moved.update(zip(now.tolist(), level(spot - ball[a:z + 1])))

        for a, z in spans((ball[:, 1] < .04) & (np.abs(np.gradient(ball[:, 1])) * fps < .2)):
            if z - a >= 2 and norm(level(ball[a:z + 1] - ball[a])).max() < .08:
                hold(a, z, [f for f in poses if a <= f <= z])
        for a, z in zip(poses, poses[1:]):
            if ball[a:z + 1, 1].max() < .06 and norm(level(ball[z] - ball[a])) < .03:
                hold(a, z, [a, z])
        if moved:
            when = sorted(moved)
            ball = ball + np.stack([np.interp(np.arange(len(ball)), when, [moved[f][i] for f in when]) for i in range(3)], 1)
        at[f"foot_{s}"] = ball - toes


def ankles(turn, at):
    """Ankles that bend further than an ankle does. In the air the foot turns on its ankle, on the floor its heel goes up or down."""
    for s in "lr":
        foot, toes, hip = f"foot_{s}", OURS[f"ball_{s}"], at["pelvis"] + turn["pelvis"] @ OURS[f"thigh_{s}"]
        ball = at[foot] + turn[foot] @ toes
        air = np.clip((ball[:, 1] - .05) / .07, 0, 1)
        for _ in range(3):
            shin = limb(hip, at[foot], np.cross(at[foot] - hip, at[f"knee_{s}"]), .44, .43, -UP, FWD)[1]
            lean, tilt, yaw = angles(back(shin) @ turn[foot]).T
            bent = np.where(lean > 0, ease(lean, 45, 65), ease(lean, 30, 48))
            turn[foot] = mix(turn[foot] @ rot(np.c_[bent - lean, 0 * lean, 0 * lean]), shin @ rot(np.c_[bent, ease(tilt, 20, 35), ease(yaw, 20, 35)]), air)
            at[foot] = air[:, None] * at[foot] + (1 - air[:, None]) * (ball - turn[foot] @ toes)


def finish(X, D, clip, chans=None, own=None, frames=None):
    """A take on our skeleton, with our arms from the shoulder blades to the finger tips. own: the solved poses of the clip it was made for.
    It is pulled to them at those frames, so that the poses and the timing stay exactly as they were. Returns W and P, and how far off it was (cm)."""
    n, fps, ix, far = len(X["pelvis"]) - 1, clip.get("fps", FPS), {b: j for j, b in enumerate(NAMES)}, None
    every = lambda v: {f: (x, "linear") for f, x in enumerate(v.tolist())}
    smooth = lambda y, lam: soften(y, lam * (fps / 30) ** 6, keep=[0, n])
    turn, at = parts(X, D)
    keys, chest = {}, turn["spine_03"]
    plant(turn, at, fps)
    ankles(turn, at)
    if own:
        W0, P0 = own
        turn0, at0 = parts(*({b: v[:, ix[b]] for b in BODY} for v in (P0, W0)))
        spread = lambda gap: curve({f: (v, "smooth") for f, v in zip(frames, gap)}, n, False)
        pull = lambda to, m: turns(spread(rotvec(to[frames] @ back(m[frames])))) @ m
        far = max(norm(at0[b][frames] - at[b][frames]).max() for b in ("pelvis", "foot_l", "foot_r", "hand_l", "hand_r")) * 100
        for b in at:
            at[b] = at[b] + spread(at0[b][frames] - at[b][frames])
        for b in turn:
            turn[b] = pull(turn0[b], turn[b])
        plant(turn, at, fps, frames)
        for s in "lr":                                # a foot that steps in the clip does not drag over the floor in the take
            ball, up = at[f"foot_{s}"] + turn[f"foot_{s}"] @ OURS[f"ball_{s}"], np.minimum(P0[:, ix[f"ball_{s}"], 1], .05)
            going = np.clip(norm(np.gradient(ball * [1, 0, 1], axis=0)) * fps / .3 - .5, 0, 1)
            at[f"foot_{s}"] = at[f"foot_{s}"] + (going * np.maximum(up - ball[:, 1], 0))[:, None] * UP
        chest = turn["spine_03"]
        seen = lambda b, way: turned(back(W0[:, ix["spine_03"]]), W0[:, ix[b]] @ way)
        keys = {c: v for c, v in chans.items() if c.startswith(("wrist", "fingers"))}
        for s in "lr":
            if f"blade_{s}" in chans:                 # these are given in world axes, palms and elbows as the chest sees them
                keys[f"blade_{s}"] = every(ungl(turned(chest, seen(f"weapon_{s}", FWD))))
            else:
                keys[f"palm_{s}"] = every(ungl(seen(f"hand_{s}", -UP)))
    else:
        for s in "lr":
            palm, bad = human(D, X, s)
            near = np.convolve(bad, np.ones(5), "same") > 0
            keys[f"palm_{s}"] = {f: (None if bad[f] else p, "smooth") for f, p in enumerate(ungl(palm).tolist()) if bad[f] or not near[f]}      # automatic where it is broken
    keys["chest_rot"] = every(angles(chest))
    for s, k in (("l", 1), ("r", -1)):
        joint, blade = k * .18 * LEFT, k * .04 * LEFT      # the shoulder joint and the inner end of the shoulder blade, from the middle of the shoulder line
        hand = joint + at[f"hand_{s}"]
        for _ in range(6):                            # the shoulder goes with the hand, and the hand with the shoulder
            hand = blade + shoulder(k, hand - joint, smooth) @ (joint - blade) + at[f"hand_{s}"]
        keys |= {f"hand_{s}": every(ungl(turned(chest, hand)) * 100), f"elbow_{s}": every(ungl(np.cross(at[f"hand_{s}"], at[f"elbow_{s}"])))}
    keep = {c: clip[c] for c in ("weapon", "hands", "events") if c in clip}
    W, P, _ = solve(keep | {"name": clip["name"], "length": n, "fps": fps, "life": "none", "captured": True}, keys)
    if own:
        for j in range(1, len(NAMES)):
            W[:, j] = pull(W0[:, j], W[:, j])
        W[:, 0], P[:, 0] = W0[:, 0], P0[:, 0]
    else:                                             # the root follows the hips over the ground, without their sway
        ground, keep, balls = at["pelvis"] * [1, 0, 1], [0, n], [at[f"foot_{s}"] + turn[f"foot_{s}"] @ OURS[f"ball_{s}"] for s in "lr"]
        for a, z, end in ((0, round(.1 * fps), 0), (n - round(.2 * fps), n, n)):      # it waits while both feet stand there, or they slide when the game blends
            if n > fps / 2 and all(ball[a:z + 1, 1].max() < .06 and norm((ball[a:z + 1] - ball[end]) * [1, 0, 1]).max() < .02 for ball in balls):
                ground[a:z + 1] = ground[end]
                keep += range(a, z + 1)
        W[:, 0], P[:, 0] = np.eye(3), soften(ground, 3000, keep=keep, hold=1e6)
    for b, v in turn.items():
        W[:, ix[b]] = v
    P[:, 1] = at["pelvis"]
    for j, b in enumerate(NAMES[2:], 2):
        P[:, j] = P[:, PARENT[j]] + W[:, PARENT[j]] @ OURS[b]
        if b.startswith("thigh"):
            foot, axis = at["foot" + b[5:]], at["knee" + b[5:]]
            W[:, j], W[:, ix["calf" + b[5:]]] = limb(P[:, j], foot, np.cross(foot - P[:, j], axis), .44, .43, -UP, FWD)[:2]
    return W, P, far


# ---------- the two commands ----------
def handed(clip, frames=None):
    """The poses of a clip that Kimodo gets: the frames you picked, or every key with a name, or all keys. The first and the last one always go along,
    and in a combo the one from which the next hit starts.
    Returns their frames, the frames of the take they belong to, and the names of all keys."""
    names = {}
    for k in clip["keys"]:
        names[k["frame"]] = names.get(k["frame"]) or k.get("name", "")
    if clip.get("loop"):
        fail("a loop cannot be handed over: Kimodo knows no loops. Describe the walk or the idle in a prompt, and cut one cycle out of a take.")
    if frames and not all(0 <= f <= clip["length"] for f in frames):
        fail(f"--frames must lie within the clip, 0 to {clip['length']}")
    named = [f for f, name in names.items() if name]
    frames = sorted({0, clip["length"], clip.get("events", {}).get("next", 0), *(frames or (named if len(named) > 2 else names))})
    if len(frames) + 2 > MOST:
        fail(f"{len(frames)} poses are too many, Kimodo takes {MOST - 2}. Pick the ones that matter with --frames (now: {','.join(map(str, frames))})")
    when = LEAD + np.round(np.array(frames) * FPS / clip.get("fps", FPS)).astype(int)
    if (np.diff(when) < 1).any():
        fail(f"some poses are on the same frame at the {FPS} fps of Kimodo. Pick fewer with --frames.")
    if when[-1] + TAIL > LONGEST:
        fail(f"the clip is too long: with the time before and after it Kimodo would have to make {(when[-1] + TAIL) / FPS:.1f} s, and it stops at {LONGEST // FPS}. Hand it over in parts.")
    return frames, when, names


def look(clip, path, W=None, P=None):
    """Measure a take, or a clip that is only known by its poses."""
    fps = clip.get("fps", FPS)
    if W is not None:
        write_glb(path, {"name": Path(path).stem, "fps": fps}, W, P)
    return measure(path, False, fps, clip.get("events", {}), clip.get("weapon"), clip.get("first"))


def send(path, text, out=None, takes=8, seed=1, frames=None):
    clip, chans = read_clip(path)
    given, (frames, when, names) = frames, handed(clip, frames)
    W, P, wrong = solve(clip, chans)
    with tempfile.TemporaryDirectory() as tmp:
        wrong += [b for b in look(clip, f"{tmp}/clip.glb", W, P)[1] if b.startswith(POSED)]
    G, at = on_soma(clip, W[frames], P[frames])
    total = int(when[-1]) + TAIL
    when, pick = np.r_[when[0] - HOLD, when, when[-1] + HOLD], np.r_[0, np.arange(len(frames)), len(frames) - 1]      # at rest before and after, so that the clip joins others
    parent = [list(SOMA).index(p) if p else None for p, _, _ in SOMA.values()]
    local = [G[:, j] if p is None else back(G[:, p]) @ G[:, j] for j, p in enumerate(parent)]
    spin = np.stack([rotvec(m) for m in local], 1)
    out = Path(out or f"{clip['name']}_kimodo")
    out.mkdir(parents=True, exist_ok=True)
    (out / "constraints.json").write_text(json.dumps([{"type": "fullbody", "frame_indices": when.tolist(), "local_joints_rot": spin[pick].round(5).tolist(), "root_positions": at[pick, 0].round(5).tolist()}]))
    text = " ".join(text.split())
    (out / "meta.json").write_text(json.dumps({"text": text, "duration": (total + .5) / FPS, "num_samples": takes, "seed": seed}, indent=1))      # Kimodo rounds down to whole frames
    quote = lambda p: f'"{p}"' if " " in str(p) else str(p)
    results = out.with_name(f"{clip['name']}_takes")
    print("\n".join([f"HANDED OVER  {clip['name']}: {len(frames)} poses in {out}", "  " + ", ".join(f"f{f} {names.get(f, '')}".strip() for f in frames),
                     f"  Kimodo makes {total} frames ({total / FPS:.1f} s). Your clip is f{LEAD} to f{total - TAIL} of every take."]
                    + (["", "FIX THIS FIRST  Kimodo keeps your poses exactly as they are, so every take would have it too"] + [f"  {x}" for x in wrong] if wrong else [])
                    + (["  NOTE  the prompt has more than one full stop. Kimodo was made for one sentence"] if "." in text.rstrip(".") else [])
                    + ["", "RUN", f"  kimodo_gen --input_folder {quote(out)} --model {MODEL} --bvh --bvh_standard_tpose --output {quote(results)}", "", "THEN",
                       f"  python {quote(Path(__file__))} best {quote(results)} --clip {quote(path)} --sent {quote(out)}" + (f" --frames {','.join(map(str, given))}" if given else "")]))
    return out


def shake(data):
    """How much a body jitters: the average jolt of its joints in cm, away from the fastest moment."""
    X, _, B, *_ = data
    v = norm(np.diff(X[:, [j for b, j in B.items() if b.startswith(("pelvis", "head", "hand", "foot", "chest"))]], 3, axis=0)).mean(1) * 100
    return float(np.sort(v)[:max(1, int(len(v) * .8))].mean())


def compare(rows, frames, fps, path):
    """One row of pictures per take, on the same frames, because the numbers say what is broken and not what looks good."""
    boxes = [(name, *painter(data)[:2]) for name, data in rows]
    views = [view(-35, 8) for _, view, _ in boxes]
    wide = max(120, max(w for _, w in views))
    sheet = Image.new("RGB", (110 + wide * len(frames), 20 + H * len(rows)), "white")
    d = ImageDraw.Draw(sheet)
    for r, ((name, _, draw), (proj, w)) in enumerate(zip(boxes, views)):
        d.text((4, 20 + H * r + H // 2), name, fill="#444")
        for c, f in enumerate(frames):
            draw(d, proj, f, 110 + wide * c + (wide - w) // 2, 20 + H * r)
    for c, f in enumerate(frames):
        d.text((114 + wide * c, 4), f"f{f}  {f * 1000 / fps:.0f} ms", fill="black")
    sheet.save(path)


def best(paths, clip_path=None, outdir="out", frames=None, first=0, last=None, hands="relaxed", sent=None):
    paths = [p if p.exists() else p.with_name(p.name + ".bvh") for p in map(Path, paths)]                    # a single take gets no folder
    files = [f for p in paths for f in (sorted(q for q in p.iterdir() if q.suffix.lower() in (".bvh", ".glb")) if p.is_dir() else [p] if p.exists() else [])]
    if not files:
        fail(f"no takes in {', '.join(map(str, paths))}. Run Kimodo with --bvh --bvh_standard_tpose.")
    clip, chans, own, picked, at = {"name": "", "hands": dict.fromkeys("lr", hands)}, None, None, None, slice(first, last)
    if clip_path:
        clip, chans = read_clip(clip_path)
        (picked, when, _), own = handed(clip, frames), solve(clip, chans)[:2]
        if sent:
            when = json.loads((Path(sent) / "constraints.json").read_text())[0]["frame_indices"][1:-1]
            if len(when) != len(picked):
                fail(f"{len(when)} poses were handed over in {sent}, and the clip has {len(picked)} now ({','.join(map(str, picked))}). Name the same ones with --frames, or make new takes.")
        at = np.interp(np.arange(clip["length"] + 1), picked, when)
    fps, events, folder, rows = clip.get("fps", FPS), clip.get("events", {}), Path(outdir), []
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for f in files:
            W = P = far = None
            if f.suffix.lower() == ".bvh":            # a .glb, from Kimodo inside Unreal, is on its character already: it is only ranked
                W, P, far = finish(*read_take(f, at), clip, chans, own, picked)
            R, bad, data = look(clip, f"{tmp}/take.glb" if P is not None else f, W, P)
            rows.append({"name": f.stem, "file": f, "off": far, "rank": (len(bad), (far or 0) / 5 + shake(data)), "bad": bad, "W": W, "P": P, "data": data})
        rows.sort(key=lambda r: r["rank"])
        mine = [("your clip", look(clip, f"{tmp}/own.glb", *own)[2])] if own else []
    win = rows[0]
    out = str(folder / (f"{clip['name']}_kimodo" if clip_path else f"{win['name']}_clean"))
    print(f"TAKES  best first, pictures of all of them: {out}_takes.png")
    for i, r in enumerate(rows, 1):
        print(f"  {i}. {r['name']}: " + (f"{len(r['bad'])} problem{'s' * (len(r['bad']) > 1)}" if r["bad"] else "no problems")
              + (f", {r['off']:.0f} cm off your poses before it was pulled to them" if r["off"] is not None and own else "") + "".join(f"\n       {b.split(':')[0][:110]}" for b in r["bad"]))
    n = min(r["data"][4] for r in rows)
    marks = sorted({*np.linspace(0, n, 10).round().astype(int).tolist(), *(f for _, f, _ in windows(events) if f <= n)})
    compare(mine + [(f"{i}. {r['name']}", r["data"]) for i, r in enumerate(rows, 1)], marks, fps, f"{out}_takes.png")
    print(f"\nTHE BEST ONE  {win['name']}" + (f", finished as {out}.glb" if win["W"] is not None else ": it is on its character already, use it as it is"))
    R, bad, data = look(clip, f"{out}.glb", win["W"], win["P"]) if win["W"] is not None else look(clip, win["file"])
    poses = {k["frame"]: k.get("name", "") for k in clip.get("keys", []) if k["frame"] <= n}
    pictures(data, out, sorted(poses) or marks, poses, events)
    report(R, bad, [], out)
    return rows


# ---------- tests ----------
def soma_bvh(path, G, hips):
    """Test helper: a take the way Kimodo writes it with --bvh_standard_tpose."""
    joints, rows = list(SOMA), [np.zeros((len(G), 6))]
    out = ["HIERARCHY", "ROOT Root", "{", "OFFSET 0 0 0", "CHANNELS 6 Xposition Yposition Zposition Zrotation Yrotation Xrotation"]

    def joint(name):
        j, p = joints.index(name), SOMA[name][0]
        r = back(G[:, joints.index(p)]) @ G[:, j] if p else G[:, j]
        turn = np.degrees(np.stack([np.arctan2(r[:, 1, 0], r[:, 0, 0]), -np.arcsin(np.clip(r[:, 2, 0], -1, 1)), np.arctan2(r[:, 2, 1], r[:, 2, 2])], 1))
        out.extend([f"JOINT {name}", "{", "OFFSET " + " ".join(map(str, OFF[name] * 100 if p else UP * 100)),
                    f"CHANNELS {'3' if p else '6 Xposition Yposition Zposition'} Zrotation Yrotation Xrotation"])
        rows.append(turn if p else np.c_[hips * 100, turn])
        for kid in (k for k in joints if SOMA[k][0] == name):
            joint(kid)
        out.append("}")

    joint("Hips")
    out.extend(["}", "MOTION", f"Frames: {len(G)}", f"Frame Time: {1 / FPS}"] + [" ".join(map(str, r)) for r in np.concatenate(rows, 1)])
    Path(path).write_text("\n".join(out))


def selftest():
    import contextlib, io
    folder, ix = Path(__file__).resolve().parents[1] / "references" / "examples", {b: j for j, b in enumerate(NAMES)}
    joint, rng = {j: i for i, j in enumerate(SOMA)}, np.random.default_rng(1)
    apart = lambda a, b: norm(a - b) * 100
    knee = lambda a, b, c: np.degrees(np.arccos(np.clip((unit(b - a) * unit(c - b)).sum(-1), -1, 1)))
    names = lambda bad: {b.split("  ")[0] for b in bad}

    def quiet(what, *args, **more):
        with contextlib.redirect_stdout(io.StringIO()) as said:
            return what(*args, **more), said.getvalue()

    def refused(what, *args, **more):
        try:
            quiet(what, *args, **more)
        except SystemExit as e:
            return str(e)
        raise AssertionError(f"{what.__name__}{args[1:]} {more} must be refused")

    def wobble(n, size):
        """A few slow waves, so that a take differs from the clip as takes do."""
        t = np.arange(n) / FPS
        return size * sum(np.sin(2 * np.pi * (rng.uniform(.4, 1.8, 3) * t[:, None] + rng.uniform(size=3))) * rng.normal(size=3) for _ in range(3)) / 1.7

    def take(name, path, turn=0, change=None):
        """The movement of an example as a Kimodo take, with every joint off by some degrees."""
        clip, chans = read_clip(folder / f"{name}.json")
        W, P, _ = solve(clip, chans)
        when = np.clip(np.arange(-LEAD, clip["length"] + TAIL + 1), 0, clip["length"])
        G, at = (v[when].copy() for v in on_soma(clip, W, P))
        hips = at[:, 0] + wobble(len(when), turn / 400)
        for j in range(len(SOMA)):
            G[:, j] = turns(np.radians(wobble(len(when), turn))) @ G[:, j]
        if change:
            change(G, hips)
        soma_bvh(path, G, hips)
        return clip, chans, W, P

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        # what Kimodo gets: the poses of the clip on its own skeleton, at the right time
        for name in ("jab", "roundhouse", "greatsword_heavy"):
            clip, chans = read_clip(folder / f"{name}.json")
            W, P, _ = solve(clip, chans)
            out, said = quiet(send, folder / f"{name}.json", "A person  attacks.", tmp / name)
            (data,), meta = (json.loads((out / f"{f}.json").read_text()) for f in ("constraints", "meta"))
            frames, spin, hips = np.array(data["frame_indices"]), np.array(data["local_joints_rot"]), np.array(data["root_positions"])
            keys, when, _ = handed(clip)
            assert data["type"] == "fullbody" and spin.shape == (len(frames), 30, 3) and hips.shape == (len(frames), 3) and len(frames) <= MOST, spin.shape
            assert frames[1:-1].tolist() == when.tolist() == [LEAD + k for k in keys] and (np.diff(frames) > 0).all(), frames
            assert int(meta["duration"] * FPS) == frames[-1] + TAIL - HOLD and meta["text"] == "A person attacks." and f"--input_folder {out}" in said, meta
            assert "FIX THIS FIRST" not in said, said
            turn, at = [], []                         # built up again from the file, joint by joint
            for j, (p, _, _) in enumerate(SOMA.values()):
                local, up = turns(spin[:, j]), joint.get(p)
                turn.append(turn[up] @ local if p else local)
                at.append(at[up] + turn[up] @ OFF[list(SOMA)[j]] if p else hips)
            here = P[[keys[0], *keys, keys[-1]]]
            for side, s, _ in SIDES:
                toes, ball = at[joint[side + "ToeBase"]], here[:, ix[f"ball_{s}"]]
                stands = ball[:, 1] < .03
                assert np.abs(toes[stands, 1] - .02).max() < .004 and np.ptp(toes[stands] * [1, 0, 1] - ball[stands] * [1, 0, 1] * .983, axis=0).max() < .01, f"{name}: the {side.lower()} foot is not planted"
                for theirs, mine in (("Leg", "Shin", "Foot"), ("thigh", "calf", "foot")), (("Arm", "ForeArm", "Hand"), ("upperarm", "lowerarm", "hand")):
                    if name == "greatsword_heavy" and s == "l" and mine[0] == "upperarm":
                        continue                      # this hand goes where the grip is
                    gap = knee(*(at[joint[side + b]] for b in theirs)) - knee(*(here[:, ix[f"{b}_{s}"]] for b in mine))
                    assert np.abs(gap).max() < 5, f"{name}: {side} {theirs[1]} is bent {np.abs(gap).max():.0f} deg differently"
            if name == "greatsword_heavy":
                grip = apart(at[joint["LeftHand"]], at[joint["RightHand"]]) - apart(here[:, ix["hand_l"]], here[:, ix["hand_r"]])
                assert np.abs(grip).max() < 1, f"the hands are {np.abs(grip).max():.0f} cm further apart than the grip"
                points = lambda a, b, c: across(b - a, unit(c - a))
                theirs, mine = points(*(at[joint[f"Left{j}"]] for j in ("Arm", "ForeArm", "Hand"))), points(*(here[:, ix[f"{b}_l"]] for b in ("upperarm", "lowerarm", "hand")))
                assert (theirs * mine).sum(1).min() > .9, "the elbow of the second hand points another way"

        # Kimodo keeps the poses as they are, so what is wrong with them is said before they go
        bent = json.loads((folder / "jab.json").read_text())
        bent["keys"][2]["pose"]["foot_l_rot"] = {"tilt": -70}
        (tmp / "bent.json").write_text(json.dumps(bent))
        said = quiet(send, tmp / "bent.json", "A person jabs.", tmp / "bent")[1].split("FIX THIS FIRST")
        assert len(said) == 2 and "BROKEN ANKLE  foot_l" in said[1], said[0]

        # a take that is the clip itself comes back as the clip
        for name in ("jab", "roundhouse", "greatsword_heavy"):
            clip, chans, W, P = take(name, tmp / "same.bvh")
            keys, when, _ = handed(clip)
            W2, P2, far = finish(*read_take(tmp / "same.bvh", np.interp(np.arange(clip["length"] + 1), keys, when)), clip, chans, (W, P), keys)
            assert far < 4 and apart(P2, P).mean() < .3 and apart(P2, P).max() < 6, f"{name} comes back {apart(P2, P).mean():.1f} cm off on average, {apart(P2, P).max():.1f} at most"

        # takes that miss the poses are pulled to them, what they do in between stays, and the better take wins
        def glide(G, hips):
            hips[LEAD + 14:, 2] += np.linspace(0, .3, len(hips) - LEAD - 14)
        clip, chans, W, P = take("cross_punch", tmp / "t_0.bvh", 9)
        take("cross_punch", tmp / "t_1.bvh", 2)
        take("cross_punch", tmp / "t_2.bvh", 2, glide)
        rows, said = quiet(best, [tmp / "t_0.bvh", tmp / "t_1.bvh", tmp / "t_2.bvh"], folder / "cross_punch.json", tmp / "out")
        keys, _, _ = handed(clip)
        assert rows[0]["name"] == "t_1" and rows[-1]["off"] > 8 and "1. t_1" in said, said
        for r in rows:
            assert apart(r["P"][keys], P[keys]).max() < .1 and np.abs(r["W"][keys] - W[keys]).max() < .01, f"{r['name']} misses a pose by {apart(r['P'][keys], P[keys]).max():.1f} cm"
            for s in "lr":
                ball = r["P"][:, ix[f"ball_{s}"]] * [1, 0, 1]
                slip = max(apart(ball[a:z + 1], ball[a]).max() for a, z in zip(keys, keys[1:]) if apart(ball[a], ball[z]) < 1)
                assert slip < .5, f"{r['name']}: a foot that stands on one spot in two poses slips {slip:.1f} cm in between"
        assert apart(rows[1]["P"], P).max() > 4 and not rows[0]["bad"], "the movement between the poses must come from the take"
        for end in (".glb", ".gif", "_sheet.png", "_takes.png"):
            assert (tmp / "out" / f"cross_punch_kimodo{end}").stat().st_size > 1000, end
        again, _ = quiet(best, [tmp / "out" / "cross_punch_kimodo.glb"], folder / "cross_punch.json", tmp / "again")      # a finished .glb is only ranked
        assert again[0]["bad"] == rows[0]["bad"] and not (tmp / "again" / "cross_punch_kimodo.glb").exists(), again[0]["bad"]

        # two small clips, and what comes out when one is the take for the other
        def small(*keys):
            (tmp / "small.json").write_text(json.dumps({"name": "small", "length": keys[-1][0], "life": "none", "keys": [{"frame": f, "pose": pose} for f, pose in keys]}))
            clip, chans = read_clip(tmp / "small.json")
            return clip, chans, solve(clip, chans)[:2]

        def onto(mine, other, *poses):
            clip, chans, own = mine
            G, at = on_soma(clip, *other[2])
            soma_bvh(tmp / "small.bvh", G, at[:, 0])
            return finish(*read_take(tmp / "small.bvh", np.arange(clip["length"] + 1.)), clip, chans, own, list(poses))[1:]

        # a folded leg swings through under low hips, and the take is late there: its knee must not jump
        dash = lambda late: small(*((f, {"hips": [x, 0, 55], "foot_r": [r, 9, z], "foot_l": [l, -9, 10], "ankle_l": "loose", "ankle_r": "loose"})
                                    for f, x, r, z, l in ((0, 0, -45, 20, 40), (8, 120 - late, 118 - late / 3, 30, 112), (16, 240, 282, 20, 192))))
        P, far = onto(dash(0), dash(30), 0, 8, 16)
        jump = norm(np.diff(P[:, ix["calf_r"]] - P[:, 1], 2, axis=0)).max() * 100
        assert far > 25 and jump < 12, f"the knee jumps {jump:.0f} cm in a take that is {far:.0f} cm off"

        # the clip takes a step, and the take drags that foot over the floor
        step = lambda *way: small(*((f, {"hips": [f, 0, 92], "foot_l": [15, -9, 0], "foot_r": [x, 9, up]}) for f, x, up in ((0, -25, 0), *way, (12, 5, 0))))
        P, _ = onto(step((6, -10, 8)), step(*((f, -25 + 2.5 * f, 0) for f in range(1, 12))), 0, 12)
        up = P[:, ix["ball_r"], 1] * 100
        assert up[6] > 4 > 2.1 > up[[0, 12]].max(), f"the foot is {up[6]:.1f} cm up in the middle of its step"

        # the clip can be re-timed afterwards: here its wind-up gets 5 frames longer
        send_to, _ = quiet(send, folder / "cross_punch.json", "A person punches.", tmp / "sent")
        late = json.loads((folder / "cross_punch.json").read_text())
        late |= {"length": late["length"] + 5, "events": {e: f + 5 for e, f in late["events"].items()}, "keys": [k | {"frame": k["frame"] + 5 * (k["frame"] > 0)} for k in late["keys"]]}
        (tmp / "late.json").write_text(json.dumps(late))
        fits, _ = quiet(best, [tmp / "t_1.bvh"], tmp / "late.json", tmp / "late", sent=send_to)
        loose, _ = quiet(best, [tmp / "t_1.bvh"], tmp / "late.json", tmp / "late")
        assert fits[0]["off"] < 5 < 3 * fits[0]["off"] < loose[0]["off"] and not fits[0]["bad"], (fits[0]["off"], loose[0]["off"], fits[0]["bad"])
        assert "poses were handed over" in refused(best, [tmp / "t_1.bvh"], tmp / "late.json", tmp / "no", frames=[5, 10], sent=send_to)

        # without a clip: the faults that Kimodo makes are repaired, and the root comes along
        def faults(G, hips):
            for f, a in zip(range(40, 52), np.linspace(0, 200, 12)):
                G[f, joint["RightHand"]] = G[f, joint["RightHand"]] @ rot(np.array([[a, 120., 0]]))[0]
            G[44:50, joint["RightFoot"]] = G[44:50, joint["RightFoot"]] @ rot(np.array([[-95., 0, 0]]))[0]
            hips[60:66, 1] -= .05
            hips[:, 2] += np.linspace(0, 1.2, len(hips))
        clip, _, W, _ = take("side_kick", tmp / "broken.bvh", 0, faults)
        before = names(measure(tmp / "broken.bvh")[1])
        rows, _ = quiet(best, [tmp / "broken"], None, tmp / "clean")      # a single take gets no folder from Kimodo
        after = names(rows[0]["bad"])
        assert {"BROKEN WRIST", "SPINNING HAND", "BROKEN ANKLE", "THROUGH THE FLOOR", "ROOT LEFT BEHIND"} <= before, before
        assert not after & {"BROKEN WRIST", "SPINNING HAND", "BROKEN ANKLE", "THROUGH THE FLOOR", "ROOT LEFT BEHIND"}, after
        palm, was = (w[:, ix["hand_r"]] @ -UP for w in (rows[0]["W"][LEAD:][:clip["length"] + 1], W))
        assert (palm * was).sum(1).min() > np.cos(np.radians(45)), "the palm must not follow a broken wrist"
        short, _ = quiet(best, [tmp / "broken.bvh"], None, tmp / "clean", first=20, last=50)
        assert short[0]["data"][4] == 30, "--first and --last cut the take"

        # the root waits while both feet stand at the end, also when the hips are still on their way
        take("jab", tmp / "calm.bvh")
        P = quiet(best, [tmp / "calm.bvh"], None, tmp / "calm", last=LEAD + 20)[0][0]["P"][-7:] * [1, 0, 1]
        assert apart(P[:, 1], P[-1, 1]).max() > 1.5 and apart(P[:, 0], P[-1, 0]).max() < .5, (apart(P[:, 1], P[-1, 1]).max(), apart(P[:, 0], P[-1, 0]).max())

        # a hit of a combo: the pose from which the next one goes on is handed over too, and this one ends on guard, not where it began
        clip, _, _, P = take("fists_2_cross", tmp / "hit.bvh", 2)
        keys, _, _ = handed(clip)
        rows, _ = quiet(best, [tmp / "hit.bvh"], folder / "fists_2_cross.json", tmp / "hit")
        assert clip["events"]["next"] in keys and apart(rows[0]["P"][keys], P[keys]).max() < .1 and not rows[0]["bad"], (keys, rows[0]["bad"])

        # what cannot work is refused
        assert "loop" in refused(send, folder / "walk.json", "A person walks.", tmp / "no")
        assert "too many" in refused(send, folder / "flurry_fists.json", "A person fights.", tmp / "no", frames=list(range(20)))
        assert "within the clip" in refused(send, folder / "jab.json", "A person jabs.", tmp / "no", frames=[5, 90])
        long = json.loads((folder / "jab.json").read_text()) | {"length": 270}
        (tmp / "long.json").write_text(json.dumps(long))
        assert "too long" in refused(send, tmp / "long.json", "A person jabs.", tmp / "no")
        assert "does not hold" in refused(best, [tmp / "t_1.bvh"], folder / "ogre_slam.json", tmp / "no")
        assert "no takes" in refused(best, [tmp / "nothing"], None, tmp / "no")
        (tmp / "other.bvh").write_text((tmp / "t_1.bvh").read_text().replace("LeftShin", "LeftKnee"))
        assert "LeftShin" in refused(best, [tmp / "other.bvh"], None, tmp / "no")
        assert not (tmp / "no" / "meta.json").exists()
    print("selftest ok")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    listed = lambda s: [int(x) for x in s.split(",")]
    c = sub.add_parser("send", help="key poses -> a folder for Kimodo, and the command")
    c.add_argument("clip")
    c.add_argument("prompt", help='one sentence: "A person ..."')
    c.add_argument("-o", "--out", help="folder to write (default: <clip name>_kimodo)")
    c.add_argument("--takes", type=int, default=8)
    c.add_argument("--seed", type=int, default=1)
    c.add_argument("--frames", type=listed, help="which poses to hand over, such as 0,5,8,28 (default: every key with a name)")
    c = sub.add_parser("best", help="takes -> the best one, finished")
    c.add_argument("takes", nargs="+", help="a folder of .bvh files, or the files. A .glb exported from Unreal is ranked as it is")
    c.add_argument("--clip", help="the clip they were made for")
    c.add_argument("--sent", help="the folder that send wrote, so that a clip you re-timed since then still fits its takes")
    c.add_argument("-o", "--out", default="out")
    c.add_argument("--frames", type=listed, help="the same as for send, if you used it there")
    c.add_argument("--first", type=int, default=0, help="without --clip: the frame to start on")
    c.add_argument("--last", type=int, help="without --clip: the frame to end on")
    c.add_argument("--hands", default="relaxed", choices=list(HANDS), help="without --clip: the pose of the fingers")
    sub.add_parser("selftest")
    a = ap.parse_args()
    if a.cmd == "send":
        send(a.clip, a.prompt, a.out, a.takes, a.seed, a.frames)
    elif a.cmd == "best":
        best(a.takes, a.clip, a.out, a.frames, a.first, a.last, a.hands, a.sent)
    else:
        selftest()


if __name__ == "__main__":
    main()
