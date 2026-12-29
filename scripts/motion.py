"""Turn key poses into a skinned .glb, and measure any humanoid .glb or .bvh clip.

  python motion.py build clip.json [-o outdir] [--stepped]   key poses -> .glb + preview + report
  python motion.py build hit_1.json hit_2.json hit_3.json    the same for every hit of a combo, and then the combo as the game plays it, one hit per click
  python motion.py check clip.glb  [-o outdir] [--loop] [--hits 9,24] [--weapon r:90] [--fps 30]   (or clip.gltf, or clip.bvh in centimetres)
  python motion.py check hit_1.glb hit_2.glb hit_3.glb --hits 6,6,7 --next 12,12    a combo from another program, one clip per hit
  python motion.py selftest

Clip format: ../references/clip-format.md. Needs numpy and Pillow.
Maths runs in glTF space: metres, Y up, +Z forward, +X = the character's LEFT.
"""
import argparse, base64, json, struct, subprocess, sys
from functools import lru_cache
from itertools import takewhile
from pathlib import Path
from urllib.parse import unquote

import numpy as np
from PIL import Image, ImageDraw

UP, FWD, LEFT = np.array([0., 1, 0]), np.array([0., 0, 1]), np.array([1., 0, 0])
unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)
norm = lambda v: np.linalg.norm(v, axis=-1)
turned = lambda m, v: np.einsum("fij,fj->fi", m, v)                       # one matrix and one vector per frame
across = lambda v, a: unit(v - (v * a).sum(-1, keepdims=True) * a)        # the part of v at right angles to a


def gl(v):
    """[forward, right, up] -> glTF axes. Units are left alone."""
    v = np.asarray(v, float)
    return np.stack([-v[..., 1], v[..., 2], v[..., 0]], -1)


def ungl(v):
    """And back: glTF axes -> [forward, right, up]."""
    return np.stack([v[..., 2], -v[..., 0], v[..., 1]], -1)


# Fingers: where each one starts in the hand (along the hand, to the thumb, to the palm) and how long its three bones are, in cm.
FINGERS = {"thumb": ((1.4, 2.4, .6), (5.8, 2.4, 2.8)), "index": ((9.8, 2.9, 0), (3.6, 2.6, 2.3)), "middle": ((9.6, .4, 0), (4.1, 2.7, 2.5)),
           "ring": ((9.1, -2.1, 0), (3.8, 2.5, 2.4)), "pinky": ((8.5, -4.4, 0), (2.9, 2.1, 2.1))}
THUMB, FOLD = np.array([.72, .62, .31]), np.array([.37, -.72, .59])     # in those axes: where the thumb points at rest, and which way it folds, over the fingers

# name: (parent, rest position [forward, right, up] in cm, box half-thickness in cm). Unreal mannequin names, T-pose, palms down.
# weapon_l and weapon_r have no box: they say where a held weapon sits and which way it points.
BONES = {"root": (None, (0, 0, 0), 0), "pelvis": ("root", (0, 0, 96), 10), "spine_01": ("pelvis", (0, 0, 106), 10),
         "spine_02": ("spine_01", (0, 0, 118), 11), "spine_03": ("spine_02", (0, 0, 130), 12),
         "neck_01": ("spine_03", (0, 0, 150), 5), "head": ("neck_01", (0, 0, 160), 8)}
for s, k in (("l", -1), ("r", 1)):
    BONES |= {f"clavicle_{s}": ("spine_03", (0, 4 * k, 145), 5), f"upperarm_{s}": (f"clavicle_{s}", (0, 18 * k, 145), 4.5),
              f"lowerarm_{s}": (f"upperarm_{s}", (0, 46 * k, 145), 3.5), f"hand_{s}": (f"lowerarm_{s}", (0, 72 * k, 145), 3),
              f"thigh_{s}": ("pelvis", (0, 10 * k, 96), 7), f"calf_{s}": (f"thigh_{s}", (0, 10 * k, 52), 5),
              f"foot_{s}": (f"calf_{s}", (0, 10 * k, 9), 4), f"ball_{s}": (f"foot_{s}", (14, 10 * k, 2), 3.5),
              f"weapon_{s}": (f"hand_{s}", (0, 80 * k, 142), 0)}
TIP = {"head": (0, 0, 180), "hand_l": (0, -81.5, 145), "hand_r": (0, 81.5, 145), "ball_l": (21, -10, 2), "ball_r": (21, 10, 2)}
for s, k in (("l", -1), ("r", 1)):
    for finger, (at, bones) in FINGERS.items():
        spot, way = np.array(at), THUMB / np.linalg.norm(THUMB) if finger == "thumb" else np.array([1, 0, 0])
        for i, size in enumerate(bones, 1):
            BONES[f"{finger}_0{i}_{s}"] = (f"{finger}_0{i - 1}_{s}" if i > 1 else f"hand_{s}", (spot[1], (72 + spot[0]) * k, 145 - spot[2]), .8)
            spot = spot + way * size
        TIP[f"{finger}_03_{s}"] = (spot[1], (72 + spot[0]) * k, 145 - spot[2])
NAMES = list(BONES)
PARENT = [NAMES.index(BONES[n][0]) if BONES[n][0] else -1 for n in NAMES]
REST = gl([BONES[n][1] for n in NAMES]) / 100

ROT = ("lean", "tilt", "turn")
DEFAULTS = {"root": [0, 0], "root_turn": [0], "hips": [0, 0, 94], "hips_rot": [0, 0, 0], "chest_rot": None, "head_rot": [0, 0, 0],
            "foot_l": [14, -10, 0], "foot_r": [14, 10, 0], "foot_l_rot": [0, 0, 0], "foot_r_rot": [0, 0, 0],
            "hand_l": [4, -26, -52], "hand_r": [4, 26, -52], "elbow_l": None, "elbow_r": None,
            "blade_l": None, "blade_r": None, "palm_l": None, "palm_r": None, "wrist_l": [0, 0], "wrist_r": [0, 0],
            "fingers_l": None, "fingers_r": None, "ankle_l": None, "ankle_r": None}
PALM = {"in": (0, 1, 0), "out": (0, -1, 0), "down": (0, 0, -1), "up": (0, 0, 1), "back": (-1, 0, 0), "forward": (1, 0, 0)}   # left hand; the right is mirrored
WRIST = ("bend", "side")                                  # of a hand: to the palm, to the thumb. Of a foot in the air: toes pointed, sole turned in
ANKLE = {"point": (45, 0), "loose": (25, 0), "flex": (-15, 0)}
AUTO = float("nan")                                       # a tilt that was left out: solve() works it out from the pose
# Hand poses. First how an empty wrist rests with it (bent to the palm, to the thumb: never dead straight) and how many seconds it trails the forearm.
# Then degrees: the thumb (round to the front of the palm, in to the fingers, and the fold of its two other joints), and index to little finger (three bends,
# and spread to the thumb).
HANDS = {"fist": ((-3, 9, .006), (25, -2, 54, 50), (77, 94, 76, 0), (75, 97, 78, 0), (75, 96, 78, 0), (76, 92, 76, 2)),
         "grip": ((-3, 9, .006), (22, 20, 64, 20), (52, 78, 56, 2), (66, 82, 58, 0), (70, 80, 58, 0), (72, 78, 56, 2)),
         "relaxed": ((10, 4, .034), (40, -2, 20, 28), (15, 29, 15, 2), (20, 34, 17, 0), (25, 36, 17, -1), (29, 35, 16, -3)),
         "open": ((2, 4, .03), (20, -4, 6, 12), (3, 11, 6, 4), (4, 12, 7, 0), (6, 13, 7, -3), (8, 14, 7, -8)),
         "flat": ((0, 2, .015), (-14, 26, 4, 4), (0, 3, 2, -1), (0, 3, 2, 0), (0, 3, 2, 1), (0, 4, 2, 3)),
         "spread": ((-6, 2, .02), (-6, -14, -4, -8), (-8, 6, 3, 13), (-8, 6, 3, 3), (-8, 7, 3, -8), (-8, 8, 4, -20)),
         "claw": ((-10, 2, .015), (36, -8, 26, 38), (-4, 58, 44, 9), (-4, 60, 44, 2), (-2, 60, 44, -6), (0, 58, 42, -14)),
         "point": ((-2, 6, .01), (25, -2, 54, 50), (4, 8, 5, 0), (75, 97, 78, 0), (75, 96, 78, 0), (76, 92, 76, 2))}
HANDS = {name: np.array([x for part in v for x in part], float) for name, v in HANDS.items()}
GIVE = np.array([0, .2, .2, .2] + [.6, .5, .3, 0] * 4)    # how a loose hand shares out a bend over its joints
SLACK = np.array([0, 0, 4, 6] + [15, 14, 10, 0] + [7, 7, 5, 0] + [4, 5, 3, 0] + [3, 4, 3, 0])     # how far a fist opens when nothing is being hit (degrees)
EASES = ("smooth", "linear", "hold", "accelerate", "settle")


def fail(msg):
    sys.exit(f"ERROR: {msg}")


# ---------- key poses -> curves ----------
def read_clip(path, known=None):
    """A clip, and its keys sorted by control. known: the clips that were solved before this one, see solved()."""
    clip = json.loads(Path(path).read_text(encoding="utf-8"))
    for k in ("name", "length", "keys"):
        if k not in clip:
            fail(f"clip is missing '{k}'")
    chans = {}
    for key in clip["keys"]:
        f, ease = key["frame"], key.get("ease", "smooth")
        if not 0 <= f <= clip["length"]:
            fail(f"key at frame {f} is outside 0..{clip['length']}")
        if ease not in EASES:
            fail(f"frame {f}: ease '{ease}' is not one of {EASES}")
        for name, v in key["pose"].items():
            if name not in DEFAULTS:
                fail(f"frame {f}: unknown control '{name}'. Known: {', '.join(DEFAULTS)}")
            parts = ROT if name.endswith("_rot") else WRIST if name.startswith(("wrist", "ankle")) else None
            if v is None:                             # back to automatic
                if not name.startswith(("elbow", "palm", "ankle")):
                    fail(f"frame {f}: {name} cannot be null, only an elbow, a palm or an ankle can go back to automatic")
                chans.setdefault(name, {})[f] = (None, ease)
                continue
            if name.startswith("ankle") and isinstance(v, str) and v in ANKLE:
                v = dict(zip(WRIST, ANKLE[v]))
            if parts:
                if not isinstance(v, dict) or set(v) - set(parts):
                    fail(f"frame {f}: {name} takes an object with {parts}" + (f" or one of: {', '.join(ANKLE)}" if name.startswith("ankle") else ""))
                v = [v.get(a, AUTO if (name, a) in (("hips_rot", "tilt"), ("chest_rot", "tilt")) else 0) for a in parts]
            if name.startswith("fingers"):
                if v not in HANDS if isinstance(v, str) else not isinstance(v, (int, float)) or not 0 <= v <= 1:
                    fail(f"frame {f}: {name} is '{v}': use one of {', '.join(HANDS)}, or a number from 0 (flat) to 1 (fist)")
                chans.setdefault(name, {})[f] = (HANDS[v] if isinstance(v, str) else HANDS["flat"] + v * (HANDS["fist"] - HANDS["flat"]), ease)
                continue
            if isinstance(v, str):
                if not name.startswith("palm") or v not in PALM:
                    fail(f"frame {f}: '{v}' is not a value for {name}. A palm takes [forward, right, up] or one of: {', '.join(PALM)}")
                v = np.array(PALM[v]) * (1, 1 if name[-1] == "l" else -1, 1)
            v = [float(x) for x in np.atleast_1d(v)]
            want = len(parts or DEFAULTS[name] or [0, 0, 0])
            if len(v) != want:
                fail(f"frame {f}: {name} needs {want} number(s), got {len(v)}")
            if name.startswith(("elbow", "palm", "blade")) and not any(v):
                fail(f"frame {f}: {name} is a direction, so it cannot be all zeros")
            chans.setdefault(name, {})[f] = (v, ease)
    if isinstance(clip.get("hands"), str):            # one word for both
        clip["hands"] = dict.fromkeys("lr", clip["hands"])
    weapon = clip.get("weapon", {})
    free = "l" if weapon.get("hand", "r") == "r" else "r"
    unused = [c for c in (f"hand_{free}", f"palm_{free}", f"wrist_{free}", f"blade_{free}") if c in chans]
    if weapon.get("offhand") and unused:
        fail(f"{', '.join(unused)} has keys, but weapon.offhand locks that hand to the grip so they would be ignored. "
             f"One-handed weapon: remove offhand. Two-handed: remove the {', '.join(unused)} keys.")
    for s in "lr":
        if {f"blade_{s}", f"wrist_{s}"} <= set(chans):
            fail(f"wrist_{s} has keys, but blade_{s} already decides how that wrist bends, so they would be ignored. Remove one of the two.")
        if clip.get("hands", {}).get(s, "fist") not in HANDS:
            fail(f"hands.{s} is '{clip['hands'][s]}': use one of {', '.join(HANDS)}")
    if clip.get("life", "ready") not in ("none", *LIFE):
        fail(f"life is '{clip['life']}': use one of none, {', '.join(LIFE)}")
    for name, frame in clip.get("events", {}).items():
        if not 0 <= frame <= clip["length"]:
            fail(f"event '{name}' at frame {frame} is outside the clip")
    if {"stance", "after"} & set(clip) or "next" in clip.get("events", {}):
        connect(clip, chans, Path(path).parent, {} if known is None else known)
    return clip, chans


def solved(path, known):
    """A clip, its keys, its pose on every frame and what solve() had to say. Every hit of a combo needs the one before it, so nothing is worked out twice."""
    path = Path(path).resolve()
    if path not in known:
        known[path] = None
        clip, chans = read_clip(path, known)
        known[path] = clip, chans, *solve(clip, chans)
    if not known[path]:
        fail(f"{path.name} comes after itself: \"after\" goes round in a circle. The first hit of a combo has none")
    return known[path]


def connect(clip, chans, here, known):
    """Where a clip starts and ends, if that is up to others: the stance of the game, or the hit that comes before it in a combo."""
    if clip.get("loop"):
        fail("a loop never ends, so it cannot start in a stance and return to it, or take over from another clip and hand over to the next: remove one of the two")
    before = None
    if "after" in clip:
        path_before = (here / clip["after"]).resolve()
        if not path_before.is_file():
            fail(f"there is no clip at {path_before} to come after. Write where it is as seen from the folder of this clip")
        before = solved(path_before, known)
        if "next" not in before[0].get("events", {}):
            fail(f"{path_before.name} does not say where the next hit takes over: give it the event \"next\", about 5 frames after its hit, when the hand is on its way home")
    guard = clip["guard"] = before[0]["guard"] if before else {c: keys[0] for c, keys in chans.items() if 0 in keys}
    for c, keys in chans.items():                     # a hit that leaves out frame 0 was posed from the guard of the first one, whatever the stance puts in its place
        if c in guard:
            keys.setdefault(0, guard[c])
    if "stance" in clip:
        path = here / clip["stance"]
        if not path.is_file():
            fail(f"there is no stance at {path}. Write where it is as seen from the folder of the clip")
        if "stance" in json.loads(path.read_text(encoding="utf-8")):
            fail(f"{path} names a stance itself, so it is not one")
        home = read_clip(path)
    elif before:                                      # all hits of a combo come home to the same pose
        home = before[0]["home"]
    else:
        home = clip, {c: {0: key} for c, key in guard.items()}
    clip["home"] = home
    join(clip, chans, *home)
    if before:
        clip |= {"follows": path_before, "first": before[0].get("first") or in_memory(*before[2:4])}
        join(clip, chans, *before[:2], handover(*before[:4]))


def style(clip, s):
    """The shape of a hand that has no keys for it."""
    return clip.get("hands", {}).get(s, "fist" if windows(clip.get("events")) and not clip.get("weapon") else "relaxed")


def handover(clip, chans, W, P):
    """The pose in which a hit hands over to the next one, as keys of a clip that starts there, with its root back at the origin."""
    f, world = clip["events"]["next"], clip.get("hands_space") == "world"
    w, p = ({b: v[f, j] for j, b in enumerate(NAMES)} for v in (W, P))
    face, chest = w["root"].T, p["spine_03"] + w["spine_03"] @ gl([0, 0, 15]) / 100
    place = lambda at, of=p["root"]: (ungl(face @ (at - of)) * 100).tolist()
    turn = lambda b: angles((face @ w[b])[None])[0].tolist()
    seen = lambda v: ungl(w["spine_03"].T @ v).tolist()                    # as the chest sees it
    pose = {"root": [0, 0], "root_turn": [0], "hips": place(p["pelvis"]), "hips_rot": turn("pelvis"), "chest_rot": turn("spine_03"), "head_rot": turn("head")}
    for s, k in (("l", 1), ("r", -1)):
        pose |= {f"foot_{s}": place(p[f"ball_{s}"] - .02 * UP), f"foot_{s}_rot": turn(f"foot_{s}")}
        shoulder, elbow, hand = (p[f"{b}_{s}"] for b in ("upperarm", "lowerarm", "hand"))
        fore, along, thumb = unit(hand - elbow), w[f"hand_{s}"] @ (k * LEFT), w[f"hand_{s}"] @ FWD
        palm, armed = k * np.cross(fore, across(thumb, fore)), f"blade_{s}" in chans
        pose |= {f"elbow_{s}": seen(across(elbow - shoulder, unit(hand - shoulder))), f"palm_{s}": seen(palm)}
        if f"hand_{s}" in chans:
            pose[f"hand_{s}"] = place(hand, p["root"] if world else chest)
        if armed:
            pose[f"blade_{s}"] = ungl(face @ w[f"weapon_{s}"] @ FWD).tolist()
        else:
            shape = curve(chans[f"fingers_{s}"], clip["length"], False)[f] if f"fingers_{s}" in chans else HANDS[style(clip, s)]
            bend = np.degrees(np.arcsin(np.clip([along @ palm, -thumb @ fore], -1, 1)))
            pose |= {f"fingers_{s}": shape, f"wrist_{s}": (bend - shape[:2]).tolist()}
    return pose


def join(clip, chans, stance, theirs, start=None):
    """Let a clip start in the game's own fight stance, and end there too if it comes back to its guard. The strike in between stays as it is.

    The body keeps the pose of the stance until the clip moves it, and gets back to it where the clip gets back to its guard. The front foot
    still lands where the clip puts it, so after a step from a shorter stance the body ends up a little further on.
    start: the pose in which the hit before this one hands over, see handover(). Then only the start changes, and stance and theirs are that hit."""
    if clip.get("hands_space") != stance.get("hands_space"):
        fail(f"the clip and {'the hit before it' if start else 'the pose it comes home to'} need the same hands_space")
    n, weapon, events, hits = clip["length"], clip.get("weapon", {}), clip.get("events", {}), windows(clip.get("events"))
    lo, hi = (max(1, hits[0][1]), min(n - 1, max(z for *_, z in hits))) if hits else (n // 3, n - n // 3)      # what matters happens between these
    feet, manner = ("foot_l", "foot_r"), ("palm", "elbow", "wrist", "fingers")
    places = ("root", "hips", *feet) + (("hand_l", "hand_r") if clip.get("hands_space") == "world" else ())      # in the world, so they travel

    def keys_of(clip, chans, c):
        """The keys of a control. If it has none: what it does by itself."""
        if c in chans:
            return chans[c]
        if c == "chest_rot":
            return keys_of(clip, chans, "hips_rot")
        return {0: (HANDS[style(clip, c[-1])] if c.startswith("fingers") else DEFAULTS[c], "smooth")}

    def alone(c):
        """What the stance has no say in: how the root turns, how a foot hangs in the air, and an arm that holds a weapon in only one of the two."""
        part, s = c[:-2], c[-1]
        if part not in ("hand", "blade", *manner):
            return part == "ankle" or c == "root_turn" and not start
        armed, there = (f"blade_{s}" in ch for ch in (chans, theirs))
        second = weapon.get("offhand") and s != weapon.get("hand", "r")
        if start and part == "elbow":                 # a hit goes on with the arms of the one before it, the second arm on a handle too
            return not second and armed != there
        return (f"hand_{s}" not in theirs or armed != (armed and there) or (part == "blade" and not armed) or (armed and part in ("wrist", "fingers")) or second)

    def near(c, a, b):
        if a is None or b is None:
            return a is b
        a, b = (np.nan_to_num(np.array(v, float)) for v in (a, b))
        return norm(unit(a) - unit(b)) < .1 if c.startswith(("palm", "elbow", "blade")) else np.abs(a - b).max() < 3

    def shifted(v, was, now):
        """A value that was close to one pose, just as close to another. A tilt that the stance leaves to the builder is left to it here too."""
        v, was, now = (np.array(x, float) for x in (v, was, now))
        return np.where(np.isnan(now) | np.isnan(v), now, v + now - np.nan_to_num(was)).tolist()

    def moved(c, v, travel):
        """The same pose where the clip ends: further on, and after a spin a full turn later."""
        if c in places:
            return np.add(v, [*travel, 0][:len(v)]).tolist()
        return np.add(v, [0, 0, 360 * round((last[c][2] - first[c][2]) / 360)]).tolist() if c.endswith("_rot") else v

    old = {c: keys_of(clip, chans, c) for c in sorted({"root", "hips", *feet, "fingers_l", "fingers_r", *chans, *(start or theirs)}) if not alone(c)}
    pose = {c: start[c] for c in old} if start else {c: k[min(k)][0] for c, k in ((c, keys_of(stance, theirs, c)) for c in old)}
    first, last = {c: k[0][0] if 0 in k else pose[c] for c, k in old.items()}, {c: k[max(k)][0] for c, k in old.items()}
    ahead = [v["foot_l"][0] - v["foot_r"][0] for v in (first, pose)]
    if ahead[0] * ahead[1] < 0 and min(np.abs(ahead)) > 10:
        fail("the clip starts with its {} foot in front and {} with its {} foot: mirror one of the two".format("left" if ahead[0] > 0 else "right", "the hit before it hands over" if start else "the stance", "left" if ahead[1] > 0 else "right"))
    travel = went = np.subtract(last["root"], first["root"])
    hit = not start and ("next" in events or "after" in clip)                   # one of a combo: it always comes home, and finds the way there by itself if it has no last pose
    seen = lambda pose, c: np.subtract(pose[c], pose["hips"])[:2]
    guard = abs(last["hips"][2] - pose["hips"][2]) < 10 and all(norm(seen(last, c) - seen(pose, c)) < 30 for c in feet)      # does it end on guard, if not quite like the stance?
    returns = not start and (all(near(c, last[c], moved(c, first[c], went)) for c in ("hips", *feet)) or guard and (hit or 0 not in old["hips"]) or hit and n not in old["hips"])
    left = returns and hit and norm(went) < 3         # nobody moved the root, so it goes along with the feet
    if left:
        went = np.mean([np.subtract(last[c], first[c])[:2] for c in feet], 0)
        went = went * (np.abs(went) > .3 * np.abs(went).max())                   # straight ahead, unless it goes well to the side
    far = norm(went)
    if returns and far > 3:
        way = went / far
        front = max(feet, key=lambda c: way @ last[c][:2])
        travel = way * np.clip(way @ np.subtract(last[front], pose[front])[:2], .7 * far, 1.5 * far)
    for c, keys in old.items():
        order, begin, end = sorted(keys), pose[c], moved(c, pose[c], travel)
        own = keys[order[0]][0] if c.startswith(manner) else first[c]
        back = returns and (n in keys or c in feet and order[-1] >= lo if hit else near(c, last[c], moved(c, own, went)))
        lead = list(takewhile(lambda f: near(c, keys[f][0], own), order))
        # what comes home, and from when on. In a hit of a combo, a part that has not moved yet before it lands still belongs to the start
        tail = list(takewhile(lambda f: near(c, keys[f][0], last[c]) and not (hit and f < lo and f in lead), order[::-1])) if back else []
        if c.startswith(manner):                      # how a hand is held belongs to the strike: its own keys stay, and if it never changes it is so at the hit
            early = max(1, lo // 2)                   # when an elbow or a palm that is automatic at the hit lets go of the stance: an arm takes a few frames to get there
            if len(lead) == len(order):
                if 0 in keys and near(c, begin, own):
                    continue
                keys = {f: (own, "smooth") for f in (early if own is None else lo, hi)}
            elif order[0] > lo and begin is not None and c.startswith(("palm", "elbow")):
                keys = keys | {early: (None, "smooth")}
            new = keys | {0: (begin, keys.get(0, (0, "smooth"))[1])} | ({n: (end, "smooth")} if returns else {})
        else:
            new = keys | {f: (shifted(keys[f][0], own, begin), keys[f][1]) for f in lead} | {f: (shifted(keys[f][0], last[c], end), keys[f][1]) for f in tail}
            if c in ("root", "hips", *feet):          # on the way to a key that stays they bend towards it. What stays: the body at the hits, a foot that stands somewhere else, a kick
                known = [f for f in order if f in lead or f in tail or f == order[-1] or (not .5 < keys[f][0][2] < 15 if c in feet else lo <= f <= hi)]
                by = np.transpose([np.subtract(new[f][0], keys[f][0]) for f in known])
                new |= {f: (np.add(keys[f][0], [np.interp(f, known, d) for d in by]).tolist(), keys[f][1]) for f in order if f not in known}
            if 0 not in keys:
                new[0] = begin, "smooth"
            if returns and not tail:
                new[n] = end, "smooth"
        chans[c] = new
    if left or returns and "next" in events:          # whenever the next click comes, the feet stand where the next hit expects them: seen from the root as in the stance
        pace, end = clip.get("fps", 30) / 30, chans["root"][n]
        at = events.get("next", min(hi + round(5 * pace), n - round(8 * pace)))
        chans["root"] = ({0: chans["root"][0], round(2 * pace): chans["root"][0]} if left else {f: v for f, v in chans["root"].items() if f < at}) | {at: end, n: end}


def windows(events):
    """Where a clip should hit, in order: (name, first frame, last frame). One hit is hit_start and hit_end, a combo has hit1_start, hit1_end, hit2_start..."""
    names = [k[:-6] for k in events or {} if k.startswith("hit") and k.endswith("_start")]
    return sorted(((k, events[f"{k}_start"], events.get(f"{k}_end", events[f"{k}_start"])) for k in names), key=lambda w: w[1])


def curve(keys, length, loop, stepped=False, carry=0):
    """Sample one control at every frame. 'smooth' is a monotone cubic, so it never overshoots a key. A little carry lets it run on past
    a key before it turns round, as a body does."""
    fr = sorted(keys)
    x, y, ease = np.array(fr, float), np.array([keys[f][0] for f in fr]), [keys[f][1] for f in fr]
    t = np.arange(length + 1.)
    if len(fr) == 1:
        return np.repeat(y, length + 1, 0)
    h = np.diff(x)[:, None]
    d = np.diff(y, axis=0) / h
    wrap = loop and fr[0] == 0 and fr[-1] == length
    m = np.zeros_like(y)
    for i in range(len(fr)):
        if 0 < i < len(fr) - 1:
            a, b, ha, hb = d[i - 1], d[i], h[i - 1], h[i]
        elif wrap:
            a, b, ha, hb = d[-1], d[0], h[-1], h[0]
        else:
            continue
        w1, w2 = 2 * hb + ha, hb + 2 * ha
        with np.errstate(divide="ignore", invalid="ignore"):
            m[i] = (1 - carry) * np.where(a * b > 0, (w1 + w2) / (w1 / a + w2 / b), 0) + carry * (hb * a + ha * b) / (ha + hb)
    start, end = m[:-1].copy(), m[1:].copy()
    for i in range(len(h)):                           # a smooth stretch takes over the speed of the fast one next to it
        for side, j, fast in ((start, i - 1, "accelerate"), (end, i + 1, "settle")):
            if 0 <= j < len(h) and ease[j] == fast:
                side[i] = np.where(d[i] * d[j] > 0, np.sign(d[i]) * np.minimum(2.2 * np.abs(d[j]), 3 * np.abs(d[i])), side[i])
    out = np.empty((length + 1, y.shape[1]))
    for n, tt in enumerate(t):
        i = int(np.clip(np.searchsorted(x, tt, "right") - 1, 0, len(fr) - 2))
        u, e = float(np.clip((tt - x[i]) / h[i, 0], 0, 1)), "hold" if stepped else ease[i]
        if e == "smooth":
            out[n] = ((1 + 2 * u) * (1 - u) ** 2 * y[i] + u * (1 - u) ** 2 * h[i] * start[i]
                      + u * u * (3 - 2 * u) * y[i + 1] + u * u * (u - 1) * h[i] * end[i])
        else:
            u = {"linear": u, "hold": float(u >= 1), "accelerate": u ** 2.2, "settle": 1 - (1 - u) ** 2.2}[e]
            out[n] = y[i] + (y[i + 1] - y[i]) * u
    return out


# ---------- a blade on its way ----------
def finer(X, D, k):
    """The clip with k times as many frames, filled in between them as an engine does. X: [frame, joint, xyz], D: a turn for each."""
    t = np.arange(k * (len(X) - 1) + 1) / k
    i = np.minimum(t.astype(int), len(X) - 2)
    u = t - i
    a, _, b = np.linalg.svd(D[i] + u[:, None, None, None] * (D[i + 1] - D[i]))
    return X[i] + u[:, None, None] * (X[i + 1] - X[i]), a @ b


# A weapon that goes further ahead than STAB, as a share of its way, is a stab and has no edge to lead. A cut more than AIM degrees off its edge is asked for again,
# and then the edge counts more. PULL: how much at first, how much then, and how much if that turns the blade away from where it should point.
STAB, AIM, PULL = .4, 20, (9, 30, 14)


def cutting(grip, blade, edge, long, hits, step):
    """How the edge meets each cut. A fast blade turns by 60 degrees or more from one frame to the next, so this wants a clip with step times as many frames.

    hits: (first frame, last frame) of each. Returns for each of them the top speed of the tip (m per frame), how much of the way goes along the blade (a stab is
    near 1), how far the edge is off the way the blade travels (degrees), and that way: one direction per frame in between, at right angles to the blade."""
    go = np.diff(grip + blade * long, axis=0) * step
    mid, speed = unit(blade[1:] + blade[:-1]), norm(go)
    ahead = (go * mid).sum(-1)
    way = unit(go - ahead[:, None] * mid)
    off = np.degrees(np.arccos(np.clip((way * unit(edge[1:] + edge[:-1])).sum(-1), -1, 1)))
    out = []
    for a, z in hits:
        part = np.arange(max(0, (a - 1) * step), min(len(go), (z + 1) * step))
        part = part[speed[part] > .6 * speed[part].max()]
        mean = lambda v: np.average(v[part], weights=speed[part])
        out.append((speed[part].max(), mean(ahead / np.maximum(speed, 1e-9)), mean(off)))
    return out, way, speed


def sharpen(edge, blade, hits, cuts, way, speed, line, step, pace):
    """Which way the edge should go in the cuts that land on the flat side of the blade. cuts, way, speed: what cutting() says about them, line: that blade between the frames.

    Turning a blade takes time, so its edge stays in the plane of the cut from 7 frames before the cut to 3 after it, and near top speed goes just the way the blade
    travels. Returns the edge and where that counts (0 to 1), both per frame."""
    out, much, now = edge.copy(), np.zeros(len(edge)), np.arange(len(edge))
    for (a, z), (top, stab, miss) in zip(hits, cuts):
        if stab > STAB or miss < AIM or top < .4 * speed.max():
            continue
        start = max(0, (a - 1) * step)
        peak = start + int(speed[start:(z + 1) * step].argmax())
        plane, since = np.cross(line[peak], way[peak]), (now - peak / step) * pace
        near = np.clip(np.minimum((7 + since) / 3, (4 - since) / 2), 0, 1)
        near[[0, -1]] = 0                                                     # where clips join, see ends in solve()
        for f in np.flatnonzero(near > much):
            around = slice(max(0, round((f - .5) * step)), round((f + .5) * step))
            goes = (way[around] * speed[around, None]).sum(0) / step / top
            fast = np.clip(3 * norm(goes) - 1, 0, 1)
            out[f] = near[f] * unit((1 - fast) * across(np.cross(plane, blade[f]), blade[f]) + fast * across(goes, blade[f]))
            much[f] = near[f]
    return out, much


# ---------- arms and weapons stay out of the body ----------
# The trunk of a game mannequin in round numbers (cm, for shoulders 36 cm apart), on its way from the hip joints (0) to the shoulder line (1):
# half its width, how far its middle sits in front of that line, and half its depth.
TRUNK = np.array([(-.25, 9, 0, 9), (0, 14, 0, 11.5), (.25, 12, 1.2, 11.2), (.5, 14, 1.8, 12.2), (.75, 16, 2, 14), (.9, 15.5, 1.2, 13), (1.05, 14, 0, 9), (1.25, 7, 0, 7)]).T
ARM = np.array([4.4, 4.8, 4.8, 4, 3.3, 3.1, 3.4, 3.8])      # how thick an arm is: six places from the elbow to the wrist, and two along the hand

# An arm further inside the body than this shows (cm). In 20 captured strikes and 33 captured kicks these shapes find 4 at most, and no arm that touches the other. The arms of our own skeleton are a
# little longer than those of a game mannequin, on which the same pose goes 1.5 deeper, so it gets less. A blade is thin and shows sooner.
INSIDE = {"arm": 5, "our arm": 3.5, "other arm": 5, "weapon": 3}
CLEAR = 2, 6      # what an elbow pays when its forearm is too deep: for every cm, squared, up to that many cm. An arm whose hand is in there cannot get out anyway


def in_trunk(p, hips, shoulders, low, high, size=1):
    """How deep points [frame, point, xyz] are in the trunk, in cm (minus: outside). hips, shoulders: the middle of each pair of joints. low, high: which way is left for them."""
    line, q = (shoulders - hips)[:, None], p - hips[:, None]
    tall, up = norm(line), unit(line)
    t = (q * up).sum(-1) / tall
    s = np.clip(t, 0, 1)[..., None]
    side = across((1 - s) * low[:, None] + s * high[:, None], np.broadcast_to(up, p.shape))
    wide, ahead, deep = (np.interp(t, TRUNK[0], v) for v in TRUNK[1:])
    x, y = (q * side).sum(-1) * 100 / size, (q * np.cross(side, up)).sum(-1) * 100 / size - ahead
    r = np.maximum(np.hypot(x / wide, y / deep), 1e-6)
    past = np.maximum(TRUNK[0, 0] - t, t - TRUNK[0, -1]) * tall * 100 / size                    # above or below it
    return np.where(past > 0, np.minimum(1 - r, 0) * deep - past, (1 - r) * r / np.maximum(np.hypot(x / wide ** 2, y / deep ** 2), 1e-6))


def in_limb(p, a, b, thick, size=1):
    """The same for the round limb from a to b [frame, xyz]. thick: its radius at one end and at the other (cm)."""
    ab = (b - a)[:, None]
    t = np.clip(((p - a[:, None]) * ab).sum(-1) / np.maximum((ab ** 2).sum(-1), 1e-9), 0, 1)
    return thick[0] + (thick[1] - thick[0]) * t - norm(p - a[:, None] - t[..., None] * ab) * 100 / size


# ---------- what a body does without being told ----------
CARRY = .25                                               # how far the body runs on past its keys, see curve()
STEP = (0, 8, 20, 50, 100), (0, 6, 5, -4, -16)            # foot off the ground (cm) -> how far its hip drops (degrees): a stepping leg hangs
KICK = (0, 20, 50, 100, 160), (0, -18, -30, -40, -57)     # and with a kicking leg its hip goes up
LAG = {"chest": 1, "head": 1.5, "hand": 1.5, "palm": 1.5, "wrist": 1.5, "elbow": 1.5, "blade": 1.5, "fingers": 2}     # frames behind the feet and hips in a loop
TIP_OVER = {"calm": (.3, 12), "ready": (.65, 22)}         # how far the chest tilts for every cm between the hands, and at most (degrees)

# While it waits, per control and axis: how far (cm or degrees), how often a second, how late (seconds). Calm is a person who breathes and
# shifts their weight. Ready is a fighter: one light bounce a second and one deep breath every two, and next to nothing sideways. Side by
# side, fight stances that swayed or bounced faster looked shaky. These numbers are close to the one that was picked.
LIFE = {"calm": ({"hips": ((.5, .17, 1.4), (1, .17, 0), (.15, .3, .1)), "hips_rot": ((.2, .3, .2), (.6, .17, .2), (.7, .17, .9)),
                  "chest_rot": ((-.9, .3, .1), (-.6, .17, .5), (-1, .17, .6)), "head_rot": ((.6, .3, .5), (.5, .17, 1), (1.4, .11, 0)),
                  "shoulders": ((2, .3, 0),), "hand_l": ((.5, .3, .4), (.3, .17, .7), (.5, .3, .2)), "hand_r": ((.4, .3, .7), (.3, .17, 1.2), (.5, .3, .3))},),
        "ready": ({"hips": ((.1, 1, .22), (.1, 1, .1), (1.2, 1, 0)), "hips_rot": ((.3, 1, .06), (.1, 1, .1), (.5, 1, .2)),
                   "chest_rot": ((-.7, 1, .08), (.1, 1, .12), (-.4, 1, .1)), "head_rot": ((-.5, 1, .14), (.1, 1, .2), (.2, 1, .3)),
                   "hand_l": ((.3, 1, .15), (.1, 1, .3), (.6, 1, .12)), "hand_r": ((.2, 1, .2), (.1, 1, .1), (.7, 1, .1))},
                  {"hips": ((0, .5, 0), (0, .5, 0), (.2, .5, 0)), "chest_rot": ((-2.2, .5, 0), (0, .5, 0), (0, .5, 0)), "head_rot": ((.3, .5, .2), (0, .5, 0), (0, .5, 0)),
                   "shoulders": ((6, .5, 0),), "hand_l": ((.2, .5, .2), (0, .5, 0), (.7, .5, .1)), "hand_r": ((.2, .5, .2), (0, .5, 0), (1.1, .5, .07))})}


def loosen(clip, chans):
    """When one key poses the whole body, its parts should not all arrive on that frame: the hips come a little early, the head and the
    hands a little late. Not around a hit, where they arrive together, and not at the ends, where other clips join. On its way back to the
    last pose the body runs a little past it and settles, again hips first."""
    if clip.get("loop"):                              # its feet set the beat: see LAG
        return chans
    n, fps, late = clip["length"], clip.get("fps", 30), {"hips": -1, "hips_rot": -1, "head_rot": .5}
    past = {"hips": .36, "hips_rot": .36, "chest_rot": .3, "head_rot": .24}      # how long before the end, as a part of the last stretch
    if clip.get("hands_space") != "world":
        late |= {f"{c}_{s}": .5 for c in ("hand", "palm", "wrist", "elbow", "blade", "fingers") for s in "lr"}
        past |= {"hand_l": .22, "hand_r": .22}
    hits = [f for name, f in clip.get("events", {}).items() if name.startswith("hit")]
    for c, fast in (("hand_l", 450), ("hand_r", 450), ("foot_l", 700), ("foot_r", 700)):      # cm/s: whatever arrives this fast is a hit as well
        fr = sorted(chans.get(c, {}))
        hits += [b for a, b in zip(fr, fr[1:]) if norm(np.subtract(chans[c][b][0], chans[c][a][0])) / (b - a) * fps > fast]
    crowded = lambda f: sum(f in chans.get(c, {}) for c in ("hips", "hips_rot", "chest_rot", "head_rot", "hand_l", "hand_r")) > 2
    out = {}
    for c, keys in chans.items():
        fr = sorted(keys)
        move = [late.get(c, 0) * fps / 30 * (0 < f < n and crowded(f) and not any(-.3 * fps <= f - h <= .1 * fps for h in hits)) for f in fr]
        out[c] = {float(np.clip(f + d, f - .4 * (f - a), f + .4 * (b - f))): keys[f] for a, f, b, d in zip([0] + fr, fr, fr[1:] + [n], move)}
        if c in past and len(fr) > 1 and fr[-1] == n and keys[fr[-2]][1] == "smooth" and n - max(fr[-2:-1] + hits) >= .3 * fps:
            (a, _), (b, _) = keys[fr[-2]], keys[n]
            out[c][n - min(past[c] * (n - fr[-2]), .3 * fps)] = ((b + .08 * np.subtract(b, a)).tolist(), "smooth")
    return out


def later(y, frames):
    """A looping curve, so many frames later. A cycle that travels keeps its travel."""
    t = np.arange(len(y))
    trend = np.outer(t / t[-1], y[-1] - y[0])
    return trend + np.stack([np.interp((t - frames) % t[-1], t, v) for v in (y - trend).T], 1)


def life(style, quiet, fps, loop):
    """Small movements for a body that would otherwise freeze, where it is quiet (1 = at rest, 0 = busy). They start and end at nothing."""
    t = np.arange(len(quiet)) / fps
    inside, out = 1 if loop else np.clip(np.minimum(t, t[-1] - t) / .3, 0, 1), {}
    for c, axes in (move for part in LIFE[style] for move in part.items()):
        waves = [(size, often * t[-1], max(1, round(often * t[-1])), late) for size, often, late in axes]
        out[c] = out.get(c, 0) + np.stack([quiet * size * min(1, want / turns) * np.sin(2 * np.pi * turns * (t - late * inside) / t[-1]) for size, want, turns, late in waves], 1)
    return out


# ---------- curves -> skeleton ----------
def rot(a):
    """lean = bend forward, tilt = towards the character's right, turn = towards the character's right (degrees)."""
    (cl, ct, cy), (sl, st, sy) = np.cos(np.radians(a)).T, np.sin(np.radians(a)).T
    sy, o, i = -sy, np.zeros_like(cl), np.ones_like(cl)
    mat = lambda *r: np.stack(r, -1).reshape(-1, 3, 3)
    return mat(cy, o, sy, o, i, o, -sy, o, cy) @ mat(i, o, o, o, cl, -sl, o, sl, cl) @ mat(ct, -st, o, st, ct, o, o, o, i)


def angles(m):
    """And back: turns as lean, tilt and turn in degrees."""
    return np.degrees(np.stack([-np.arcsin(np.clip(m[:, 1, 2], -1, 1)), np.arctan2(m[:, 1, 0], m[:, 1, 1]), -np.unwrap(np.arctan2(m[:, 0, 2], m[:, 2, 2]))], 1))


def basis(main, side):
    h = unit(np.cross(side, main))
    return np.stack(np.broadcast_arrays(main, h, np.cross(main, h)), -1)


def limb(a, target, pole, l1, l2, d0, pole0):
    """Two-bone IK. Returns both bone rotations, the joints reached, and how far short the target was (m)."""
    to = target - a
    dist = norm(to)
    reach = np.clip(dist, abs(l1 - l2) + 1e-4, (l1 + l2) * .9995)
    d = unit(to)
    side = unit(pole - (pole * d).sum(-1, keepdims=True) * d)
    c = (l1 ** 2 + reach ** 2 - l2 ** 2) / (2 * reach)
    mid = a + d * c[:, None] + side * np.sqrt(np.maximum(l1 ** 2 - c ** 2, 0))[:, None]
    end = a + d * reach[:, None]
    b0 = basis(d0, pole0).T
    return basis(unit(mid - a), side) @ b0, basis(unit(end - mid), side) @ b0, mid, end, np.maximum(dist - l1 - l2, 0)


# ---------- arms ----------
# Nobody chooses where their elbow points or their palm faces: it follows from where the hand is. These two tables say how, as
# [out, up, forward] of the chest: a constant, then for each arm length the hand is out, up and forward of the shoulder.
# Straight-line fits to 20 motion-captured strikes and a dozen everyday poses, about 16 degrees off on a strike they had not seen.
ELBOW = np.array([[.58, -.38, -.15], [-.38, -.24, -.73], [.19, 0, .74], [.11, -.61, .38]])
FACING = np.array([[-.59, -.16, .15], [-.85, -.40, .26], [.34, -1.04, .55], [.06, -.56, -1.48]])
# How far joints turn, in degrees. The average adult reaches 80 for the forearm either way, and 70, 60, 20 and 30 at the wrist.
ROLL, TO_PALM, TO_BACK, TO_THUMB, TO_LITTLE = 80, 60, 55, 20, 30


def soften(y, lam, loop=False, keep=(), hold=60):
    """The smoothest curve that stays close to y (least jerk). More lam is smoother. Frames in keep hardly move, and with a big hold not at all."""
    n = len(y)
    if n < 5:
        return y
    w = np.ones((n, 1))
    w[list(keep)] = hold
    if loop:                                          # the last frame is the first one again, so close the circle
        D = sum(c * np.roll(np.eye(n - 1), i, 1) for i, c in enumerate((-1, 3, -3, 1)))
        x = np.linalg.solve(np.diag(w[1:, 0]) + lam * D.T @ D, w[1:] * y[1:])
        return np.concatenate([x[-1:], x])
    D = np.diff(np.eye(n), 3, axis=0)
    return np.linalg.solve(np.diag(w[:, 0]) + lam * D.T @ D, w * y)


def aim(keys, length, loop, stepped, via):
    """A direction that swings evenly from key to key. Blending the numbers instead would rush through the middle of a big turn.
    via: the way round when two keys point exactly opposite ways."""
    fr, now = np.array(sorted(keys)), np.arange(length + 1)
    v = unit(np.array([keys[f][0] for f in fr], float))
    if len(fr) == 1:
        return np.repeat(v, length + 1, 0)
    a, b = v[:-1], v[1:]
    b = np.where((a * b).sum(-1, keepdims=True) < -.999, unit(b + .03 * via), b)
    gap = np.arccos(np.clip((a * b).sum(-1), -1, 1))
    at = np.r_[0, np.cumsum(gap)]
    s = curve({f: ([x], keys[f][1]) for f, x in zip(fr, at)}, length, loop, stepped)[:, 0]
    i = np.clip(np.searchsorted(fr, now, "right") - 1, 0, len(fr) - 2)
    g = np.maximum(gap[i], 1e-6)
    u = np.clip((s - at[i]) / g, 0, 1)
    return unit(np.sin((1 - u) * g)[:, None] * a[i] + np.sin(u * g)[:, None] * b[i])


def about(axis, deg):
    """Turns about one fixed axis, one per frame."""
    (x, y, z), a = axis, np.radians(deg)[:, None, None]
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * (k @ k)


def kicking(hip, toe, pelvis, bend, side, k, sole):
    """A leg in the air: the foot goes with the shin, and the knee points where the hips face. Returns the turn of the foot, and the way to the knee."""
    foot = rot(np.c_[bend, -k * side, 0 * bend])
    tail = foot @ sole - .43 * UP                     # knee to ball of the foot, one piece
    way, down, front = unit(toe - hip), pelvis @ -UP, pelvis @ FWD
    axis = np.cross(down, way)
    front = front + np.cross(axis, front) + np.cross(axis, np.cross(axis, front)) / np.maximum(1 + (down * way).sum(-1, keepdims=True), 1e-6)
    pole = .91 * front - .42 * k * np.cross(way, front)      # carried along with the leg, and turned in by 25 degrees, as in captured kicks
    shin = limb(hip, toe, pole, .44, norm(tail), -UP, FWD)[1] @ rot(np.c_[np.degrees(np.arctan2(tail[:, 2], -tail[:, 1])), 0 * bend, 0 * bend])
    return shin @ foot, pole


def mix(a, b, w):
    """From turn a (w = 0) to turn b (w = 1)."""
    m = a + w[:, None, None] * (b - a)
    return basis(unit(m @ FWD), m @ UP) @ basis(FWD, UP).T


def shoulder(k, to, smooth):
    """The shoulder blade goes with the arm: forward on a reach, back on a pull, up under a raised hand. Slopes from the same strikes."""
    out, up, front = (to / .54 * [k, 1, 1]).T
    forward = 60 * np.maximum(front - .45, 0) - 40 * np.maximum(-front, 0) + 10 * np.maximum(-out, 0)
    lift = 18 * np.maximum(norm(to) / .54 - .5, 0) + 22 * np.maximum(up, 0)
    a = smooth(np.clip(np.c_[forward, lift], [-25, -5], 38), 2)
    return about(UP, -k * a[:, 0]) @ about(FWD, k * a[:, 1])


@lru_cache(None)
def wrist_table():
    """For every way a handle can lie, seen from the forearm: the easiest wrist and grip that puts it there, and what that costs.

    Rows and columns are the handle's direction in 6 degree steps. Values: wrist to the thumb, wrist to the palm, how far the handle
    leans in the fist towards the fingers, strain, and how many degrees are still missing."""
    side, bend, tip = (v.ravel() for v in np.meshgrid(np.arange(-TO_LITTLE, TO_THUMB + 1, 5.), np.arange(-TO_BACK, TO_PALM + 1, 5.),
                                                      np.arange(-25, 49, 5.), indexing="ij"))
    (cs, ss), (cb, sb), (ct, st) = ((np.cos(np.radians(v)), np.sin(np.radians(v))) for v in (side, bend, tip))
    handle = np.stack([st * cb * cs - ct * ss, st * cb * ss + ct * cs, st * sb])             # along the forearm, to the thumb, to the palm
    strain = ((side + 5) / 32) ** 2 + ((bend + 6) / np.where(bend > -6, 22, 46)) ** 2 + ((tip - 22) / 34) ** 2
    lon, lat = np.radians(np.arange(-180, 181, 6.))[:, None], np.radians(np.arange(-90, 91, 6.))
    want = np.stack(np.broadcast_arrays(np.sin(lon) * np.cos(lat), np.cos(lon) * np.cos(lat), np.sin(lat)), -1)
    miss = np.degrees(np.arccos(np.clip(want @ handle, -1, 1)))
    j = ((miss / 4) ** 2 + strain).argmin(-1)
    table = np.stack([side[j], bend[j], tip[j], strain[j], np.take_along_axis(miss, j[..., None], -1)[..., 0]], -1)
    for _ in range(3):                                # take the steps out
        q = np.pad(table[..., :3], ((1, 1), (1, 1), (0, 0)), "edge")
        table[..., :3] = (4 * q[1:-1, 1:-1] + q[:-2, 1:-1] + q[2:, 1:-1] + q[1:-1, :-2] + q[1:-1, 2:]) / 8
    return table


def hold(along, thumb, palm):
    """Look up a handle's direction in the table, blending between its cells."""
    t = wrist_table()
    x, y = (np.degrees(np.arctan2(along, thumb)) + 180) / 6, (np.degrees(np.arcsin(np.clip(palm, -1, 1))) + 90) / 6
    i, j = np.clip(x.astype(int), 0, t.shape[0] - 2), np.clip(y.astype(int), 0, t.shape[1] - 2)
    u, v = (x - i)[..., None], (y - j)[..., None]
    return (1 - u) * ((1 - v) * t[i, j] + v * t[i, j + 1]) + u * ((1 - v) * t[i + 1, j] + v * t[i + 1, j + 1])


def grasp(a, T, N, side, bend, tip):
    """From a forearm (along it, its thumb side, its palm side) and the angles of the wrist to the hand: along the fingers, to the thumb, and where a handle in it points."""
    (cs, ss), (cb, sb), (ct, st) = ((np.cos(np.radians(v))[:, None], np.sin(np.radians(v))[:, None]) for v in (side, bend, tip))
    fingers, knuckles = cb * (cs * a + ss * T) + sb * N, cs * T - ss * a
    return fingers, knuckles, ct * knuckles + st * fingers


def arm(k, to, pole, palm, blade, edge, trust, pace, smooth, loop, pull=9, clear=None, l1=.28, l2=.26):
    """Elbow and forearm for the whole clip at once: the smoothest way through on which the wrist stays human.

    Tries every elbow angle and every turn of the forearm on every frame, prices them, and keeps the cheapest path (dynamic programming).
    All directions are in chest axes. to: shoulder to hand. pole, palm: where the elbow points and the palm faces (shorter counts less).
    trust: how many degrees off cost one point, for the elbow, for turning to that palm, and for tilting the whole forearm to it.
    blade, edge: where a held weapon points, and which way it is cutting (longer is faster). pull: how much that edge counts, one number or one per frame.
    clear: what it costs to have the elbow somewhere, for every place on every frame (from the shoulder), if anything is in its way.
    Returns elbow and hand from the shoulder, where the elbow points, the forearm's turn in degrees, and how far short the hand falls."""
    n = len(to)
    trust = [np.broadcast_to(t, (n, 1))[:, :, None] for t in trust]
    dist = np.clip(norm(to), abs(l1 - l2) + .02, (l1 + l2) * .997)            # 9 degrees off straight, as in a real punch: a locked elbow would pop
    d = unit(to)
    c = ((l1 ** 2 + dist ** 2 - l2 ** 2) / (2 * dist))[:, None]               # the elbow lies on a circle round the line to the hand
    h = np.sqrt(np.maximum(l1 ** 2 - c ** 2, 0))
    u = np.empty((n, 3))                                                      # a direction across that line, carried along without spinning
    u[0] = across(UP if abs(d[0] @ UP) < .9 else FWD, d[0])
    for i in range(1, n):
        u[i] = across(u[i - 1], d[i])
    if loop:                                                                  # and back where it started, so that a loop closes
        g = np.arctan2(np.cross(u[-1], u[0]) @ d[0], u[-1] @ u[0]) * np.linspace(0, 1, n)[:, None]
        u = np.cos(g) * u + np.sin(g) * np.cross(d, u)
    v = np.cross(d, u)
    angles, rolls = np.radians(np.arange(0, 360, 6)), np.arange(-ROLL, ROLL + 1, 8.)
    side = np.cos(angles)[:, None] * u[:, None] + np.sin(angles)[:, None] * v[:, None]                      # [frame, elbow, xyz]
    mid = (d * c)[:, None] + side * h[:, None]
    a = unit((d * dist[:, None])[:, None] - mid)[:, :, None]                                                # forearm: [frame, elbow, 1, xyz]
    e = across(-mid[:, :, None], a)                                                                         # inside of the elbow
    turn = np.radians(k * rolls)[:, None]
    T = np.cos(turn) * e + np.sin(turn) * np.cross(a, e)                                                    # thumb side: [frame, elbow, roll, xyz]
    N = k * np.cross(a, T)                                                                                  # out of the palm
    want = pole - (pole * d).sum(-1, keepdims=True) * d                       # says little when it points along the arm
    off = np.degrees(np.arccos(np.clip((side * unit(want)[:, None]).sum(-1), -1, 1)))
    ribs = np.maximum(-mid[..., 0] * k - .02, 0) / .05 * (np.abs(mid[..., 2]) < .16)
    cost = (np.clip(norm(want), .05, 1)[:, None] * (off / trust[0][:, 0]) ** 2 + 6 * ribs ** 2)[:, :, None] + (rolls / 120) ** 2
    along = (palm[:, None, None] * a).sum(-1, keepdims=True)
    flat = palm[:, None, None] - along * a                                    # turning the forearm only helps with this part
    off = np.degrees(np.arccos(np.clip((N * unit(flat)).sum(-1), -1, 1)))
    cost = cost + norm(flat) ** 2 * (off / trust[1]) ** 2
    cost = cost + (np.degrees(np.arcsin(np.clip(along[..., 0], -1, 1))) / trust[2]) ** 2                    # the rest is up to the elbow
    if blade is not None:
        way = blade[:, None, None]
        best = hold((way * a).sum(-1), (way * T).sum(-1), (way * N).sum(-1))
        sd, bd = np.radians(best[..., :1]), np.radians(best[..., 1:2])
        knuckles = across(np.cos(bd) * (np.cos(sd) * a + np.sin(sd) * T) + np.sin(bd) * N, way)             # the edge is on their side
        cost = cost + best[..., 3] + (best[..., 4] / 6) ** 2 + 1.5 * (rolls / 80) ** 4
        cost = cost + np.broadcast_to(pull, n)[:, None, None] * (norm(edge)[:, None, None] - (knuckles * edge[:, None, None]).sum(-1))
    if clear is not None:
        cost = cost + clear(mid)[:, :, None]
    if not loop:
        cost[[0, -1]] *= 50                                                   # see ends in solve()
    gap = np.abs((np.degrees(angles[:, None] - angles) + 180) % 360 - 180)
    A, B = (gap / (14 * pace)) ** 2, ((rolls[:, None] - rolls) / (32 * pace)) ** 2
    order = np.r_[np.arange(n - 1), np.arange(n - 1), np.arange(n)] if loop else np.arange(n)               # a loop goes round three times, the middle one counts
    best, back = cost[order[0]], []
    for f in order[1:]:
        r = best[:, :, None] + B                                              # the best roll to come from, then the best elbow
        ri = r.argmin(1)
        r = np.take_along_axis(r, ri[:, None], 1)[:, 0]
        t = r[:, None] + A[:, :, None]
        ei = t.argmin(0)
        back.append((ei, ri))
        best = np.take_along_axis(t, ei[None], 0)[0] + cost[f]
    i, j = np.unravel_index(best.argmin(), best.shape)
    path = [(i, j)]
    for ei, ri in back[::-1]:
        i = ei[i, j]
        j = ri[i, j]
        path.append((i, j))
    i, j = np.array(path[::-1][n - 1:2 * n - 1] if loop else path[::-1]).T
    # Slide off the grid to the bottom of the dip it found, or a slow move would tick from one step to the next
    near = lambda x, y: cost[np.arange(n), (i + x) % len(angles), np.clip(j + y, 0, len(rolls) - 1)]
    gi, gj = (near(1, 0) - near(-1, 0)) / 2, (near(0, 1) - near(0, -1)) / 2
    hi, hj = np.maximum(near(1, 0) + near(-1, 0) - 2 * near(0, 0), 1e-6), np.maximum(near(0, 1) + near(0, -1) - 2 * near(0, 0), 1e-6)
    hij = np.clip((near(1, 1) - near(1, -1) - near(-1, 1) + near(-1, -1)) / 4, -.9 * np.sqrt(hi * hj), .9 * np.sqrt(hi * hj))
    di, dj = (np.clip(x / (hi * hj - hij ** 2), -1, 1) for x in (hij * gj - hj * gi, hij * gi - hi * gj))
    swing = angles[i] + di * angles[1]
    side = across(smooth(np.cos(swing)[:, None] * u + np.sin(swing)[:, None] * v, 10), d)
    roll = np.clip(smooth((rolls[j] + dj * (rolls[1] - rolls[0]))[:, None], 4)[:, 0], -ROLL, ROLL)
    return d * c + side * h, d * dist[:, None], side, roll, np.maximum(norm(to) - l1 - l2, 0)


def solve(clip, chans, stepped=False):
    n, loop, fps, notes = clip["length"], clip.get("loop", False), clip.get("fps", 30), []
    now, ends = np.arange(n + 1), [] if loop else [0, n]      # ends, where other clips join: the same pose must give the same arm, whatever moves next to it
    smooth = lambda y, lam, keep=ends: y if stepped else soften(y, lam * (fps / 30) ** 6, loop, keep)
    weapon, events, world = clip.get("weapon", {}), clip.get("events", {}), clip.get("hands_space") == "world"
    styles = {s: style(clip, s) for s in "lr"}
    alive = clip.get("life") or ("ready" if weapon or windows(events) or "fist" in styles.values() else "calm")
    exact = stepped or alive == "none"                # the keys and nothing else
    given, chans, carry = (chans, chans, 0) if exact else (chans, loosen(clip, chans), CARRY)
    main = weapon.get("hand", "r")

    def trail(c, y):
        """In a loop the upper body and the arms follow the legs a little late."""
        lag = 0 if exact or not loop or (world and c[-2:] in ("_l", "_r")) else LAG.get(c.split("_")[0], 0)
        return later(y, lag * fps / 30) if lag else y

    def sample(c):
        """One control over time. The body runs on a little past its keys. Feet and the root do not."""
        if c not in chans:
            return np.repeat([DEFAULTS[c]], n + 1, 0).astype(float)
        return trail(c, curve(chans[c], n, loop, stepped, 0 if c.startswith(("foot", "root", "finger")) else carry))

    def lean(c):
        """The hips or the chest: lean, tilt and turn, and how much of the tilt was given (0 to 1)."""
        keys = chans.get(c, {0: ((0, AUTO, 0), "smooth")})
        return (trail(c, curve({f: (np.nan_to_num(v), ease) for f, (v, ease) in keys.items()}, n, loop, stepped, carry)),
                curve({f: ([float(v[1] == v[1])], ease) for f, (v, ease) in keys.items()}, n, loop, stepped)[:, 0])

    def from_chest(v, frames):
        """Keys that are given in world axes, as the chest of that frame sees them."""
        then = rot(np.stack([np.interp(frames, now, a) for a in posed.T], 1))
        return turned(then.transpose(0, 2, 1), gl(np.array(v, float)))

    def known(c):
        """A control that can be automatic: its keys with every null filled in, and how much it counts (0 to 1). It is automatic before its first key and after a null."""
        keys = chans.get(c, {})
        named = [f for f in sorted(keys) if keys[f][0]]
        counts = ({} if loop and named else {0: ([0], "smooth")}) | {f: ([float(bool(v))], ease) for f, (v, ease) in keys.items()}
        return {f: (keys[max([g for g in named if g <= f], default=named[0])][0], keys[f][1]) for f in keys if named}, curve(counts, n, loop, stepped)

    def point(c, via, seen=lambda v, frames: gl(np.array(v, float))):
        """A direction over time, and how much it counts."""
        keys, counts = known(c)
        if not keys:
            return np.zeros((n + 1, 3)), counts
        last = seen([v for v, _ in keys.values()], list(keys))
        way = smooth(aim({f: (v, keys[f][1]) for f, v in zip(keys, last)}, n, loop, stepped, via), 1.2, [round(f) for f in keys])
        return unit(trail(c, way)), trail(c, counts)

    W, P = {}, {}                                     # world rotations and positions, per bone
    off = lambda child: REST[NAMES.index(child)] - REST[PARENT[NAMES.index(child)]]

    def place(b):
        P[b] = P[BONES[b][0]] + W[BONES[b][0]] @ off(b)

    hips, (hips_a, hips_own), head_a = sample("hips"), lean("hips_rot"), sample("head_rot")
    chest_a, chest_own = lean("chest_rot") if "chest_rot" in chans else (hips_a.copy(), hips_own)
    # Shoulders and hips are never level for long. The shoulder of the higher hand goes up, and so does the one that turns back
    twist, rough = chest_a[:, 2] - hips_a[:, 2], {s: sample(f"hand_{s}") for s in "lr"}
    toes = {s: sample(f"foot_{s}") for s in "lr"}
    ankles = {s: known(f"ankle_{s}") for s in "lr"}   # a foot with an ankle key is free as soon as it is off the ground
    free = {s: ankles[s][1][:, 0] * np.clip((toes[s][:, 2] - 2) / 12, 0, 1) for s in "lr"}
    ahead, aside = np.radians(hips_a[:, 2] + [[0], [90]])

    def drop(s):
        """How far the hip drops over a foot that is off the ground. A free leg pulls it up, half as much in front of the body as out to the side."""
        way = toes[s][:, :2] - hips[:, :2]
        front, side = ((way * np.stack([np.cos(a), np.sin(a)], 1)).sum(1) for a in (ahead, aside))
        kick = np.interp(toes[s][:, 2], *KICK) * (1 - .5 * np.clip((front / (np.abs(side) + 20) - .3) / .8, 0, 1))
        return np.interp(toes[s][:, 2], *STEP) * (1 - free[s]) + kick * free[s]
    high = 0 if weapon.get("offhand") else rough["r"][:, 2] - rough["l"][:, 2]
    much, most = TIP_OVER.get(alive, (0, 1))
    for a, own, auto in ((hips_a, hips_own, lambda: (drop("r") - drop("l") - .07 * twist) * (much > 0)),
                         (chest_a, chest_own, lambda: most * np.tanh(-much * (high + .45 * twist) / most) + .28 * np.maximum(free["l"], free["r"]) * hips_a[:, 1] * (much > 0))):
        a[:, 1] += (1 - own) * smooth(auto()[:, None], 2)[:, 0]
    posed, extra = chest_a.copy(), dict.fromkeys(("hand_l", "hand_r"), 0) | {"shoulders": np.zeros((n + 1, 1))}
    if not exact:
        busy = sum(norm(np.gradient(v, axis=0)) * fps / fast for v, fast in ((hips, 70), (rough["l"], 140), (rough["r"], 140), (chest_a, 180)))
        extra = life(alive, 1 / (1 + np.maximum(smooth(busy[:, None], 60, [])[:, 0], 0) ** 2), fps, loop)
        nod, side = extra["chest_rot"], np.radians(chest_a[:, 2] - head_a[:, 2])      # a turned chest still nods towards what the eyes are on, or the head would sway sideways
        chest_a = chest_a + nod * [0, 1, 1] + nod[:, :1] * np.c_[np.cos(side), -np.sin(side), 0 * side]
        hips, hips_a, head_a = hips + extra["hips"], hips_a + extra["hips_rot"], head_a + extra["head_rot"]
    squeeze = np.max([np.zeros(n + 1)] + [np.clip(np.minimum((now - a) / fps + .16, (z - now) / fps + .24) / .1, 0, 1) for _, a, z in windows(events)], 0)      # fists are only clenched for a hit
    P["root"] = gl(np.c_[sample("root"), np.zeros(n + 1)]) / 100
    W["root"] = rot(np.c_[np.zeros((n + 1, 2)), sample("root_turn")])
    P["pelvis"] = gl(hips) / 100
    for b, a in (("pelvis", hips_a), ("spine_01", hips_a + (chest_a - hips_a) / 3), ("spine_02", hips_a + (chest_a - hips_a) * 2 / 3),
                 ("spine_03", chest_a), ("neck_01", (chest_a + head_a) / 2), ("head", head_a)):
        W[b] = rot(a)
        if b != "pelvis":
            place(b)
    chest = P["spine_03"] + W["spine_03"] @ (gl([0, 0, 15]) / 100)   # midpoint of the shoulder line
    short, hits, hip_line = {}, [w[1:] for w in windows(events)], P["pelvis"] + W["pelvis"] @ ((off("thigh_l") + off("thigh_r")) / 2)
    arms, said = [main, "l" if main == "r" else "r"], len(notes)

    def in_arm(p, s):
        a, b, c = (P[f"{q}_{s}"] for q in ("upperarm", "lowerarm", "hand"))
        return np.maximum(in_limb(p, a, b, UPPER), in_limb(p, b, c, FORE))

    for s in arms:
        out = LEFT if s == "l" else -LEFT
        # legs: the control is the ball of the foot, so lifting the heel pivots on planted toes
        k, foot_a, hip, foot, ball = (1 if s == "l" else -1), sample(f"foot_{s}_rot"), f"thigh_{s}", f"foot_{s}", f"ball_{s}"
        place(hip)
        toe = gl(toes[s] + [0, 0, 2]) / 100
        lift = np.maximum(foot_a[:, 0], np.minimum(foot_a[:, 0] + np.arange(0, 61, 5.)[:, None], 80))      # the heel comes up by itself when the leg gets too short, but not past the toes
        gap = np.stack([norm(toe - rot(np.c_[a, foot_a[:, 1:]]) @ off(ball) - P[hip]) for a in lift]) - .855
        i = np.where((gap <= 0).any(0), (gap <= 0).argmax(0), gap.argmin(0) * (toes[s][:, 2] < 5))
        a, b = np.maximum(i - 1, 0), np.where(i > 0, np.clip(gap[i - 1, now] / np.maximum(gap[i - 1, now] - gap[i, now], 1e-9), 0, 1), 0)
        foot_a[:, 0] += np.maximum(smooth((lift[a, now] + b * (lift[i, now] - lift[a, now]) - foot_a[:, 0])[:, None], 1)[:, 0], 0)
        W[foot] = rot(foot_a)
        way = rot(foot_a * [0, 0, 1]) @ FWD + W["pelvis"] @ FWD * .5
        flat = (foot_a[:, :1] < 0).astype(float)      # toes stay flat when the heel lifts
        W[ball] = rot(foot_a * np.c_[flat, flat, np.ones(n + 1)])
        if free[s].any():
            held, knee = kicking(P[hip], toe, W["pelvis"], *curve(ankles[s][0], n, loop, stepped, carry).T, k, off(ball))
            W[foot], W[ball] = mix(W[foot], held, free[s]), mix(W[ball], held, free[s])
            way = unit(way) * (1 - free[s])[:, None] + knee * free[s][:, None]
        want = toe - W[foot] @ off(ball)
        W[hip], W[f"calf_{s}"], P[f"calf_{s}"], P[foot], short[foot] = limb(P[hip], want, way, .44, .43, -UP, FWD)
        place(ball)
        # arms, worked out in chest axes: hand first, then shoulder, elbow, forearm and wrist
        hand, spine, blade, edge = f"hand_{s}", W["spine_03"], None, None
        loose_hand = gl(extra[hand] + np.zeros((n + 1, 3))) / 100
        local = lambda v: turned(spine.transpose(0, 2, 1), v)
        W[f"clavicle_{s}"] = spine
        place(f"clavicle_{s}")
        place(f"upperarm_{s}")
        sh = P[f"upperarm_{s}"]
        if weapon.get("offhand") and s != main:       # second hand stays locked to the grip
            tgt, blade, edge = P[f"hand_{main}"] - main_blade * weapon["offhand"] / 100, main_blade, main_edge
        else:
            keys = chans.get(hand)
            if not keys:                              # nobody placed it, so it hangs from its own shoulder
                tgt = sh + turned(rot(chest_a * [0, 0, 1]), gl(sample(hand) + [0, 18 * k, 0]) / 100 + loose_hand)
            elif world:
                tgt = gl(sample(hand)) / 100
                tgt = tgt if stepped else arc(tgt, sh, keys, loop, hand, notes)
            else:                                     # its keys hold in the world, but on the way from one to the next it swings with the chest
                seen = {f: (v / 100, keys[f][1]) for f, v in zip(keys, from_chest([v for v, _ in keys.values()], list(keys)))}
                tgt = curve(seen, n, loop, stepped, carry)
                tgt = tgt if stepped else trail(hand, arc(tgt, k * .18 * LEFT, seen, loop, hand, notes))
                tgt = chest + turned(spine, tgt + loose_hand)
            if f"blade_{s}" in chans:                 # the edge should lead the cut. Only near top speed: a wind-up is pulled back by the spine of the blade
                blade = point(f"blade_{s}", UP + FWD / 2)[0] if world else turned(spine, point(f"blade_{s}", UP + FWD / 2, from_chest)[0])
                v = np.gradient(tgt + blade * weapon.get("length", 90) / 100, axis=0) * fps * (not stepped)
                speed = norm(np.cross(v, blade))[:, None]
                edge = across(v, blade) * np.clip(3 * speed / max(speed.max(), 5) - 1, 0, 1)
                edge[ends] = 0
        near = norm(tgt - sh) * 100
        if near.min() < 12:
            notes.append(f"TOO CLOSE  {hand} is {near.min():.0f} cm from its own shoulder at frame {int(near.argmin())}: an arm cannot fold that far and the elbow will pop. Keep 15 or more.")
        W[f"clavicle_{s}"] = spine @ rot(extra["shoulders"] * [0, k, 0]) @ shoulder(k, local(tgt - sh), smooth)      # and up with every breath
        place(f"upperarm_{s}")
        sh = P[f"upperarm_{s}"]
        to = local(tgt - sh)
        where = np.c_[np.ones(n + 1), to / .54 * [k, 1, 1]]
        armed = blade is not None
        (bent, bent_by), (facing, faced_by) = point(f"elbow_{s}", -UP), point(f"palm_{s}", -k * LEFT - UP / 2)
        pole = unit(bent_by * bent + (1 - bent_by) * unit(where @ ELBOW * [k, 1, 1]))
        palm = faced_by * facing                      # left alone, an empty hand turns over as it reaches forward, and a grip follows the blade
        if not armed:
            palm = palm + (1 - faced_by) * (where @ FACING - 3 * np.maximum(where[:, 3:] - .5, 0) * UP) * [k, 1, 1]
        # captured is set by kimodo.py: the elbows come from a take, so the palms do not move them
        trust = 4 if clip.get("captured") else 36 - (6 if armed else 22) * bent_by, 25 if armed else 15 - 3 * faced_by, 30 / np.maximum(faced_by, 1e-6)
        if "first" in clip:                           # a hit of a combo starts with the arms of the one before it
            trust = [np.broadcast_to(t, (n + 1, 1)).copy() for t in trust]
            trust[0][0] = trust[1][0] = 4

        def reach(edge, pull, clear=None):
            """The whole arm, for an edge and what is in the way of its elbow (see arm): elbow, hand, where the elbow points, how far short it falls, then the forearm, its thumb side
            (for a part of its turn), its palm, and the wrist of a hand that holds a weapon."""
            el, wr, sd, roll, gap = arm(k, to, pole, palm, local(blade) if armed else None, local(edge) if armed else None,
                                        trust, 99 if stepped else 30 / fps, smooth, loop, pull, clear)
            a = unit(wr - el)
            e = across(-el, a)                        # the inside of the elbow
            thumb = lambda part: np.cos(np.radians(k * roll * part))[:, None] * e + np.sin(np.radians(k * roll * part))[:, None] * np.cross(a, e)
            N = k * np.cross(a, thumb(1))
            return el, wr, sd, gap, a, thumb, N, smooth(hold(*((local(blade) * v).sum(-1) for v in (a, thumb(1), N)))[:, :3], 5).T if armed else None

        def astray(held):
            """How far the weapon points away from where it should (degrees), and does that show? Nobody sees a small miss for one frame."""
            miss = np.degrees(np.arccos(np.clip((held * blade).sum(-1), -1, 1)))
            return miss, miss.max() > 25 or (miss > 15).sum() > fps / 30

        blows, step = hits if s == main and weapon.get("edge", True) else [], max(1, round(240 / fps))

        def seen(el, wr, sd, gap, a, thumb, N, wrist):
            """What the weapon in this arm does: see cutting(), then its line between the frames, and astray()."""
            fingers, _, held = grasp(a, thumb(1), N, *wrist)
            X, D = finer((sh + turned(spine, wr))[:, None], (spine @ basis(held, fingers))[:, None], step)
            line, sharp = D[:, 0, :, 0], D[:, 0, :, 2]
            return *cutting(X[:, 0], line, sharp, weapon.get("length", 90) / 100, blows, step), line, astray(turned(spine, held))

        ask = edge, PULL[0]
        done = reach(*ask)
        if armed and blows and not stepped:           # does the edge lead every cut?
            flat = lambda cuts: sum(miss for _, stab, miss in cuts if stab < STAB)
            cuts, *flight, (astray_by, lost) = seen(*done)
            sharp, where = sharpen(edge, blade, blows, cuts, *flight, step, 30 / fps)
            for pull in PULL[1:] if where.any() else ():
                want = sharp, PULL[0] + where * (pull - PULL[0])
                again = reach(*want)
                then_cuts, *_, (then_by, then_lost) = seen(*again)
                if flat(cuts) - flat(then_cuts) > max(then_by.max() - astray_by.max(), 0) and then_lost <= lost:      # the edge wins more than the blade loses
                    ask, done, edge = want, again, sharp
                    break

        def within(el):
            """How deep the forearm is in the trunk (cm) with its elbow at each of these places [frame, place, xyz], seen from the shoulder. Or in the other arm, once that is known, if both hold one handle."""
            along = np.linspace(0, 1, 6)[:, None]
            p = el[:, :, None] * (1 - along) + done[1][:, None, None] * along
            world = sh[:, None] + p.reshape(n + 1, -1, 3) @ spine.transpose(0, 2, 1)
            deep = in_trunk(world, hip_line, chest, W["pelvis"] @ LEFT, spine @ LEFT)
            if weapon.get("offhand") and (s != main or len(arms) > 2):
                deep = np.maximum(deep, in_arm(world, "rl"[s == "r"]))
            return (deep.reshape(p.shape[:-1]) + ARM[:6]).max(-1)

        deep = within(done[0][:, None])[:, 0] - INSIDE["our arm"]
        if ((deep > 0).sum() > 1 or (deep[ends] > 0).any()) and not stepped:                  # then look for an elbow that keeps it out, and get there in time
            away = np.abs(now[:, None] - now)
            away = np.minimum(away, n - away) if loop else away
            much = np.clip((np.clip(deep / 2 + 1, 0, 1) - away * 5 / fps).max(1), 0, 1)
            much[ends] = deep[ends] > 0                                                       # judged alone: the same pose, the same arm

            def harm(arm):
                """What it costs the rest, on every frame: a jerk of the elbow away from the hits, a weapon that points elsewhere, and its edge. 1 is as much as nobody sees."""
                out = np.ones((3, n + 1))
                out[0, 1:-1] = norm(np.diff(sh + turned(spine, arm[0]), 2, axis=0)) / .12
                for a, z in hits:
                    out[0, max(0, a - round(fps / 8)):z + round(fps / 5)] = 1
                if armed:
                    cuts, *_, (out[1], _) = seen(*arm)
                    out[1] /= 15 if s == main else 30                                         # the second hand only has to look like it holds on
                    for (a, z), (_, stab, miss) in zip(blows, cuts):
                        out[2, max(0, a - 1):z + 1] = miss / AIM * (stab < STAB)
                return np.maximum(out, 1)

            before = harm(done)
            limit = before + (before > 1) * [[.3], [.7], [.3]]
            for tries in range(6, -1, -1):            # where that is too much, going round counts less, and if nothing helps it stays as it was
                done = reach(*ask, lambda places: CLEAR[0] * much[:, None] * np.clip(within(places), 0, CLEAR[1]) ** 2)
                worse = (harm(done) > limit).any(0)
                if not tries or not worse.any():
                    break
                near = (worse & (away <= fps / 8)).any(1)
                near[ends] = worse[ends]
                much = much * (np.where(near, .5, 1) if tries > 1 else np.isin(now, ends))
        el, wr, sd, short[hand], a, thumb, N, wrist = done
        P[f"lowerarm_{s}"], P[hand] = sh + turned(spine, el), sh + turned(spine, wr)
        T = thumb(1)
        shape = sample(f"fingers_{s}") if f"fingers_{s}" in chans else np.repeat([HANDS["grip" if armed else styles[s]]], n + 1, 0)
        resting, late, shape = shape[:, :2], shape[:, 2:3], shape[:, 3:].copy()
        closed = np.clip(shape[:, [5, 9, 13, 17]].mean(1) / 98, 0, 1)
        if armed:
            side, bend, tip = wrist
        else:                                         # a loose hand trails its forearm, a fist hardly does
            v = np.gradient(turned(spine, a), axis=0) * fps * (not stepped)
            lag = np.degrees(late * np.stack([(v * turned(spine, x)).sum(-1) for x in (N, T)], 1))
            lag[[0, -1]] = (lag[0] + lag[-1]) / 2 if loop else 0
            lag = 40 * np.tanh(lag / 40)              # and the wrist of an open hand gives what turning the forearm cannot: a palm flat on a table, or held up to say stop
            lag[:, 0] += np.clip((.75 - closed) / .3, 0, 1) * faced_by[:, 0] * np.clip(np.degrees(np.arcsin(np.clip((facing * a).sum(-1), -1, 1))), -50, 50)
            bend, side = (resting + smooth(sample(f"wrist_{s}") - lag, 5)).T
            side, bend, tip = np.clip(side, -TO_LITTLE, TO_THUMB), np.clip(bend, -TO_BACK, TO_PALM), np.full(n + 1, 22.)
        fingers, knuckles, held = grasp(a, T, N, side, bend, tip)
        rest = basis(out, FWD).T
        W[f"upperarm_{s}"] = spine @ basis(unit(el), sd) @ basis(out, -FWD).T
        W[f"lowerarm_{s}"] = spine @ basis(a, thumb(.6)) @ rest             # the forearm takes most of its turn, the wrist joint the rest
        W[hand] = spine @ basis(fingers, knuckles) @ rest
        W[f"weapon_{s}"] = spine @ basis(held, fingers) @ basis(FWD, out).T
        place(f"weapon_{s}")
        if not stepped:                               # open fingers trail the hand and open when the wrist bends to the palm, a fist loosens between hits
            v = np.gradient(turned(spine, fingers), axis=0) * fps
            v[ends] = 0
            swing = -np.degrees(.045 * (v * turned(spine, k * np.cross(fingers, knuckles))).sum(-1)) - .35 * (bend - resting[:, 0])
            shape += (1 - closed)[:, None] * 25 * np.tanh(smooth(swing[:, None], 3) / 25) * GIVE - (closed * (1 - squeeze))[:, None] * (.4 if armed else 1) * SLACK
        for b, turn in curl(s, W[hand], shape).items():
            W[b] = turn
            place(b)
        held = turned(spine, held)
        aimed = [f for f, (v, _) in given.get(f"palm_{s}", {}).items() if v]
        if aimed:
            miss = np.degrees(np.arccos(np.clip((k * np.cross(fingers, knuckles) * facing).sum(-1), -1, 1)))[aimed]
            if miss.max() > 60:
                notes.append(f"PALM OUT OF REACH  {hand} faces {miss.max():.0f} deg away from your palm_{s} at frame {aimed[int(miss.argmax())]}: a palm can only face sideways from its forearm. "
                             "Aim it across the forearm, or move the elbow" + (', or open the hand ("hands": "relaxed") so that the wrist can bend.' if not armed and closed.max() > .8 else "."))
        if armed:
            miss, lost = astray(held)
            if lost and (s == main or not weapon.get("offhand")):
                notes.append(f"BLADE OUT OF REACH  {hand} would have to break its wrist to point the weapon that way at frame {int(miss.argmax())}, so it is {miss.max():.0f} deg off "
                             f"({int((miss > 15).sum())} frames are more than 15 off). Move the hand, or turn the blade less there.")
        if s == main:
            main_blade, main_edge = held if armed else None, edge
            if weapon.get("offhand") and not armed:
                fail(f"weapon.offhand needs blade_{main} keys")
        elif weapon.get("offhand") and len(arms) < 3 and not stepped:                         # do the arms still go through each other? Then the leading one makes room as well
            a, b = P[f"lowerarm_{s}"][:, None], P[hand][:, None]
            deep = (in_arm(a + (b - a) * np.linspace(0, 1, 6)[:, None], main) + ARM[:6]).max(1) - INSIDE["our arm"]
            if (deep > 0).sum() > 1 or (deep[ends] > 0).any():
                arms += arms
                del notes[said:]
    loose = .01 if weapon.get("offhand") or world else .03      # a hand a little too far just gives a straight arm
    for b, gap in short.items():
        if gap.max() > (loose if b.startswith("hand") else .03 if free[b[-1]].any() else .01):
            f = int(gap.argmax())
            notes.append(f"OUT OF REACH  {b}: target is {gap.max() * 100:.0f} cm too far at frame {f} "
                         f"(short on {int((gap > .01).sum())} frames). Move the hips/chest closer or pull the target in.")
    twist, most = np.abs(chest_a - hips_a)[:, 2], 70 + 30 * np.maximum(free["l"], free["r"])      # the hips of a kick go a long way round on one leg
    if (twist > most).any():
        f = int((twist - most).argmax())
        notes.append(f"OVER-TWIST  chest is turned {twist[f]:.0f} deg from the hips at frame {f} (people stop near {most[f] - 10:.0f}).")
    return np.stack([W[b] for b in NAMES], 1), np.stack([P[b] for b in NAMES], 1), notes


def arc(p, shoulder, keys, loop, name, notes):
    """Straight lines between hand keys cut through the body, so blend the distance from the shoulder between keys instead."""
    fr, now = sorted(keys), np.arange(len(p))
    p, rel = p.copy(), p - shoulder
    r = norm(rel)
    far = curve({f: ([np.interp(f, now, r)], keys[f][1]) for f in fr}, len(p) - 1, loop)[:, 0]      # at the pace of each key's ease, or a punch loses its snap
    for a, b in zip(fr, fr[1:]):
        s = (now >= a) & (now <= b)
        if b - a < 2 or keys[a][1] == "hold" or np.allclose(keys[a][0], keys[b][0]) or not s.any():
            continue
        if r[s].min() < .4 * far[s].min():
            notes.append(f"NEEDS A BREAKDOWN  {name} passes close to its shoulder between frames {a:.0f} and {b:.0f}: key a pose in between to choose the arc.")
            continue
        p[s] = (p - rel * (1 - far / np.maximum(r, 1e-6))[:, None])[s]
    return p


def curl(s, hand, shape):
    """Turns of the finger bones of one hand, from the turn of the hand and the angles in HANDS."""
    along, palm, out = LEFT if s == "l" else -LEFT, -UP, {}
    for i, finger in enumerate(FINGERS):
        a = shape[:, 4 * i:4 * i + 4]
        if finger == "thumb":                         # comes round to the front of the palm, then folds over the fingers
            points = THUMB @ [along, FWD, palm]
            axis = unit(np.cross(points, FOLD @ [along, FWD, palm]))
            turns = about(np.cross(FWD, palm), a[:, 0]) @ about(unit(np.cross(points, along)), a[:, 1]), about(axis, a[:, 2]), about(axis, a[:, 3])
        else:
            axis = np.cross(along, palm)
            turns = about(axis, a[:, 0]) @ about(np.cross(along, FWD), a[:, 3]), about(axis, a[:, 1]), about(axis, a[:, 2])
        turn = hand
        for j, t in enumerate(turns, 1):
            turn = out[f"{finger}_0{j}_{s}"] = turn @ t
    return out


# ---------- .glb ----------
def quats(m):
    """Rotation matrices (F,3,3) -> xyzw, sign-continuous so linear playback takes the short way."""
    out = np.empty((len(m), 4))
    for i, r in enumerate(m):
        k = np.array([[r[0, 0] - r[1, 1] - r[2, 2], 0, 0, 0], [r[0, 1] + r[1, 0], r[1, 1] - r[0, 0] - r[2, 2], 0, 0],
                      [r[0, 2] + r[2, 0], r[1, 2] + r[2, 1], r[2, 2] - r[0, 0] - r[1, 1], 0],
                      [r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1], np.trace(r)]])
        q = np.linalg.eigh(k)[1][:, -1]               # eigh reads the lower triangle
        out[i] = -q if i and q @ out[i - 1] < 0 else q
    return out


def in_memory(W, P):
    """What read_glb() would say about poses from solve()."""
    M, rest = np.tile(np.eye(4), (*P.shape[:2], 1, 1)), np.tile(np.eye(4), (len(NAMES), 1, 1))
    M[..., :3, :3], M[..., :3, 3], rest[:, :3, 3] = W, P, REST
    return NAMES, PARENT, M, rest


def write_glb(path, clip, W, P):
    buf, views, accs = bytearray(), [], []

    def acc(a, kind, ctype=5126, target=None, minmax=False):
        a = np.asarray(a, {5126: "<f4", 5123: "<u2"}[ctype])
        views.append({"buffer": 0, "byteOffset": len(buf), "byteLength": a.nbytes} | ({"target": target} if target else {}))
        buf.extend(a.tobytes())
        buf.extend(b"\0" * (-len(buf) % 4))
        accs.append({"bufferView": len(views) - 1, "componentType": ctype, "count": len(a), "type": kind}
                    | ({"min": np.atleast_1d(a.min(0)).tolist(), "max": np.atleast_1d(a.max(0)).tolist()} if minmax else {}))
        return len(accs) - 1

    verts, idx, joints = [], [], []                   # one box per bone: Unreal needs a skinned mesh to import a skeleton

    def box(j, start, end, thick, wide):
        axis = unit(end - start)
        u = unit(np.cross(axis, FWD if abs(axis @ FWD) < .9 else UP))
        v, n0 = np.cross(axis, u), len(verts)
        verts.extend(c + (u * x * thick + v * y * wide) / 100 for c in (start, end) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
        joints.extend([[j, 0, 0, 0]] * 8)
        idx.extend(n0 + i for i in (0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7))

    for j, b in enumerate(NAMES):
        kids = [c for c in NAMES if BONES[c][0] == b and c[:5] not in ("thigh", "clavi")]
        size = BONES[b][2]
        if not size:
            continue
        palm = b.startswith("hand")                   # flat, so that a turned hand looks turned
        end = gl(TIP[b]) / 100 if b in TIP else REST[NAMES.index(kids[0])]
        box(j, REST[j], end, size / 2 if palm else size, size * 1.3 if palm else size)
    nodes = [{"name": b, "translation": (REST[j] - (REST[PARENT[j]] if j else 0)).tolist()} for j, b in enumerate(NAMES)]
    for j, p in enumerate(PARENT):
        if p >= 0:
            nodes[p].setdefault("children", []).append(j)
    nodes.append({"name": "Body", "mesh": 0, "skin": 0})
    ibm = np.tile(np.eye(4), (len(NAMES), 1, 1))
    ibm[:, 3, :3] = -REST                             # column-major, so translation sits in the last row
    times = acc(np.arange(len(P)) / clip.get("fps", 30), "SCALAR", minmax=True)
    samplers, channels = [], []
    for j, p in enumerate(PARENT):
        local = W[:, j] if p < 0 else W[:, p].transpose(0, 2, 1) @ W[:, j]
        tracks = [("rotation", quats(local), "VEC4")]
        if p <= 0:
            tracks.append(("translation", P[:, j] if p < 0 else np.einsum("fji,fj->fi", W[:, p], P[:, j] - P[:, p]), "VEC3"))
        for what, data, kind in tracks:
            samplers.append({"input": times, "output": acc(data, kind), "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": j, "path": what}})
    doc = {"asset": {"version": "2.0", "generator": "game-anim motion.py"}, "scene": 0, "scenes": [{"nodes": [0, len(NAMES)]}], "nodes": nodes,
           "meshes": [{"name": "Body", "primitives": [{"attributes": {
               "POSITION": acc(verts, "VEC3", target=34962, minmax=True), "JOINTS_0": acc(joints, "VEC4", 5123, 34962),
               "WEIGHTS_0": acc([[1, 0, 0, 0]] * len(verts), "VEC4", target=34962)}, "indices": acc(idx, "SCALAR", 5123, 34963)}]}],
           "skins": [{"joints": list(range(len(NAMES))), "skeleton": 0, "inverseBindMatrices": acc(ibm.reshape(-1, 16), "MAT4")}],
           "animations": [{"name": clip["name"], "samplers": samplers, "channels": channels}]}
    doc |= {"accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(buf)}]}
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    Path(path).write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(buf)) + struct.pack("<I4s", len(js), b"JSON") + js
                           + struct.pack("<I4s", len(buf), b"BIN\0") + bytes(buf))


def read_glb(path, fps=30):
    """Any .glb or .gltf -> node names, parents, per-frame world matrices, rest world matrices (metres)."""
    path = Path(path)
    raw, packed = path.read_bytes(), None
    if raw[:4] == b"glTF":
        size = struct.unpack_from("<I", raw, 12)[0]
        doc, packed = json.loads(raw[20:20 + size]), raw[28 + size:]
    elif path.suffix.lower() == ".gltf":
        doc = json.loads(raw.decode("utf-8-sig"))
    else:
        fail(f"{path} is not a .glb. Export one from Unreal (Asset Actions > Export) or Blender (File > Export > glTF).")
    if not doc.get("animations"):
        fail(f"this {path.suffix} holds no animation")

    @lru_cache(None)
    def blob(i):
        """The numbers: inside a .glb, and in a .gltf written into it as text or kept in a file next to it."""
        uri = doc["buffers"][i].get("uri")
        if uri is None:
            return packed
        if uri.startswith("data:"):
            return base64.b64decode(uri.split(",", 1)[1])
        if not (path.parent / unquote(uri)).is_file():
            fail(f"{path.name} keeps its numbers in {uri}, and that file is not next to it. Copy both, or export a .glb")
        return (path.parent / unquote(uri)).read_bytes()

    def get(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        t = np.dtype({5126: "<f4", 5123: "<u2", 5122: "<i2", 5121: "u1", 5120: "i1"}[a["componentType"]])
        w = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
        at, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", w * t.itemsize)
        x = np.array([np.frombuffer(blob(v["buffer"]), t, w, at + k * step) for k in range(a["count"])], float)
        return x if t.kind == "f" else x / np.iinfo(t).max

    nodes, anim = doc["nodes"], max(doc["animations"], key=lambda a: len(a["channels"]))
    parent = [-1] * len(nodes)
    for i, nd in enumerate(nodes):
        for c in nd.get("children", []):
            parent[c] = i
    tracks = {(c["target"]["node"], c["target"]["path"]): anim["samplers"][c["sampler"]] for c in anim["channels"] if "node" in c["target"]}
    end = max(get(s["input"])[-1, 0] for s in tracks.values())
    t = np.arange(round(end * fps) + 1) / fps

    def sample(i, path, default):
        s = tracks.get((i, path))
        if not s:
            return np.repeat([nodes[i].get(path, default)], len(t), 0).astype(float)
        x, y, mode = get(s["input"])[:, 0], get(s["output"]), s.get("interpolation", "LINEAR")
        y = y[1::3] if mode == "CUBICSPLINE" else y
        if path == "rotation":
            for k in range(1, len(y)):
                y[k] *= -1 if y[k] @ y[k - 1] < 0 else 1
        if mode == "STEP":
            return y[np.clip(np.searchsorted(x, t + 1e-6, "right") - 1, 0, None)]
        return np.stack([np.interp(t, x, y[:, c]) for c in range(y.shape[1])], -1)

    def local(T, Q, S):
        x, y, z, w = unit(Q).T
        m = np.zeros((len(T), 4, 4))
        m[:, :3, :3] = np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 2 * (x * y + z * w), 1 - 2 * (x * x + z * z),
                                 2 * (y * z - x * w), 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1).reshape(-1, 3, 3) * S[:, None]
        m[:, :3, 3], m[:, 3, 3] = T, 1
        return m

    done, rest, trs = {}, {}, (("translation", [0, 0, 0]), ("rotation", [0, 0, 0, 1]), ("scale", [1, 1, 1]))

    def world(i):
        if i not in done:
            nd = nodes[i]
            if "matrix" in nd:
                m = r = np.repeat([np.array(nd["matrix"]).reshape(4, 4).T], len(t), 0)
            else:
                m, r = local(*(sample(i, k, d) for k, d in trs)), local(*(np.array([nd.get(k, d)], float) for k, d in trs))
            r = r[:1]
            if parent[i] >= 0:
                m, r = world(parent[i]) @ m, rest[parent[i]] @ r
            done[i], rest[i] = m, r
        return done[i]

    M = np.stack([world(i) for i in range(len(nodes))], 1)
    return [nd.get("name", "") for nd in nodes], parent, M, np.concatenate([rest[i] for i in range(len(nodes))])


def read_bvh(path, fps=None):
    """A .bvh in centimetres, Y up -> the same four things as read_glb, plus the rate used. fps=None keeps the file's own."""
    words = iter(Path(path).read_text(encoding="utf-8").split())
    names, parent, offset, channels, stack = [], [], [], [], []
    for w in words:
        if w in ("ROOT", "JOINT", "End"):
            name = next(words)
            names.append("" if w == "End" else name)
            parent.append(stack[-1] if stack else -1)
            offset.append([0, 0, 0])
            channels.append([])
        elif w == "{":
            stack.append(len(names) - 1)
        elif w == "}":
            stack.pop()
        elif w == "OFFSET":
            offset[stack[-1]] = [float(next(words)) for _ in range(3)]
        elif w == "CHANNELS":
            channels[stack[-1]] = [next(words) for _ in range(int(next(words)))]
        elif w == "MOTION":
            break
    try:
        assert names and next(words) == "Frames:"
        count = int(next(words))
        assert [next(words), next(words)] == ["Frame", "Time:"]
        step = float(next(words))
        data = np.array([float(w) for w in words]).reshape(count, sum(map(len, channels)))
    except (AssertionError, StopIteration, ValueError):
        fail(f"{path} is not a complete .bvh: the motion block does not match the skeleton")
    offset = np.array(offset) / 100
    rest = np.repeat([np.eye(4)], len(names), 0)
    for j, p in enumerate(parent):
        rest[j, :3, 3] = offset[j] + (rest[p, :3, 3] if p >= 0 else 0)
    rest[:, 1, 3] -= rest[:, 1, 3].min()              # files often put the resting hips at the origin, so stand the skeleton on the floor
    if not .5 < np.ptp(rest[:, 1, 3]) < 4:
        fail(f"the skeleton in {path} is {np.ptp(rest[:, 1, 3]):.2f} m tall if its units are centimetres, Y up. Export it again in centimetres with a standing rest pose (Kimodo: --bvh_standard_tpose).")
    fps = fps or round(1 / step)
    t = np.arange(round((count - 1) * step * fps) + 1) / fps
    data = data[np.clip(np.round(t / step).astype(int), 0, count - 1)]   # shortcut: nearest frame, interpolate if a slower file must be sampled faster
    M, at = np.tile(np.eye(4), (len(t), len(names), 1, 1)), 0
    for j, p in enumerate(parent):
        m = np.tile(np.eye(4), (len(t), 1, 1))
        m[:, :3, 3] = offset[j]
        for c in channels[j]:
            v, k = data[:, at], "XYZ".index(c[0])
            at += 1
            if c.endswith("position"):
                m[:, k, 3] = v / 100                  # replaces the offset, as Blender reads it
            else:
                a, b = (k + 1) % 3, (k + 2) % 3
                q = np.tile(np.eye(3), (len(t), 1, 1))
                q[:, a, a] = q[:, b, b] = np.cos(np.radians(v))
                q[:, b, a] = np.sin(np.radians(v))
                q[:, a, b] = -q[:, b, a]
                m[:, :3, :3] = m[:, :3, :3] @ q
        M[:, j] = M[:, p] @ m if p >= 0 else m
    return names, parent, M, rest, fps


# ---------- measuring ----------
ALIASES = {"root": ["root"], "pelvis": ["pelvis", "hips", "hip"], "head": ["head"],
           "chest": ["spine05", "spine03", "upperchest", "chest", "spine2", "spine003", "spine002"]}
for s, side in (("l", "left"), ("r", "right")):
    for k, v in {"upperarm": "upperarm arm", "lowerarm": "lowerarm forearm", "hand": "hand", "thigh": "thigh upleg upperleg leg",
                 "calf": "calf shin lowerleg leg", "foot": "foot", "ball": "ball toe toebase toes", "clavicle": "clavicle shoulder collar", "weapon": "weapon"}.items():
        ALIASES[f"{k}_{s}"] = [x for w in v.split() for x in (w + s, side + w)]
    for k in FINGERS:
        for i, part in enumerate(("metacarpal proximal distal" if k == "thumb" else "proximal intermediate distal").split(), 1):
            ALIASES[f"{k}_0{i}_{s}"] = [x for w in ([k, "little"] if k == "pinky" else [k]) for x in (f"{w}0{i}{s}", f"{side}hand{w}{i}", f"{side}{w}{part}", f"{side}{w}{i}", f"{w}{i}{s}")]
HELPERS = ("clavicle", "weapon", *FINGERS)            # used to read the joints, not measured or drawn as body parts


def find_bones(names):
    clean = ["".join(c for c in n.split(":")[-1].lower() if c.isalnum()) for n in names]
    B = {k: clean.index(next(a for a in v if a in clean)) for k, v in ALIASES.items() if set(v) & set(clean)}
    for s in "lr":                                    # "LeftLeg" is the thigh in Kimodo (with LeftShin) but the calf in Mixamo
        if B.get(f"thigh_{s}", -1) == B.get(f"calf_{s}"):
            del B[f"thigh_{s}"]
    return B


def spans(mask):
    e = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0]))
    return [(int(a), int(b) - 1) for a, b in zip(e[::2], e[1::2])]


def degrees_of(m):
    """How far a rotation matrix turns."""
    return np.degrees(np.arccos(np.clip((np.trace(m, axis1=-2, axis2=-1) - 1) / 2, -1, 1)))


def on_spot(pose, rest, B, under="pelvis"):
    """Where the joints of one pose are, seen from the floor under the hips (or from the root, if there is one) and the way the root faces (metres)."""
    p = pose[:, :3, 3] - (pose[B[under], :3, 3] if under in B else 0) * np.array([1, 0, 1])
    if "root" in B:
        turn = pose[B["root"], :3, :3] @ rest[B["root"], :3, :3].T
        p = p @ (turn / np.cbrt(np.linalg.det(turn)))
    return p


def halfway(gap):
    """gap: how far something still is from its pose at the hit, one value per frame, ending on the hit. When was it last half way there?"""
    f = int(np.flatnonzero(gap >= gap.max() / 2)[-1])
    return f + (gap[f] - gap.max() / 2) / max(gap[f] - gap[min(f + 1, len(gap) - 1)], 1e-9)


def room(a, b, c, bend):
    """How many cm further the end of a limb (joints a, b, c) could go before only this much bend is left in its middle joint (degrees)."""
    upper, lower = norm(b - a), norm(c - b)
    return max(0, 100 * (np.sqrt(upper ** 2 + lower ** 2 + 2 * upper * lower * np.cos(np.radians(bend))) - norm(c - a)))


# What 19 motion-captured hits with the hand have in common, as the weakest of them did it. A hit outside these looks soft.
# Top speed of the hand against the hips and of the shoulder behind it (m/s), how far from straight the arm still is at its longest (degrees),
# and how early the hips may be (ms). A weapon does some of the work itself, and two hands on it keep the arms bent and the hips further ahead.
HIT_LIMITS = {False: (13, 5.5, 50, 75), True: (11, 5.5, 70, 130)}

# The same for 32 motion-captured kicks: top speed of the foot against the hips and of the hip joint behind it (m/s), how far the knee folds first
# and how far from straight it still is at its longest (degrees).
KICK_LIMITS = 12, 3.5, 45, 25

# A strike is over when hands, feet and head are at most this far from where they are on guard (cm).
FINISHED = 25

# A wrist counts as broken past these: to the palm, to the back, to the thumb, to the little finger (degrees). Real strikes stay well inside.
WRIST_LIMITS = 75, 70, 38, 45

# And a hand that is turned on its forearm past these: palm down, palm up. People stop near 90, one captured arm reached 133 with the palm up.
TURN_LIMITS = 100, 140

# And an ankle: toes pointed, toes pulled up, sole turned in or out. In 53 captured strikes and kicks only one clip goes further.
ANKLE_LIMITS = 85, 62, 66

# And how far a knee may run ahead of both its hip and its ankle in a thirtieth of a second (cm). In 52 captured strikes and kicks it is 11 at most.
KNEE_LIMIT = 16


def joints(X, D, rest, B, fps, held=()):
    """What positions cannot show: how far wrists bend, how forearms turn, whether shoulders help, whether elbows flip.

    X: where each joint is. D: how far it is turned from the rest pose, in world axes. rest: where it rests. B: name -> joint.
    held: frames on which a kick lands, since captured side kicks hold their longest pose with the whole body.
    The limits are set so that 20 motion-captured strikes pass. Returns facts, problems and each hand's axes for the pictures."""
    R, bad, hands = [], [], {}
    back = lambda m: np.swapaxes(m, -1, -2)
    chest, fwd = B.get("chest", B["pelvis"]), unit(np.cross(rest[B["thigh_l"]] - rest[B["thigh_r"]], UP))
    sides = [s for s in "rl" if {f"upperarm_{s}", f"lowerarm_{s}"} <= set(B)]
    trip = {s: norm(np.ptp(turned(back(D[:, chest]), X[:, B[f"hand_{s}"]] - X[:, chest]), axis=0)) * 100 for s in sides}      # cm, seen from the chest
    for s in sides:
        k, (u, l, h) = (1 if s == "l" else -1), (B[f"{b}_{s}"] for b in ("upperarm", "lowerarm", "hand"))
        # The hand's own axes: along the fingers, to the thumb, out of the palm. In the rest pose palms face down and thumbs
        # forward, unless there are finger bones to tell.
        f0 = unit(rest[h] - rest[l])
        t0 = across(rest[B[f"index_01_{s}"]] - rest[B[f"pinky_01_{s}"]] if {f"index_01_{s}", f"pinky_01_{s}"} <= set(B) else fwd, f0)
        if f"middle_01_{s}" in B:                     # Unreal's mannequins rest with hands that hang down by 4 to 11 degrees. Straight is the middle knuckle in line with the arm, as in our T-pose
            f0 = unit(unit(rest[B[f"middle_01_{s}"]] - rest[h]) - t0 / 24)
            t0 = across(t0, f0)
        fingers, thumb, palm = (D[:, h] @ v for v in (f0, t0, k * np.cross(f0, t0)))
        fore = unit(X[:, h] - X[:, l])
        digits = [[B[f"{g}_0{i}_{s}"] for i in (1, 2, 3)] for g in FINGERS if {f"{g}_0{i}_{s}" for i in (1, 2, 3)} <= set(B)]
        digits = np.array(digits, int).reshape(-1, 3)
        spots = X[:, digits] - X[:, None, None, h]
        tips = spots[:, :, 2:] + np.einsum("fgij,gj->fgi", D[:, digits[:, 2]], .9 * (rest[digits[:, 2]] - rest[digits[:, 1]]))[:, :, None]
        hands[s] = fore, fingers, thumb, palm, across(D[:, l] @ t0, fore), np.concatenate([spots, tips], 2), D[:, digits] @ (k * np.cross(f0, t0))
        x, y, z = ((fore * v).sum(-1) for v in (fingers, thumb, palm))
        bend, side = -np.degrees(np.arctan2(z, x)), -np.degrees(np.arctan2(y, np.hypot(x, z)))              # to the palm, to the thumb
        inside, level = across(X[:, u] - X[:, l], fore), across(thumb, fore)
        turn = np.degrees(np.arctan2((np.cross(inside, level) * fore).sum(-1), (inside * level).sum(-1))) * k
        elbow = np.degrees(np.arccos(np.clip((unit(X[:, l] - X[:, u]) * fore).sum(-1), -1, 1)))
        wrist = back(D[:, l]) @ D[:, h]
        spin = degrees_of(back(wrist[:-1]) @ wrist[1:]) * fps
        line = unit(X[:, h] - X[:, u])
        point = across(X[:, l] - X[:, u], line)
        flip = np.degrees(np.arccos(np.clip((across(point[:-1], line[1:]) * point[1:]).sum(-1), -1, 1))) * fps * (np.minimum(elbow[1:], elbow[:-1]) > 40)
        far = np.maximum(turn - TURN_LIMITS[0], -turn - TURN_LIMITS[1]) * (elbow > 30)                      # a straight arm has no inside
        if (far > 0).sum() > 1:
            f = int(far.argmax())
            bad.append(f"OVER-TURNED HAND  hand_{s} is turned {abs(turn[f]):.0f} deg on its forearm at f{f}, where people stop near 90, for {int((far > 0).sum())} frames. If it is off all the "
                       "time, its rest pose did not match when the clip was put on this skeleton. If not, let the elbow go round with it")
        turn = turn[elbow > 15] if (elbow > 15).any() else np.zeros(1)
        shrug = np.ptp(degrees_of(back(D[:, chest]) @ D[:, B[f"clavicle_{s}"]])) if f"clavicle_{s}" in B else None
        R.append(f"wrist_{s}: {bend.min():.0f}..{bend.max():.0f} deg to the palm, {side.min():.0f}..{side.max():.0f} to the thumb; forearm turns {np.ptp(turn):.0f}; "
                 f"hand spins up to {spin.max():.0f} deg/s on it" + (f"; shoulder moves {shrug:.0f}" if shrug is not None else ""))
        palmward, backward, thumbward, little = WRIST_LIMITS
        over = np.maximum.reduce([bend - palmward, -bend - backward, side - thumbward, -side - little])
        if (over > 0).sum() > 1:
            off = np.degrees(np.arccos(np.clip(x, -1, 1))) * (over > 0)
            f = int(off.argmax())
            bad.append(f"BROKEN WRIST  hand_{s} is bent {off[f]:.0f} deg at f{f}, further than a wrist goes, for {int((over > 0).sum())} frames: turn the forearm or move the hand, not the wrist")
        if spin.max() > 1900:
            bad.append(f"SPINNING HAND  hand_{s} spins {spin.max():.0f} deg/s on its forearm at f{int(spin.argmax())}: the forearm should carry the turn, spread over more frames")
        if trip[s] > 25 and max(np.ptp(bend), np.ptp(side)) < 3 and np.ptp(turn) < 8:
            bad.append(f"WELDED WRIST  hand_{s} travels {trip[s]:.0f} cm but never bends or turns: aim its palm (palm_{s}) at two or more keys")
        if shrug is not None and shrug < 3 and trip[s] > 35 and trip[s] == max(trip.values()):
            bad.append(f"LOCKED SHOULDER  shoulder_{s} stays still while hand_{s} travels {trip[s]:.0f} cm: it should go forward and up with the arm")
        if flip.max() > 3500:
            bad.append(f"ELBOW FLIPS  elbow_{s} swings round at {flip.max():.0f} deg/s at f{int(flip.argmax())}: keep the hand further from the shoulder there, or give the elbow a direction (elbow_{s})")
        wing = [(a, z) for a, z in spans((X[:, l, 1] - X[:, u, 1] > -.08) & (X[:, l, 1] - X[:, h, 1] > .08) & (norm(X[:, h] - X[:, u]) < .34)) if z - a >= .25 * fps]
        if wing:
            bad.append(f"ELBOW STICKS OUT  elbow_{s} is up at shoulder height with its hand hanging under it ({', '.join(f'f{a}-f{z}' for a, z in wing)}): put the hand 40 cm or more from its own shoulder, or turn the palm so that the elbow can drop")
    skip = max(1, round(fps / 30))                    # judge what 30 fps would show: at 60 every key looks like a stop, and at 120 a fast knee like a jump
    for s in "lr":
        if {f"calf_{s}", f"foot_{s}"} <= set(B):
            leg = [X[:, B[f"{b}_{s}"]] for b in ("thigh", "calf", "foot")]
            knee = np.degrees(np.arccos(np.clip((unit(leg[1] - leg[0]) * unit(leg[2] - leg[1])).sum(-1), -1, 1)))
            ankle = back(D[:, B[f"calf_{s}"]]) @ D[:, B[f"foot_{s}"]]
            toes, sole = ankle @ fwd, across(ankle @ UP, ankle @ fwd)
            bend = np.degrees(np.arccos(np.clip(toes @ fwd, -1, 1))) * np.where(toes[:, 1] > 0, -1, 1)
            roll = np.degrees(np.arccos(np.clip((sole * across(np.tile(UP, (len(D), 1)), toes)).sum(-1), -1, 1)))
            R.append(f"ankle_{s}: toes pulled up {max(0, -bend.min()):.0f} deg, pointed {max(0, bend.max()):.0f}")
            pointed, pulled, rolled = ANKLE_LIMITS
            over = np.maximum.reduce([bend - pointed, -bend - pulled, roll - rolled])
            if (knee > 158).sum() > 1:
                f = int(knee.argmax())
                bad.append(f"KNEE FOLDS TOO FAR  knee_{s} is bent {knee[f]:.0f} deg at f{f} (people stop near 150): put foot_{s} about {room(*(p[f] for p in leg), 145):.0f} cm further from its hip")
            elif (over > 0).sum() > 1:
                f = int(over.argmax())
                bad.append(f"BROKEN ANKLE  foot_{s} is bent {max(abs(bend[f]), roll[f]):.0f} deg on its shin at f{f}, further than an ankle goes, for {int((over > 0).sum())} frames: "
                           f"give it ankle_{s} (\"point\", \"flex\" or \"loose\") while it is in the air, or turn it with the leg (foot_{s}_rot)")
            step = [norm(np.diff(p[::skip], axis=0)) * 100 * fps / skip / 30 for p in leg]
            ahead = step[1] - np.maximum(step[0], step[2])
            if ahead.max() > KNEE_LIMIT and (knee > 158).sum() < 2:                # more room for a knee that folds too far cures this too
                f, near = int(ahead.argmax()) * skip, norm(leg[2] - leg[0]) * 100
                f += int(near[f:f + skip + 1].argmin())
                bad.append(f"KNEE JUMPS  knee_{s} moves {ahead.max():.0f} cm further than its hip and its foot in one frame, at f{f}: "
                           + (f"foot_{s} is only {near[f]:.0f} cm from its hip there. Take it under the hip, about {30 - near[f]:.0f} cm further away" if near[f] < 29 else "it has to keep pointing the same way there"))
    # Do the parts all stop on the same frame, like a robot? People finish hips first and hands last.
    parts = [B[b] for b in ["chest", "head"] + [f"{b}_{s}" for b in ("upperarm", "lowerarm", "hand", "thigh", "calf") for s in "lr"] if b in B]
    V = norm(np.gradient(X[::skip, parts], axis=0)) * fps / skip * 100
    top, near, stop = V.max(0), max(2, round(.2 * fps / skip)), np.zeros_like(V, bool)
    for f in range(1, len(V) - 1):
        busy = np.maximum(V[max(0, f - near):f].max(0), V[f + 1:f + near + 1].max(0))
        stop[f] = (top > 15) & (V[f] <= V[f - 1]) & (V[f] <= V[f + 1]) & (V[f] < .2 * top) & (busy > .3 * top)
    crowd = stop.sum(1) >= .5 * max((top > 15).sum(), 1)
    for f in held:
        crowd[round(f / skip):round((f + .17 * fps) / skip) + 1] = False
    apart = norm(np.ptp(X[:, parts] - X[:, [B["pelvis"]]], axis=0)).max()      # a fighter who only bounces goes up and down as one, and that is fine
    if stop.sum() >= 6 and stop[crowd].sum() > .6 * stop.sum() and apart > .15:
        bad.append(f"ROBOT STOPS  most of the body stops on the same frames ({', '.join(f'f{int(f) * skip}' for f in np.flatnonzero(crowd))}): start the hips 2 frames before the chest, the head and free hand 1-3 after it, and keep the hips sinking or drifting sideways while they turn round")
    return R, bad, hands


def kicked(X, heading, rest, B, fps, foot, end):
    """What stands behind a kick: the knee folds and opens, the hip drives it, the standing foot turns and the body stays over it.

    heading: which way a bone faces, one value per frame. end: the frame the kick lands on.
    Returns the facts, what makes it soft, what the rest of the body leaves out, and how far the hips are from the standing foot (cm, 0 in the air)."""
    s, o = foot[-1], "rl"[foot[-1] == "r"]
    speed = lambda p: norm(np.diff(p, axis=0)) * fps
    hips, hip, knee, ankle = (X[:, B[b]] for b in ("pelvis", f"thigh_{s}", f"calf_{s}", foot))
    w, near = slice(max(0, end - round(.5 * fps)), end + 1), slice(max(0, end - round(.1 * fps)), end + round(.17 * fps) + 1)
    bend = np.degrees(np.arccos(np.clip((unit(knee - hip) * unit(ankle - knee)).sum(-1), -1, 1)))
    top, behind, fold, bent = speed((ankle - hips)[w]).max(), speed(hip[w]).max(), bend[w].max(), bend[near].min()
    far = near.start + int(bend[near].argmin())
    turn, pivot = np.ptp(heading("pelvis")[w]), np.ptp(heading(f"foot_{o}")[w])
    stand = B.get(f"ball_{o}", B[f"foot_{o}"])
    over = norm((hips - X[:, stand])[end] * [1, 0, 1]) * 100 if X[end, stand, 1] - rest[stand, 1] < .06 else 0
    fact = (f"{foot} {top:.0f} m/s (captured kicks: 15-36), the hip behind it {behind:.0f} (4-9), knee folds {fold:.0f} deg (60-156) and opens to {bent:.0f} from straight (0-19), "
            f"hips turn {turn:.0f} (35-150), standing foot turns {pivot:.0f} (20-165)" + (f", hips {over:.0f} cm from it (15-43)" if over else ""))
    fast, push, folds, straight = KICK_LIMITS
    soft = [text for wrong, text in (
        (top < fast, f"the foot reaches only {top:.0f} m/s (aim for 15-20 on a push or a side kick, 25 or more on a round or a snapping one: 2 frames from the folded knee to the hit)"),
        (behind < push, f"the hip behind it only {behind:.1f} m/s (aim for 5 or more: turn the hips in or push them forward on those same frames)"),
        (fold < folds, f"the knee folds only {fold:.0f} deg first (aim for 100 or more: bring the foot up close to the body, then out)"),
        (bent > straight, f"the leg stays bent {bent:.0f} deg (aim for 5-15: put the foot about {room(hip[far], knee[far], ankle[far], 10):.0f} cm further out at f{far})")) if wrong]
    trunk = unit(X[w, B["head"]] - hips[w])
    weak = [text.format(value) for value, least, text in (
        (turn, 20, "hips turn only {:.0f} deg (aim for 35-80 on a front kick, 100 or more on a round or a side kick)"),
        (pivot, 12, f"the standing foot_{o} turns only {{:.0f}} deg (aim for 20-50 on a front kick, 100 or more on a round or a side kick)"),
        (norm(np.ptp(hips[w], axis=0)) * 100, 35, "hips travel only {:.0f} cm (aim for 60 or more)"),
        (np.degrees(np.arccos(np.clip(trunk @ trunk[-1], -1, 1))).max(), 18, "the trunk swings only {:.0f} deg (aim for 45-75: forward in the load, away from the target at the hit)"),
        (max(norm(np.ptp((X[:, B[f"hand_{q}"]] - hips)[w], axis=0)) * 100 for q in "lr"), 30, "the hands move only {:.0f} cm (aim for 80-110: the arm on the kicking side swings down and back)")) if value < least]
    return fact, soft, weak, over


# The rest of a body in round numbers (cm, for shoulders 36 cm apart), see TRUNK: how thick its limbs are, at one end and at the other.
HEAD, THIGH, SHIN, UPPER, FORE = (7, 7), (7.4, 5), (5.4, 3.6), (5.5, 4.5), (4.6, 3.2)

BODY = {"head"} | {f"{b}_{s}" for b in ("upperarm", "lowerarm", "calf") for s in "lr"}       # the joints it takes

# And for a held weapon: how far its edge may be off the way it cuts (degrees), how far its tip may lie beside its path for one frame, its second hand
# from its place on the handle, and its tip under the floor (cm).
FLAT, JUMP, SLIP, DIP = 30, 15, 4, 4


def body(X, D, rest, B):
    """The body as simple shapes. Returns a function: points [frame, point, xyz] -> {part: how many cm inside it each of them is (minus: outside)}."""
    size = norm(rest[B["upperarm_l"]] - rest[B["upperarm_r"]]) * 100 / 36
    chest, out = B.get("chest", B["pelvis"]), unit(rest[B["thigh_l"]] - rest[B["thigh_r"]])
    shoulders = X[:, chest] + D[:, chest] @ ((rest[B["upperarm_l"]] + rest[B["upperarm_r"]]) / 2 - rest[chest])

    at, limb = lambda b: X[:, B[b]], lambda *of: in_limb(*of, size)
    head, crown = at("head"), D[:, B["head"]] @ UP * size / 100

    def depth(p, arms=()):
        parts = {"the trunk": in_trunk(p, (at("thigh_l") + at("thigh_r")) / 2, shoulders, D[:, B["pelvis"]] @ out, D[:, chest] @ out, size), "the head": limb(p, head - 4 * crown, head + 11 * crown, HEAD)}
        for s in "lr":
            hip, knee, foot = at(f"thigh_{s}"), at(f"calf_{s}"), at(f"foot_{s}")
            parts[f"thigh_{s}"] = limb(p, hip + .1 * (knee - hip), knee, THIGH)
            parts[f"calf_{s}"] = limb(p, knee, foot, SHIN)
        for s in arms:
            parts[f"arm_{s}"] = np.maximum(limb(p, at(f"upperarm_{s}"), at(f"lowerarm_{s}"), UPPER), limb(p, at(f"lowerarm_{s}"), at(f"hand_{s}"), FORE))
        return parts

    return depth, size


def deepest(*found):
    """How deep the worst point is per frame, and in which part of the body."""
    names, d = zip(*((b, v.max(1)) for parts in found for b, v in parts.items()))
    return np.max(d, 0), [names[i] for i in np.argmax(d, 0)]


def touching(X, D, rest, B, hands, fps, most, main=None):
    """Arms that go through the body, by more than most (cm), or through each other. A forearm that rests on it is fine. main: the hand that leads a weapon, if the other one holds on to it."""
    if not BODY <= set(B):
        return []
    depth, size = body(X, D, rest, B)
    wrist, fingers = {s: X[:, B[f"hand_{s}"]] for s in "lr"}, {s: hands[s][1] * size / 100 for s in "lr"}
    bad, both = [], []
    for s, o in ("rl", "lr"):
        elbow = X[:, B[f"lowerarm_{s}"]]
        p = np.stack([elbow + (wrist[s] - elbow) * t for t in np.linspace(0, 1, 6)] + [wrist[s] + fingers[s] * t for t in (4, 8)], 1)
        parts = depth(p, o)
        arm = parts.pop(f"arm_{o}")
        if not main:                                  # two hands on one handle are close by nature
            arm = np.maximum(arm, in_limb(p, wrist[o], wrist[o] + fingers[o] * 9, ARM[-2:], size))
        both.append((arm + ARM).max(1))
        move = (f"hand_{s} holds on to the weapon, so move hand_{main} further from the body there, and to the side of arm_{s}" if main and s != main else
                f"move hand_{s} further from the body there, or point its elbow out (elbow_{s})")
        bad.append((s, *deepest({b: v + ARM for b, v in parts.items()}), most, move))
    bad.append(("l", np.max(both, 0), ["arm_r"] * len(X), INSIDE["other arm"],
                f"the second hand has to get past arm_{main}. Turn the blade there so that its handle points away from that forearm, or lift that elbow (elbow_{main})" if main else "keep hand_l and hand_r further apart there. Fine if they hold each other"))
    out = []
    for s, deep, where, most, move in bad:
        far = [(a, z) for a, z in spans(deep > most) if z - a >= round(.06 * fps) - 1]
        if far:
            f = max(range(len(deep)), key=lambda f: deep[f] * any(a <= f <= z for a, z in far))
            out.append(f"THROUGH THE BODY  arm_{s} is {deep[f]:.0f} cm inside {where[f]} at f{f} ({', '.join(f'f{a}-f{z}' for a, z in far)}): {move}")
    return out


def armed(X, D, rest, B, hands, weapon, fps, hits, fast):
    """A held weapon: does its edge lead the cut, does it stay out of the body and the floor, does the second hand stay on it?

    hits: (name, first frame, last frame) of every hit with it. fast: every frame on which something strikes. In our own clips the bone weapon_l or weapon_r says how it is held. In a file without one the
    handle lies across the palm as in any normal grip, leaning to the fingers by 22 degrees. The edge is always on the side of the knuckles.
    Returns facts, problems, and for the pictures: which hand, where it is held, where it points, where its tip is."""
    s, long, R, bad = weapon.get("hand", "r"), weapon.get("length", 90) / 100, [], []
    o, h, w = "rl"[s == "r"], B[f"hand_{s}"], B.get(f"weapon_{s}")
    fingers, thumb, palm = (D[0, h].T @ v[0] for v in hands[s][1:4])                         # at rest
    lean = 0 if w is not None else np.radians(22)
    points, sharp = np.cos(lean) * thumb + np.sin(lean) * fingers, np.cos(lean) * fingers - np.sin(lean) * thumb

    def held(X, D):
        turn = D[:, h if w is None else w]
        grip = X[:, h] + D[:, h] @ (.08 * fingers + .03 * palm) if w is None else X[:, w]
        return grip, turn @ points, turn @ sharp

    k = max(1, round(240 / fps))
    X2, D2 = finer(X, D, k)
    grip, blade, edge = held(X2, D2)
    for (title, *_), (top, stab, miss) in zip(hits, cutting(grip, blade, edge, long, [h[1:] for h in hits], k)[0]):
        named = f"{title}: " if title else ""
        R.append((named or "the hit: ") + f"weapon tip {top * fps:.0f} m/s, " + ("a stab" if stab > STAB else f"edge {miss:.0f} deg off the way it cuts (aim for 20 or less)"))
        if stab < STAB and miss > FLAT and weapon.get("edge", True):
            bad.append(f"FLAT BLADE  {named}the edge is {miss:.0f} deg off the way the blade travels, so it slaps instead of cutting: let the hand lead and the blade trail. At the hit it should still "
                       "point 15-30 deg back the way it came, and a frame before about 90. weapons.md has poses for every direction (a club or a staff has no edge: say \"edge\": false in weapon)")

    # One frame that lies far beside the line through its neighbours shows most at the end of a long weapon
    tip = (grip + blade * long)[::k]
    q = np.arange(2, len(tip) - 2)
    q = q[[not any(-4 <= (f - hit) * 30 / fps <= 6 for hit in fast) for f in q]] if len(q) else q
    jump = norm(tip[q] - (4 * (tip[q - 1] + tip[q + 1]) - tip[q - 2] - tip[q + 2]) / 6) * 100
    if len(q) and jump.max() > JUMP:
        f = int(q[jump.argmax()])
        bad.append(f"TIP JUMPS  the tip of the weapon is {jump.max():.0f} cm beside its path at f{f}, for one frame: turn the blade evenly there, or move a key a few frames away")

    # The second hand has one place on the handle. Where it is for most of the clip is that place
    if weapon.get("offhand"):
        place = np.einsum("fji,fj->fi", D[:, h if w is None else w], X[:, B[f"hand_{o}"]] - grip[::k])
        gap = norm(place - np.median(place, 0)) * 100
        loose = gap > weapon.get("slip", SLIP)
        if loose.sum() > 1:
            bad.append(f"HAND OFF THE HANDLE  hand_{o} is {gap.max():.0f} cm from its place on the handle at f{int(gap.argmax())} ({', '.join(f'f{a}-f{z}' for a, z in spans(loose))}). Fine if it lets go on purpose")

    # And the whole weapon, handle included, stays out of the body
    if BODY <= set(B):
        depth = body(X2, D2, rest, B)[0]
        line = lambda a, z: grip[:, None] + blade[:, None] * np.arange(a, z, .04)[:, None]
        end = np.median(place, 0) @ points if weapon.get("offhand") else 0                    # the handle reaches a little past the last hand
        deep, where = deepest(depth(line(end - .08, end)), depth(line(.12, long + .01), o))
        far = [(a // k, -(-z // k)) for a, z in spans(deep > INSIDE["weapon"])]
        if far:
            f = int(deep.argmax())
            bad.append(f"THROUGH THE BODY  the weapon is {deep[f]:.0f} cm inside {where[f]} at f{round(f / k)} ({', '.join(f'f{a}-f{z}' for a, z in far)}): move the hand further out, or turn the blade away from the body there")

    # nor does it dip into the floor, which is where the feet stand (retargeted clips often hover a little)
    feet = [B.get(f"ball_{q}", B[f"foot_{q}"]) for q in "lr"]
    low = (grip + blade * long)[:, 1] - np.clip(min((X[:, j, 1] - rest[j, 1]).min() for j in feet), 0, .06)
    if low.min() < -DIP / 100:
        bad.append(f"THROUGH THE FLOOR  the tip of the weapon is {-low.min() * 100:.0f} cm under the floor at f{round(low.argmin() / k)}: lift that hand, or turn the blade up there. Fine if it digs in on purpose")
    grip, blade, _ = held(X, D)
    return R, bad, (s, grip, blade, grip + blade * long)


def measure(path, loop=False, fps=None, events=None, weapon=None, home=None):
    """path: a file, or what read_glb() says about one. events: as in a clip, hit_start and so on. weapon: as in a clip, {"hand", "length", "offhand"}.
    home: the pose a strike should end in, as what read_glb() says about a clip that starts in it. Without it that is the first pose of the clip.
    Returns (facts, problems, data for the pictures)."""
    if isinstance(path, tuple):
        names, parent, M, rest = path
        fps = fps or 30
    elif Path(path).suffix.lower() == ".bvh":
        names, parent, M, rest, fps = read_bvh(path, fps)
    else:
        fps = fps or 30
        names, parent, M, rest = read_glb(path, fps)
    B = find_bones(names)
    missing = [b for b in ("pelvis", "foot_l", "foot_r", "hand_l", "hand_r", "thigh_l", "thigh_r") if b not in B]
    if missing:
        fail(f"could not find these humanoid bones: {', '.join(missing)}. Nodes in file: {', '.join(names[:40])}")
    X, n, R, bad = M[..., :3, 3], len(M) - 1, [], []
    if n < 2:
        fail("the clip is shorter than 2 frames, nothing to measure")
    for k, f in (events or {}).items():
        if not 0 <= f <= n:
            fail(f"{k} is at frame {f}, but the clip runs from 0 to {n} (at {fps} fps)")
    key = [j for k, j in B.items() if k != "root" and not k.startswith(HELPERS)]
    label = {j: k for k, j in B.items()}
    ms = lambda f: f"f{f} ({f * 1000 / fps:.0f} ms)"
    sp = lambda p: np.r_[norm(np.diff(p, axis=0)) * fps * 100, 0]          # cm/s leaving each frame
    flat = lambda v: norm(v * [1, 0, 1])
    R.append(f"length {n} frames at {fps} fps = {n / fps:.2f} s")
    hips = X[:, B["pelvis"]]
    travel = hips[-1] - hips[0]
    fwd = unit(np.cross(rest[B["thigh_l"], :3, 3] - rest[B["thigh_r"], :3, 3], UP))
    square = lambda m: np.swapaxes(unit(np.swapaxes(m, -1, -2)), -1, -2)     # rotation without scale
    D = square(M[..., :3, :3]) @ np.swapaxes(square(rest[:, :3, :3]), -1, -2)                 # how far every joint is turned from the rest pose
    heading = lambda b: np.degrees(np.unwrap(np.arctan2(D[:, B[b]] @ fwd @ np.cross(fwd, UP), D[:, B[b]] @ fwd @ fwd)))      # seen from above, + = to the right
    R.append(f"hips travel {travel @ fwd * 100:.0f} cm forward, {travel @ np.cross(fwd, UP) * 100:.0f} cm right; "
             f"height {hips[:, 1].min() * 100:.0f} to {hips[:, 1].max() * 100:.0f} cm")
    slope = lambda a: np.ptp(np.degrees(np.arcsin(np.clip(unit(X[:, B[f"{a}_r"]] - X[:, B[f"{a}_l"]])[:, 1], -1, 1))))
    seesaw = slope("upperarm") if {"upperarm_l", "upperarm_r"} <= set(B) else None
    treadmill, stands = [], {}
    for s in "lr":
        b = B.get(f"ball_{s}", B[f"foot_{s}"])
        p, floor = X[:, b] * 100, rest[b, 1, 3] * 100
        if p[:, 1].min() - floor < -1.5:
            bad.append(f"THROUGH THE FLOOR  foot_{s} sinks {floor - p[:, 1].min():.0f} cm at f{int(p[:, 1].argmin())}")
        lowest = p[:, 1].min() if abs(p[:, 1].min() - floor) < 6 else floor      # retargeted clips often hover a little
        down = stands[s] = spans((p[:, 1] < lowest + 2) & (abs(np.gradient(p[:, 1])) * fps < 20))   # low and not peeling off
        R.append(f"foot_{s} on the ground: " + (", ".join(f"f{a}-f{z}" for a, z in down) or "never"))
        for a, z in down:
            slide = flat(p[a:z + 1] - p[a])
            if z - a >= 2 and slide.max() > 3:
                v = flat(p[z] - p[a]) / (z - a) * fps
                if loop and flat(travel) < .1 and v > 40:
                    treadmill.append(v)
                else:
                    bad.append(f"FOOT SLIDE  foot_{s} slips {slide.max():.0f} cm while planted, f{a}-f{z}")
        # a planted foot holds the leg: how far do the hips turn away from it, to its outside (+) or across it (-)?
        away = ((heading("pelvis") - heading(f"foot_{s}") + 180) % 360 - 180) * (1 if s == "r" else -1)
        held = np.array([f for a, z in down if z > a for f in range(a, z + 1)], int)
        tight = np.where(away > 0, away + 25, -away)[held]
        if len(held) and tight.max() > 105:
            f = held[tight.argmax()]
            bad.append(f"KNEE TWIST  the hips are turned {abs(away[f]):.0f} deg away from the planted foot_{s} at f{f}, more than a leg can take: let the foot turn on its ball with them (turn in foot_{s}_rot), or lift it")
    if treadmill:
        R.append(f"in-place cycle: planted feet imply a ground speed of {np.mean(treadmill):.0f} cm/s (range {min(treadmill):.0f}-{max(treadmill):.0f}). Move the capsule at that speed or the feet will slide.")
    elif loop and flat(travel) > .1:
        R.append(f"cycle speed {flat(travel) * 100 / (n / fps):.0f} cm/s")
    # who strikes, and with what behind it: hips, then chest, then hand. In a combo, once for every hit
    pair = lambda a, b: (sp(X[:, B[a]]) + sp(X[:, B[b]])) / 2
    spot = {**{b: B[b] for b in ("hand_l", "hand_r", "foot_l", "foot_r")}, **{f"knee_{s}": B[f"calf_{s}"] for s in "lr" if f"calf_{s}" in B}}
    swing = {b: sp(X[:, j] - hips) for b, j in spot.items()}      # measured against the hips, so a lunge is not mistaken for a punch
    aims, landed, lines, likely = [] if loop else windows(events), [], [], []
    for i, (title, a, z) in enumerate(aims or [("", 0, n)]):
        lo, hi = min(aims[i - 1][2] + 1, a) if i else 0, max((z + aims[i + 1][1]) // 2, z) if i + 1 < len(aims) else n
        part, named = slice(lo, hi + 1), f"{title}: " if len(aims) > 1 else ""
        fastest = lambda v: lo + int(v[part].argmax())
        hand, foot = (max((f"{b}_l", f"{b}_r"), key=lambda b: swing[b][part].max()) for b in ("hand", "foot"))
        kick = (aims or swing[foot].max() > 1200) and swing[foot][part].max() > swing[hand][part].max() and (X[part, B[foot], 1] - rest[B[foot], 1, 3]).max() > .3
        knee = "knee" in title and "knee_l" in spot and "knee_r" in spot        # hit_knee_start: only the name can tell a knee strike from a step
        kick = kick and not knee and f"calf_{foot[-1]}" in B
        limb = max(("knee_l", "knee_r"), key=lambda b: X[part, spot[b], 1].max()) if knee else foot if kick else hand
        punch = not loop and not kick and not knee and (aims or swing[hand].max() > 600)      # slower than that is a gesture, not a strike
        seq = {"hips": pair("thigh_l", "thigh_r")}
        if {"upperarm_l", "upperarm_r"} <= set(B):
            seq["chest"] = pair("upperarm_l", "upperarm_r")
        seq[limb] = swing[limb]
        lines.append(named + "peak speed order: " + " -> ".join(f"{k} f{fastest(v)} ({v[fastest(v)]:.0f} cm/s)" for k, v in seq.items()))
        v, hit = seq[limb], fastest(seq[limb])
        top = v[hit]
        quick = not loop and top > 300
        landed.append((limb, hit, quick, punch or kick or knee, punch))
        if quick:
            if not named:
                lines.append(f"fastest {limb[:4]} moment: {ms(hit)}, the likely contact point")
                fast = np.max([swing[b] for b in ("hand_l", "hand_r", "foot_l", "foot_r")], 0)
                likely = [f for f in range(n) if fast[f] == fast[max(0, f - 3):f + 4].max() > top / 2]
                if len(likely) > 1:
                    lines.append(f"something speeds up {len(likely)} times, possible hits: " + ", ".join(ms(f) for f in likely)
                                 + (f". Give the real ones to check (--hits {','.join(map(str, likely))}) and each of them is measured" if events is None else ""))
            end = hit + 1                             # it lands at the end of its fastest frame
            w = slice(max(lo, end - round(.5 * fps)), end + 1)
            went = lambda p: norm(p[w] - p[end]) * 100
            facing = square(M[w, B["pelvis"], :3, :3])
            turn = degrees_of(np.swapaxes(facing, -1, -2) @ facing[-1])
            drive = turn if turn.max() > 20 else went(hips)
            lead = (halfway(went(X[:, spot[limb]] - hips)) - halfway(drive)) * 1000 / fps if drive.max() > 10 else None
            after = slice(end, end + round(.25 * fps) + 1)
            if kick:                                  # its knee comes up first and its hips push at the end, so who leads says nothing here
                fact, soft, weak, over = kicked(X, heading, rest[:, :3, 3], B, fps, foot, end)
                lines.append((named or ("the hit: " if aims else "if this is a kick: ")) + fact)
                if aims and soft:
                    bad.append(f"SOFT HIT  {title if named else 'this'} lands weaker than a motion-captured kick: " + "; ".join(soft))
                if len(weak) > 1:
                    bad.append(f"LEG ONLY  {named}the body is not behind this kick: " + "; ".join(weak))
                if over > 50:
                    bad.append(f"OFF BALANCE  {named}the hips are {over:.0f} cm from the standing foot at the hit (captured kicks: 15-43): bring them over it, or place that foot further under them")
            elif knee:
                lines.append((named or "the hit: ") + f"{limb} {top / 100:.0f} m/s against the hips and {X[lo:hi + 1, spot[limb], 1].max() * 100:.0f} cm up, the hip behind it {sp(X[:, B[f'thigh_{limb[-1]}']])[w].max() / 100:.0f} m/s")
            elif lead is None and norm(hips[after] - hips[end]).max() > .1:
                bad.append(f"ARM LEADS THE BODY  {named}the hips only get going after the {limb[:4]} has landed: power should travel hips -> chest -> hand")
            elif lead is not None and lead < -15:
                bad.append(f"ARM LEADS THE BODY  {named}the {limb[:4]} gets there {-lead:.0f} ms before the hips: power should travel hips -> chest -> hand")
            elif lead is not None and lead < 5:
                bad.append(f"EVERYTHING AT ONCE  {named}hips and hand move as one block: start the hips 1-2 frames earlier, and let both arrive at the hit")
            if punch and {f"upperarm_{hand[-1]}", f"lowerarm_{hand[-1]}"} <= set(B):
                upper, fore = (unit(X[:, B[f"{b}_{hand[-1]}"]] - X[:, B[f"{a}_{hand[-1]}"]]) for a, b in (("upperarm", "lowerarm"), ("lowerarm", "hand")))
                near = slice(max(0, end - round(.1 * fps)), end + round(.17 * fps) + 1)
                bend = np.degrees(np.arccos(np.clip((upper * fore).sum(-1), -1, 1)))
                far = near.start + int(bend[near].argmin())
                bent = bend[far]
                pushing = "lr" if weapon and weapon.get("offhand") and f"upperarm_{'rl'[hand[-1] == 'r']}" in B else hand[-1]      # two hands on one handle: either shoulder can drive the cut
                behind = max(sp(X[:, B[f"upperarm_{q}"]])[w].max() for q in pushing) / 100
                lines.append((named or ("the hit: " if aims else "if this is a strike: ")) + f"{hand} {top / 100:.0f} m/s, the shoulder behind it {behind:.0f} m/s, elbow {bent:.0f} deg from straight"
                             + (f", hips {lead:.0f} ms ahead of the hand" if lead is not None else "") + " (captured strikes: 14-34 m/s, 6-15 m/s, 8-43 deg, 10-60 ms)")
                fast, push, straight, early = HIT_LIMITS[bool(weapon)]
                soft = [text for wrong, text in (
                    (top / 100 < fast, f"the hand reaches only {top / 100:.0f} m/s (aim for {fast + 5} or more: load it further back, and take about 100 ms from there to the hit)"),
                    (behind < push, f"the shoulder behind it only {behind:.1f} m/s (aim for 8 or more: turn the chest and step in on those same frames)"),
                    (bent > straight, f"the arm stays bent {bent:.0f} deg (aim for 10-20 on a straight punch, 20-45 on a hook or a cut: put the hand about {room(*(X[far, B[f'{b}_{hand[-1]}']] for b in ('upperarm', 'lowerarm', 'hand')), 30):.0f} cm further out at f{far})"),
                    (lead is not None and lead > early and turn.max() < 120, f"the hips are {lead or 0:.0f} ms ahead, so the arm hits alone (aim for 20-50: keep them driving until the hit)")) if wrong]
                if aims and soft:
                    bad.append(f"SOFT HIT  {title if named else 'this'} lands weaker than a motion-captured strike: " + "; ".join(soft))
        if punch and "chest" in seq:
            other = "hand_" + "rl"[hand[-1] == "r"]
            w = slice(max(lo, hit - round(.4 * fps)), min(n, hit + round(.13 * fps)) + 1)
            line = X[w, B["upperarm_l"]] - X[w, B["upperarm_r"]]
            reach = lambda p: norm(np.ptp(p[w], axis=0)) * 100
            weak = [text for value, least, text in (
                (np.degrees(np.ptp(np.unwrap(np.arctan2(line[:, 2], line[:, 0])))), 45, "shoulders turn only {:.0f} deg (aim for 100 or more from the load to the hit)"),
                (reach(hips), 14, "hips travel only {:.0f} cm (aim for 15-25 in place, 50-80 with a step)"),
                (reach(X[:, B[other]] - hips), 30, other + " moves only {:.0f} cm (pull it back 50 or more as the other goes out)"),
                (norm((X[hit, B["foot_l"]] - X[hit, B["foot_r"]]) * [1, 0, 1]) * 100, 35, "feet are only {:.0f} cm apart (aim for 70, or 90-110 after a step)")) if value < least for text in [text.format(value)]]
            if len(weak) > 1:
                bad.append(f"ARM ONLY  {named}the body is not behind this strike: " + "; ".join(weak))
    if "root" in B:
        gap, far = flat(hips - X[:, B["root"]]) * 100, 75 if any(hits and not limb.startswith("hand") for limb, _, _, hits, _ in landed) else 40      # captured kicks throw the hips up to 69 cm ahead
        if gap.max() > far:
            bad.append(f"ROOT LEFT BEHIND  hips are {gap.max():.0f} cm from the root bone at f{int(gap.argmax())}: the capsule will not follow. Key the root, or accept an in-place clip.")
        # while the game blends in or out, standing feet slide as far as the root is from where it starts or ends, on average over the blend
        for a, z, end, still, text in ((0, round(.1 * fps), 0, round(.07 * fps), "leaves in the first {} frames, while the game still blends in"),
                                       (n - round(.2 * fps), n, n, n - round(.26 * fps), "still moves in the last {} frames, while the game blends out already")):
            if loop or n < fps / 2 or not all(any(i <= a and z <= j for i, j in stands[s]) for s in "lr"):
                continue
            away = flat(X[a:z + 1, B["root"]] - X[end, B["root"]]) * 100
            slip = (away[1:] + away[:-1]).mean() / 2
            if slip > 1:
                bad.append(f"ROOT DRAGS THE FEET  the root {text.format(z - a)}. Feet that stand there slide {slip:.0f} cm: key the root at its {'last' if end else 'first'} place on f{still} as well")
    R.append((f"shoulder line tips {seesaw:.0f} deg up and down, " if seesaw is not None else "") + f"hip line {slope('thigh'):.0f}" + (" (captured strikes: 16-54 and 6-39)" if any(q[3] for q in landed) else ""))
    R += lines
    if seesaw is not None and seesaw < 6 and any(q[4] for q in landed):
        bad.append(f"LEVEL SHOULDERS  the shoulder line tips only {seesaw:.0f} deg, so the body turns like a turret (captured strikes: 16 or more): let one shoulder drop in the load and the other in the hit, or leave tilt out of chest_rot and it is worked out for you")
    facts, faults, hands = joints(X, D, rest[:, :3, 3], B, fps, [hit for limb, hit, _, hits, _ in landed if hits and limb.startswith("foot")])
    R, bad = R + facts, bad + faults + touching(X, D, rest[:, :3, 3], B, hands, fps, INSIDE["our arm" if names[:len(NAMES)] == NAMES else "arm"], weapon.get("hand", "r") if weapon and weapon.get("offhand") else None)
    if weapon and {f"hand_{s}" for s in hands} >= {"hand_l", "hand_r"}:
        cuts = [(title if len(aims) > 1 else "", min(a, hit), max(z, hit)) for (title, a, z), (limb, hit, quick, _, punch) in zip(aims or [("", n, 0)], landed)
                if quick and punch and (weapon.get("offhand") or limb[-1] == weapon.get("hand", "r"))]
        facts, faults, weapon = armed(X, D, rest[:, :3, 3], B, hands, weapon, fps, cuts, likely + [hit for _, hit, quick, *_ in landed if quick])
        R, bad = R + facts, bad + faults
    else:
        weapon = None
    body = np.stack([sp(X[:, j]) for j in key]).max(0)[:-1]
    still = [(a, z) for a, z in spans(body < 8) if z - a >= 3]
    if still:
        R.append("nearly still: " + ", ".join(f"f{a}-f{z + 1}" + (" (dead frozen, add a moving hold)" if body[a:z + 1].max() < .5 else "") for a, z in still))
    jolts = np.stack([norm(np.diff(X[:, j], 2, axis=0)) for j in key]) * 100
    for limb, _, _, hits, _ in landed:                # a kicking leg whips up and back: captured ones jerk up to 40 cm between two frames
        if hits and not limb.startswith("hand"):
            up = X[1:-1, B[f"foot_{limb[-1]}"], 1] > rest[B[f"foot_{limb[-1]}"], 1, 3] + .05
            jolts[np.ix_([label[j].endswith(f"_{limb[-1]}") and label[j].startswith(("thigh", "calf", "foot", "ball")) for j in key], up)] *= .3
    jolt = jolts.max(0)
    pops = [f for f in np.flatnonzero((jolt > 12) & (jolt > 6 * np.median(jolt) + 1)) if not any(quick and -4 <= (f + 1 - hit) * 30 / fps <= 6 for _, hit, quick, *_ in landed)]      # a fist snaps back at once
    if pops:
        bad.append("POP  sudden change away from the strike: " + ", ".join(f"f{f + 1} {label[key[int(jolts[:, f].argmax())]]} ({jolt[f]:.0f} cm)" for f in pops)
                   + (". Is one of these a hit? Then name them all with --hits" if events is None and landed[0][2] else ""))
    if loop:
        rel = X[:, key] - hips[:, None] * [1, 0, 1]
        seam = norm(rel[-1] - rel[0]) * 100
        R.append(f"loop seam: {seam.max():.1f} cm")
        if seam.max() > 1:
            bad.append(f"LOOP POPS  {label[key[int(seam.argmax())]]} is {seam.max():.0f} cm off between the last and first frame")
    for k, f in (events or {}).items():
        R.append(f"event {k}: {ms(f)}")
    for i, ((title, a, z), (limb, hit, *_)) in enumerate(zip(windows(events), landed)):
        named = f"{title}: " if len(windows(events)) > 1 else ""
        if f"{title}_end" not in events:
            continue
        if (z - a) / fps < .05:
            bad.append(f"HIT WINDOW TOO SHORT  {named}{(z - a) * 1000 / fps:.0f} ms can be skipped on a slow frame; use a range of 50 ms or more")
        if not a - 1 <= hit <= z + 1:
            bad.append(f"HIT WINDOW MISSES THE SWING  {named}{limb} is fastest at f{hit}, window is f{a}-f{z}")
        if not i and events.get("cancel", z) < z:
            bad.append(f"CANCEL BEFORE THE HIT  cancel is f{events['cancel']}, window is f{a}-f{z}: the attack could be cancelled before it lands")
        if events.get("next", z) < z:
            bad.append(f"NEXT BEFORE THE HIT  next is f{events['next']}, window is f{a}-f{z}: a quick click would start the next hit before this one lands. Put it about 5 frames after the hit")
    if aims:                                          # a strike that stops before the body is back on guard looks cut off in a game
        names, _, first, rest0 = home or (names, parent, M, rest)
        B0 = find_bones(names)
        ends = [b for b in ("hand_l", "hand_r", "foot_l", "foot_r", "head") if b in B and b in B0]
        there, now = on_spot(first[0], rest0, B0), on_spot(M[-1], rest, B)
        gone = np.array([norm(now[B[b]] - there[B0[b]]) for b in ends]) * 100
        if gone.max() > FINISHED:
            bad.append(f"ENDS HALFWAY  the clip stops with {ends[int(gone.argmax())]} {gone.max():.0f} cm from where it is on guard, so it looks cut off in a game: "
                       "let it run on until the whole body is back. Fine if the next clip always starts in this very pose")
    return R, bad, (X, M, B, parent, n, fps, weapon, hands)


# ---------- a combo as the game plays it ----------
BLEND = .12                                           # how long a game takes to fade from one attack to the next (seconds)
# How far a hit may start from the pose in which the one before it hands over: hips, feet and head, and a hand. And how far the hand or the foot that has just hit may
# still be from its place on guard (cm)
JUMPS, STILL_OUT = (8, 15), (30, 15)
# The moments of a click, from the event "next" (0) to the end of the clip (1)
CLICKS = (0, "the quickest click"), (.5, "a click half way home"), (1, "a click back on guard")
SEEN = "FOOT SLIDE", "THROUGH", "KNEE", "ELBOW", "BROKEN", "SPINNING", "TIP JUMPS", "HAND OFF"       # the faults that a bad hand-over can put into a good clip
# In between, every limb fades on its own. So the second hand may be this far from the handle, and a foot may sink that deep (cm): hand IK and foot IK in the game close such gaps
FADING, SINKS = 10, 4


def played(clips, clicks, fps):
    """What a player sees: every clip fades in over the one before it, which runs on meanwhile, and the character goes on from where it is. Montages in Unreal
    do that, and only the newest one moves the character.

    clips: what read_glb() says about each of them. clicks: for all but the last, the frame on which the next one starts. A clip that is over stays in its last pose.
    Returns the same for the whole, and the frame on which each clip starts."""
    names, parent, _, rest = clips[0]
    root, inv, deep = find_bones(names).get("root"), np.linalg.inv, [0] * len(names)
    for j in range(len(names)):
        p = parent[j]
        while p >= 0:
            p, deep[j] = parent[p], deep[j] + 1
    order, above = np.argsort(deep, kind="stable"), lambda pose: np.concatenate([pose, np.eye(4)[None]])[parent]      # a bone without a parent hangs in the world
    spot, steps = [], []
    for _, _, M, _ in clips:                          # each clip on the spot where the first one starts, and how its root goes from frame to frame
        went = M[:, root] @ inv(clips[0][2][0, root]) if root is not None else np.tile(np.eye(4), (len(M), 1, 1))
        spot.append(inv(went)[:, None] @ M)
        steps.append(inv(went[:-1]) @ went[1:])

    def mixed(a, b, w):
        """Two poses mixed bone by bone."""
        size = [norm(np.swapaxes(m[:, :3, :3], 1, 2)) for m in (a, b)]
        u, _, v = np.linalg.svd((1 - w) * a[:, :3, :3] / size[0][:, None] + w * b[:, :3, :3] / size[1][:, None])
        out = (1 - w) * a + w * b
        out[:, :3, :3] = u @ v * ((1 - w) * size[0] + w * size[1])[:, None]
        return out

    out, starts, at = [], [], np.eye(4)
    for i, M in enumerate(spot):
        starts.append(len(out))
        for k in range(clicks[i] if i < len(clicks) else len(M)):
            pose, step, w = M[min(k, len(M) - 1)], steps[i][k - 1] if 0 < k < len(M) else np.eye(4), min(1, k / fps / BLEND)
            if i and w < 1:
                before, f = spot[i - 1], clicks[i - 1] + k
                was = before[min(f, len(before) - 1)]
                local, pose = mixed(inv(above(was)) @ was, inv(above(pose)) @ pose, w), pose.copy()
                for j in order:
                    pose[j] = (pose[parent[j]] if parent[j] >= 0 else np.eye(4)) @ local[j]
            at = at @ step
            out.append(at @ pose)
    return (names, parent, np.array(out), rest), starts


def combo(hits, fps):
    """Goes through a combo click by click, the way a game plays it: does each hit take over from the one before it without a jump, however late the click comes?

    hits: for each of them its name, what read_glb() says about it, its events, its weapon and the problems it has by itself. Returns facts and problems."""
    R, bad, ms = [], [], lambda f: f"f{f} ({f * 1000 / fps:.0f} ms)"
    limb = lambda text: next((w for w in text.replace(",", " ").split() if w[:-2] in ("hand", "foot", "arm", "elbow", "knee", "shoulder")), "")
    kind = lambda text: (text.split("  ")[0], limb(text))
    for name, (_, _, M, _), events, *_ in hits:
        lands = [ms(a if a == z else a + 1) for _, a, z in windows(events)]
        R.append(f"{name}: " + ", ".join(([f"lands at {' and '.join(lands)}"] if lands else []) + ([f"the next click takes over from {ms(events['next'])}"] if "next" in events else []) + [f"on guard again at {ms(len(M) - 1)}"]))
    for (one, old, events, *_), (two, new, then, weapon, own) in zip(hits, hits[1:]):
        rest, B, s, n = old[3], find_bones(old[0]), events["next"], len(old[2]) - 1
        ends = [b for b in ("hand_l", "hand_r", "foot_l", "foot_r", "head", "pelvis") if b in B]
        leaves, back, starts = ({b: on_spot(pose, rest, B, "root")[B[b]] * 100 for b in ends} for pose in (old[2][s], old[2][-1], new[2][0]))
        gap = {b: norm(leaves[b] - starts[b]) for b in ends}
        worst = max(ends, key=lambda b: gap[b] / JUMPS[b[:4] == "hand"])
        if gap[worst] > JUMPS[worst[:4] == "hand"]:
            bad.append(f"JUMPS INTO THE NEXT  {two} starts with {worst} {gap[worst]:.0f} cm from where {one} hands over at f{s}: give it \"after\", so that it starts in that pose")
        soon = windows(then)[0][1] if windows(then) else n
        if soon < BLEND * fps - .5:
            bad.append(f"LANDS TOO SOON  {two} hits at {ms(soon)}, while the game is still fading it in ({BLEND * 1000:.0f} ms), so after a late click its wind-up is lost: let it hit on f{int(np.ceil(BLEND * fps))} or later")
        if weapon is None and windows(events):        # does the arm or the leg that has just hit come home first?
            a, z = windows(events)[-1][1:]
            X = old[2][..., :3, 3]
            speed = {b: norm(np.diff(X[:, B[b]] - X[:, B["pelvis"]], axis=0))[max(0, a - 1):z + 1].max() for b in ends[:4]}
            struck = max(speed, key=speed.get)
            out = norm((starts[struck] - starts["pelvis"]) - (back[struck] - back["pelvis"]))
            if out > STILL_OUT[struck[:4] == "foot"]:
                bad.append(f"STILL OUT  {two} starts with {struck} {out:.0f} cm from its place on guard, left over from {one}. When the click comes late, that {'leg' if struck[0] == 'f' else 'arm'} shoots out again for nothing: "
                           f"put \"next\" of {one} a little later, or bring it home sooner")
        known = set(map(kind, own))
        for part, click in CLICKS:                    # the new hit, as it looks when it fades in over the old one
            f = round(s + part * (n - s))
            (_, _, M, _), (_, start) = played([old, new], [f], fps)
            for side in "lr":
                foot = [B[b] for b in (f"foot_{side}", f"ball_{side}") if b in B]
                deep = (rest[foot[-1], 1, 3] - M[:, foot[-1], 1, 3]) * 100
                M[:, foot, 1, 3] += (np.where(deep < SINKS, deep, 0).clip(0) / 100)[:, None]
            for b in measure((*new[:2], M[start:], rest), False, fps, then, weapon and weapon | {"slip": FADING}, hits[0][1])[1]:
                if b.startswith(SEEN) and kind(b) not in known:
                    known.add(kind(b))                # once is enough, a later click mostly shows the same
                    bad.append(f"BETWEEN TWO HITS  {two} after {click} (f{f} of {one}): {b}")
    return R, bad


# ---------- pictures ----------
VIEWS = (("side", -90, 0), ("front 3/4", -35, 8), ("game cam", 180, 18))
H = 230
INK = {"_l": "#2f6fdb", "_r": "#e07b00"}


def painter(data, several=False):
    """several: more than one hit, each with its own hand or foot."""
    X, M, B, parent, n, fps, weapon, hands = data
    inv, links, tip = {j: k for k, j in B.items() if not k.startswith(HELPERS[1:])}, [], None
    for j in inv:                                     # nearest mapped ancestor, so twist and helper bones are skipped
        p = parent[j]
        while p >= 0 and p not in inv:
            p = parent[p]
        if p >= 0 and inv[p] != "root":
            links.append((p, j))
    pts = X[:, list(B.values())].reshape(-1, 3)
    if weapon:
        main, grip, blade, tip = weapon
        pts = np.concatenate([pts, tip])
    pts = np.concatenate([pts, pts * [1, 0, 1]])
    ends = ["hand_r", "hand_l"] + [f"foot_{s}" for s in "rl" if np.ptp(X[:, B[f"foot_{s}"], 1]) > .3]       # a foot only when it kicks
    trails = [tip] if weapon else [X[:, B[b]] for b in ends]
    speed = [norm(np.diff(p - X[:, B["pelvis"]], axis=0)) for p in trails]
    trail = lambda since, f: trails[int(np.argmax([v[since:f].max() if several else v.max() for v in speed]))][since:f + 1]

    def camera(az, el):
        """right, up, and towards the viewer"""
        a, e = np.radians(az), np.radians(el)
        c = np.array([np.sin(a), 0, np.cos(a)])
        return np.stack([np.cross(UP, c), UP * np.cos(e) - c * np.sin(e), c * np.cos(e) + UP * np.sin(e)])

    def view(az, el):
        axes = camera(az, el)[:2]
        q = pts @ axes.T
        lo, hi = q.min(0) - .12, q.max(0) + .2
        k = H / (hi - lo)[1]
        return lambda p: ((p @ axes[0] - lo[0]) * k, H - (p @ axes[1] - lo[1]) * k), int((hi - lo)[0] * k)

    def draw(d, proj, f, x0, y0):
        def o(p):
            x, y = proj(p)
            return float(x) + x0, float(y) + y0
        g = X[f, B["pelvis"]] * [1, 0, 1]
        for v in (LEFT, FWD):
            d.line([o(g - v * .6), o(g + v * .6)], fill="#c9ced6")
        if f:
            d.line([o(p) for p in trail(max(0, f - 8), f)], fill="#e5484d", width=2)
        for a, b in links:
            d.line([o(X[f, a]), o(X[f, b])], fill=INK.get(inv[b][-2:], "#30343b"), width=4)
        for s in hands:
            at = X[f, B[f"hand_{s}"]]
            d.line([o(at), o(at + hands[s][1][f] * .1)], fill=INK["_" + s], width=5)
        if "head" in B:
            x, y = o(X[f, B["head"]] + UP * .08)
            d.ellipse([x - 8, y - 9, x + 8, y + 9], fill="#30343b")
        if weapon:
            d.line([o(grip[f]), o(tip[f])], fill="#7a818c", width=3)

    right, up, viewer = camera(*VIEWS[1][1:])

    def close(d, s, f, x0, y0):
        """One hand, large, from the front 3/4 view. Wrist faults are too small to see in the other pictures."""
        if s not in hands:
            return
        fore, fingers, thumb, palm, level, digits, sides = (v[f] for v in hands[s])
        o = lambda p: (x0 + p @ right * 520, y0 - p @ up * 520)
        line = lambda a, b, fill, width: d.line([o(a), o(b)], fill=fill, width=width)
        skin = lambda side: "#fbe3c0" if side @ viewer > 0 else "#8d7355"      # the palm side is light, the back of the hand dark

        def forearm():                                # the white stripe is its thumb side: it should run towards the thumb
            line(-fore * .12, -fore * .005, INK["_" + s], 13)
            if level @ viewer > -.2:
                line(level * .009 - fore * .115, level * .009 - fore * .02, "white", 2)

        def hand():
            box = [thumb * .03, fingers * .09 + thumb * .04, fingers * .085 - thumb * .044, -thumb * .03]
            d.polygon([o(p) for p in box], outline=INK["_" + s], fill=skin(palm))
            if not len(digits):                       # a file without fingers still gets a thumb, to show how the hand is turned
                line(fingers * .02 + thumb * .03, fingers * .06 + thumb * .065, "#d9b400", 6)

        def bone(a, b, fill):
            line(a, b, INK["_" + s], 8)
            line(a, b, fill, 6)

        parts = [(-fore * .06, forearm), (fingers * .045, hand)]
        if weapon and s == main:                      # a handle lies between the palm and the fingers
            at = grip[f] - X[f, B[f"hand_{s}"]]
            parts.append((at, lambda: line(at - blade[f] * .05, at + blade[f] * .12, "#555c66", 5)))
        for g, (spots, side) in enumerate(zip(digits, sides)):
            parts += [((spots[i] + spots[i + 1]) / 2, lambda a=spots[i], b=spots[i + 1], fill="#d9b400" if g == 0 else skin(side[i]): bone(a, b, fill)) for i in range(3)]
        for _, part in sorted(parts, key=lambda q: q[0] @ viewer):
            part()

    return view, draw, close


def pictures(data, out, frames, labels, events, far=False):
    """far: he goes a long way, so the sheet shows him on the spot and only the .gif shows the way."""
    X, _, B, _, n, fps, weapon, _ = data
    if far:
        away = X[:, B.get("root", B["pelvis"])] * [1, 0, 1]
        spot = X - away[:, None], *data[1:6], weapon and (weapon[0], weapon[1] - away, weapon[2], weapon[3] - away), data[7]
    view, draw, close = painter(spot if far else data, far)
    vs = [(name, *view(az, el)) for name, az, el in VIEWS]
    cw, small = max(150, max(w for _, _, w in vs)), H // 2
    sheet = Image.new("RGB", (70 + cw * len(frames), 34 + H * 3 + small * 2), "white")
    d = ImageDraw.Draw(sheet)
    for r, (name, proj, w) in enumerate(vs):
        d.text((4, 34 + H * r + H // 2), name, fill="#666")
        for c, f in enumerate(frames):
            draw(d, proj, f, 70 + cw * c + (cw - w) // 2, 34 + H * r)
    for r, (s, name) in enumerate((("r", "right hand"), ("l", "left hand"))):
        y = 34 + H * 3 + small * r + small // 2
        d.text((4, y), name, fill="#666")
        for c, f in enumerate(frames):
            close(d, s, f, 70 + cw * c + cw // 2, y)
    for c, f in enumerate(frames):
        d.text((74 + cw * c, 4), f"f{f}  {f * 1000 / fps:.0f} ms\n{labels.get(f, '')}", fill="black")
    sheet.save(f"{out}_sheet.png")
    if far:
        view, draw, close = painter(data, far)
        vs = [(name, *view(az, el)) for name, az, el in VIEWS]
    ims = []
    for f in range(n + 1):
        im = Image.new("RGB", (sum(max(w, 150) for _, _, w in vs) + 150, H + 22), "white")
        d, x = ImageDraw.Draw(im), 0
        for name, proj, w in vs:
            draw(d, proj, f, x, 22)
            x += max(w, 150)
        for r, s in enumerate("rl"):
            close(d, s, f, x + 75, 22 + small * r + small // 2)
        tag = "  ".join(k for k, v in events.items() if 0 <= f - v < 3)
        d.text((4, 4), f"f{f}/{n}  {f * 1000 / fps:.0f} ms   {tag}", fill="#c01820" if tag else "black")
        ims.append(im)
    # GIF timing has 10 ms steps, so spread the rounding instead of playing every frame too fast
    edges = np.round(np.arange(n + 2) * 100 / fps).astype(int)
    ims[0].save(f"{out}.gif", save_all=True, append_images=ims[1:], duration=(np.diff(edges) * 10).tolist(), loop=0)


def report(R, bad, notes, *out):
    print("\n".join(["MEASURED"] + [f"  {r}" for r in R] + ["", "PROBLEMS" if bad or notes else "PROBLEMS  none found by measurement"]
                    + [f"  {b}" for b in notes + bad] + [""] + [f"PREVIEW  {o}.gif  {o}_sheet.png" for o in out]))


def told(names, R, bad, out):
    print("\n=== the combo: " + " -> ".join(names))
    report(R, bad, [], *out)


def build(path, outdir, stepped=False, known=None):
    clip, chans, W, P, notes = solved(path, {} if known is None else known)
    if stepped:
        W, P, notes = solve(clip, chans, stepped)
    Path(outdir).mkdir(parents=True, exist_ok=True)
    out = str(Path(outdir) / (clip["name"] + ("_blocking" if stepped else "")))
    write_glb(out + ".glb", clip, W, P)
    ev = clip.get("events", {})
    R, bad, data = measure(out + ".glb", clip.get("loop", False), clip.get("fps", 30), ev, clip.get("weapon"), clip.get("first"))
    if stepped:                                       # held poses jump by design, so only pose faults mean anything here
        bad, notes = ([b for b in x if not b.startswith(("POP", "FOOT SLIDE", "ARM LEADS", "EVERYTHING", "SOFT HIT", "HIT WINDOW MISSES", "SPINNING", "ELBOW FLIPS", "KNEE JUMPS", "FLAT BLADE", "TIP JUMPS", "ROBOT STOPS", "OVER-TWIST", "ROOT "))] for x in (bad, notes))
    pictures(data, out, sorted({k["frame"] for k in clip["keys"]}), {k["frame"]: k.get("name", "") for k in clip["keys"]}, ev)
    return R, bad, notes, out


def follow(path, known):
    """The hits of the combo that ends with this clip, for chain()."""
    hits, path, rates = [], Path(path).resolve(), set()
    while path:
        clip, _, W, P, _ = known[path]
        hits.insert(0, (clip["name"], in_memory(W, P), clip.get("events", {}), clip.get("weapon")))
        rates.add(clip.get("fps", 30))
        path = clip.get("follows")
    if len(rates) > 1:
        fail("all hits of a combo need the same fps")
    return hits, *rates


def chain(hits, fps, outdir):
    """Plays a combo with quick and with late clicks. hits: for each of them its name, what read_glb() says about it, its events and its weapon.
    Returns their names, facts and problems, and where the previews are."""
    hits = [(name, M, events, weapon, measure(M, False, fps, events, weapon, hits[0][1])[1]) for name, M, events, weapon in hits]
    names = [hit[0] for hit in hits]
    shared = "".join(takewhile(lambda c: c, (a if len(set(cs)) == 1 else "" for cs in zip(*names) for a in cs[0]))).rstrip("_- 0123456789")
    title, R, bad, out = shared or f"{names[0]}_to_{names[-1]}", *combo(hits, fps), []
    Path(outdir).mkdir(parents=True, exist_ok=True)
    for tag, late in (("quick_clicks", 0), ("late_clicks", 1)):
        nexts = [len(M) - 1 + round(.2 * fps) if late else events["next"] for _, (_, _, M, _), events, *_ in hits[:-1]]
        film, starts = played([hit[1] for hit in hits], nexts, fps)
        lands = [(start + a + (z > a), name) for start, (name, _, events, *_) in zip(starts, hits) for _, a, z in windows(events)]
        clicks = {f + k: f"{k * 1000 / fps:.0f} ms after the click" if k else "click" for f in starts[1:] for k in ((round(fps / 15), round(fps / 7.5)) if late else (0,))}
        labels = clicks | dict(lands[late:]) | {len(film[2]) - 1: "on guard"}
        out.append(str(Path(outdir) / f"{title}_{tag}"))
        pictures(measure(film, False, fps, None, hits[0][3])[2], out[-1], sorted(labels), labels, {f"click {i}": f for i, f in enumerate(starts, 1)}, True)
        if not late and len(lands) > 1:
            R.append(f"clicked as fast as it goes it lands at {', '.join(f'f{f}' for f, _ in lands)}: every {np.mean(np.diff([f for f, _ in lands])) * 1000 / fps:.0f} ms")
    return names, R, bad, out


def kimodo_bvh(path, data):
    """Test helper: write a measured clip the way Kimodo does (still Root, travel on Hips, its joint names, no End Sites)."""
    X, M, B, parent, n, fps, *_ = data
    theirs = {"root": "Root", "pelvis": "Hips", "spine_01": "Spine1", "spine_02": "Spine2", "spine_03": "Chest", "neck_01": "Neck1", "head": "Head"}
    for s, side in (("l", "Left"), ("r", "Right")):
        theirs |= {f"{a}_{s}": side + b for a, b in (("clavicle", "Shoulder"), ("upperarm", "Arm"), ("lowerarm", "ForeArm"), ("hand", "Hand"),
                                                    ("thigh", "Leg"), ("calf", "Shin"), ("foot", "Foot"), ("ball", "ToeBase"))}
    out, rows = ["HIERARCHY"], [[] for _ in range(n + 1)]

    def joint(j):
        p = PARENT[j]
        off = (REST[j] - REST[p]) * 100 if p >= 0 else REST[j]
        chans = "6 Xposition Yposition Zposition" if j < 2 else "3"
        out.extend([("JOINT " if p >= 0 else "ROOT ") + theirs[NAMES[j]], "{", "OFFSET " + " ".join(map(str, off)), f"CHANNELS {chans} Zrotation Yrotation Xrotation"])
        for f, row in enumerate(rows):
            r = np.eye(3) if j == 0 else M[f, j, :3, :3] if j == 1 else M[f, p, :3, :3].T @ M[f, j, :3, :3]
            row.extend([] if j > 1 else X[f, j] * 100 * j)
            row.extend(np.degrees([np.arctan2(r[1, 0], r[0, 0]), -np.arcsin(np.clip(r[2, 0], -1, 1)), np.arctan2(r[2, 1], r[2, 2])]))
        for c in (c for c, q in enumerate(PARENT) if q == j and NAMES[c] in theirs):
            joint(c)
        out.append("}")

    joint(0)
    out.extend(["MOTION", f"Frames: {n + 1}", f"Frame Time: {1 / fps}"] + [" ".join(map(str, r)) for r in rows])
    Path(path).write_text("\n".join(out))


def hits_from(text):
    """9,24-27 as the events of a clip: the first hit on frame 9, the second somewhere in frames 24 to 27."""
    try:
        spots = sorted([int(f) for f in spot.split("-")] for spot in text.split(","))
        fine = all(len(spot) < 3 and spot[0] <= spot[-1] for spot in spots)
    except ValueError:
        fine = False
    if not fine:
        raise argparse.ArgumentTypeError(f"'{text}' is not a list of frames. Use 9,24,41 or 8-11,23-26")
    names = [f"hit{i}" if len(spots) > 1 else "hit" for i in range(1, len(spots) + 1)]
    return {f"{name}_{end}": f for name, spot in zip(names, spots) for end, f in zip(("start", "end"), spot)}


def weapon_from(text):
    """r:110:both as the weapon of a clip."""
    hand, length, *both = *text.split(":"), ""
    try:
        fine = hand in ("l", "r") and 0 < float(length) < 1000 and both in ([""], ["both", ""])
    except ValueError:
        fine = False
    if not fine:
        raise argparse.ArgumentTypeError(f"'{text}' is not a weapon. Use hand:length in cm, such as r:90, or r:110:both for a two-handed grip")
    return {"hand": hand, "length": float(length), "offhand": len(both) > 1}


def joint_tests(run, tmp):
    """The arms: controls do what they say, joints stay human, and every joint fault is noticed when it is put in by hand."""
    faults = ("BROKEN WRIST", "SPINNING HAND", "WELDED WRIST", "LOCKED SHOULDER", "ELBOW FLIPS")
    apart = lambda a, b: np.degrees(np.arccos(np.clip((a * b).sum(-1), -1, 1)))
    load = lambda out: measure(out + ".glb")[2]
    both = lambda f, p, **more: {"frame": f, "pose": {"hand_l": p, "hand_r": [p[0], -p[1], p[2]]} | more}
    plain = {"weapon": {}, "events": {}, "length": 20}

    # every example is clean, because people and Claude copy them
    for path in sorted((Path(__file__).resolve().parents[1] / "references" / "examples").glob("*.json")):
        _, bad, notes, _ = build(path, tmp)
        assert not bad and not notes, (path.name, bad, notes)

    # left and right are mirror images, and the frame rate changes nothing
    shove = [both(0, [20, -14, -14], hips=[0, 0, 88]), both(8, [50, -8, 0], hips=[16, 0, 84]), both(20, [20, -14, -14], hips=[0, 0, 88])]
    X, _, B, *_ = load(run("shove", keys=shove, **plain)[3])
    for b in ("upperarm", "lowerarm", "hand"):
        assert np.abs(X[:, B[f"{b}_l"]] * [-1, 1, 1] - X[:, B[f"{b}_r"]]).max() < .01, f"left and right {b} are not mirror images"
    fast = [k | {"frame": k["frame"] * 2} for k in shove]
    X2 = measure(run("shove60", keys=fast, **plain | {"length": 40, "fps": 60})[3] + ".glb", fps=60)[2][0]
    assert norm(X2[::2] - X).max() < .03, f"60 fps moves differently from 30: {norm(X2[::2] - X).max() * 100:.1f} cm"

    # palms and wrists go where they are told
    _, bad, _, out = run("palms", keys=[both(0, [38, -14, -14], palm_l="down", palm_r="down"), both(10, [38, -14, -14], palm_l="up", palm_r="up"),
                                        both(20, [38, -14, -14], palm_l="in", palm_r=[0, -1, 0])], **plain)
    for s, k in (("l", -1), ("r", 1)):
        palm = load(out)[7][s][3]
        for f, way in ((0, -UP), (10, UP), (20, k * LEFT)):
            assert apart(palm[f], way) < 30, f"palm_{s} is {apart(palm[f], way):.0f} deg off at frame {f}"
    assert not any(b.startswith(faults[:2]) for b in bad), bad
    flex = lambda deg: run("wrist", keys=[both(0, [45, -16, 5], wrist_l={"bend": deg}, wrist_r={"bend": deg})], **plain)[0]
    ends = [[float(line.split(": ")[1].split("..")[0]) for line in flex(deg) if line.startswith("wrist_")] for deg in (30, -30, -300)]
    assert np.allclose(np.subtract(ends[0], ends[1]), 60, atol=2) and np.allclose(ends[2], -TO_BACK, atol=2), ends

    # the same pose gives the same arm, whatever comes before or after, so clips can be joined
    guard = {"hand_r": [30, 6, -26], "blade_r": [.55, -.1, .8]}
    sword = plain | {"weapon": {"hand": "r", "length": 90}}
    swing = [{"frame": f, "pose": p} for f, p in ((0, guard), (6, {"hand_r": [6, 26, 30], "blade_r": [-.8, .3, .5]}), (10, {"hand_r": [46, 0, -16], "blade_r": [1, -.1, .2]}), (20, guard))]
    M = load(run("swing", keys=swing, **sword)[3])[1]
    turn = M[0, B["hand_r"], :3, :3].T @ M[-1, B["hand_r"], :3, :3]
    assert np.degrees(np.arccos((np.trace(turn) - 1) / 2)) < 12, "a clip that ends on its first pose must end with the same hand"

    # an elbow is automatic until its first key and again after a null. A hand nobody placed hangs from its shoulder, however far the chest turns
    elbows = lambda keys: load(run("elbows", keys=[{"frame": f, "pose": {"hand_r": [40, 10, 0], "chest_rot": {"turn": 50}} | p} for f, p in keys], **plain | {"length": 40})[3])
    (X, _, B, *_), (X2, *_) = elbows([(0, {}), (40, {})]), elbows([(0, {}), (20, {"elbow_r": [0, 1, .3]}), (26, {"elbow_r": None}), (40, {})])
    shift = norm(X2[:, B["lowerarm_r"]] - X[:, B["lowerarm_r"]]) * 100
    assert shift[20] > 5 and max(shift[0], shift[40]) < 1, f"elbow_r moved {shift[[0, 20, 40]]} cm at frames 0, 20 and 40"
    assert not run("elbows", keys=[{"frame": 0, "pose": {"hand_r": [40, 10, 0], "chest_rot": {"turn": 50, "tilt": 15}}}], **plain)[2]

    # a palm that faces along its own forearm is reported
    hook = {"chest_rot": {"turn": 50}, "hand_l": [48, 2, 8], "elbow_l": [-.3, -1, .1]}
    for way, told in (("back", True), ("in", False)):
        notes = run("hook", keys=[{"frame": 0, "pose": hook | {"palm_l": way}}], hands="fist", **plain)[2]
        assert any("PALM OUT OF REACH" in x for x in notes) == told, (way, notes)

    # a hand that comes too close to its shoulder is reported, and stays the right way round
    _, bad, notes, _ = run("near", keys=[{"frame": f, "pose": {"hand_r": p}} for f, p in ((0, [40, 10, 0]), (10, [7, 18, 3]), (20, [40, 10, 0]))], **plain)
    assert any("TOO CLOSE" in x for x in notes) and not any("OVER-TURNED" in b for b in bad), (notes, bad)

    # a blade nobody could hold that way is reported, and the wrist stays whole
    wild = [{"frame": f, "pose": {"hand_r": [40, 10, 0], "blade_r": b}} for f, b in ((0, [1, 0, 1]), (6, [-1, 1, 0]), (12, [0, 0, -1]), (20, [1, 0, 1]))]
    _, bad, notes, _ = run("wild", keys=wild, **sword)
    assert any("BLADE OUT OF REACH" in x for x in notes) and not any("BROKEN" in b for b in bad), (notes, bad)

    # a loop closes, also when the hand goes all the way round
    wheel = [{"frame": 5 * i, "pose": {"hand_r": [30 * np.cos(a), 30, 5 + 30 * np.sin(a)]}} for i, a in enumerate(np.linspace(0, 2 * np.pi, 9))]
    _, bad, _, out = run("wheel", keys=wheel, **plain | {"length": 40, "loop": True})
    X = load(out)[0]
    step = norm(np.diff(np.concatenate([X[:-1], X[:2]]), axis=0)).max(1)
    assert not any(b.startswith(("LOOP POPS", "ELBOW")) for b in bad) and step[-2:].max() < 1.5 * step[:-2].max(), (bad, step)

    # what cannot be done is refused, not ignored
    for pose, more in (({"palm_r": "sideways"}, {}), ({"palm_r": [0, 0, 0]}, {}), ({"hand_r": None}, {}), ({"wrist_r": {"twist": 5}}, {}),
                       ({"wrist_r": {"bend": 5}, "blade_r": [1, 0, 0]}, {}), ({"fingers_r": "hook"}, {}), ({"fingers_r": 1.5}, {}), ({}, {"hands": "hook"}), ({}, {"life": "busy"})):
        try:
            run("refused", keys=[{"frame": 0, "pose": pose}], **plain | more)
            raise AssertionError(f"{pose} {more} must be refused")
        except SystemExit:
            pass

    # each check fires when its fault is put into the good punch (which passed above)
    X, M, B, _, n, fps, _, hands = load(str(tmp / "cross_punch"))
    D, u, l, h = M[..., :3, :3], B["upperarm_r"], B["lowerarm_r"], B["hand_r"]

    def bend(x, d): d[5:9, h] = d[5:9, h] @ rot(np.array([[0, 100., 0]]))[0]
    def spin(x, d): d[6:, h] = d[6:, h] @ rot(np.array([[100., 0, 0]]))[0]
    def weld(x, d): d[:, h] = basis(hands["r"][0], unit(x[:, u] - x[:, l])) @ basis(-LEFT, FWD).T
    def lock(x, d): d[:, B["clavicle_r"]] = d[:, B["chest"]]

    def flip(x, d):
        line = unit(x[3:, h] - x[3:, u])
        x[3:, l] = 2 * (x[3:, u] + ((x[3:, l] - x[3:, u]) * line).sum(-1, keepdims=True) * line) - x[3:, l]
    for name, fault in zip(faults, (bend, spin, weld, lock, flip)):
        x, d = X.copy(), D.copy()
        fault(x, d)
        assert name in " ".join(joints(x, d, REST, B, fps)[1]), f"{name} was put in but not noticed"

    # a hand may turn as far as a forearm goes, palm down (more than 0) or up. On an almost straight arm nobody can tell
    fore, inside, line = hands["r"][0], across(X[:, u] - X[:, l], hands["r"][0]), X[:, h] - X[:, u]
    straight = X.copy()
    straight[:, l] = X[:, u] + .52 * line - .01 * across(X[:, l] - X[:, u], line)
    for x, deg, told in ((X, 95, False), (X, 105, True), (X, -135, False), (X, -145, True), (straight, 0, False)):
        d, way = D.copy(), np.radians(-deg)
        d[:, h] = basis(fore, np.cos(way) * inside + np.sin(way) * np.cross(fore, inside)) @ basis(-LEFT, FWD).T
        assert any("OVER-TURNED HAND" in b for b in joints(x, d, REST, B, fps)[1]) == told, f"a hand turned {deg} deg"
    march = [both(f, [20 + 25 * u, -20, -20 + 30 * u], hips=[10 * u, 0, 92 - 14 * u], chest_rot={"turn": 40 * u, "lean": 20 * u}) for f, u in ((0, 0), (7, 1), (14, 0), (21, 1), (28, 0))]
    assert any("ROBOT STOPS" in b for b in run("march", keys=march, **plain | {"length": 28})[1]), "a body that stops all at once must be flagged"
    wing = {"chest_rot": {"turn": 58}, "hand_l": [16, -30, -14], "palm_l": "in"}
    for hand, told in (([16, -30, -14], True), ([-8, -50, -28], False)):
        bad = run("wing", keys=[{"frame": 0, "pose": wing | {"hand_l": hand}}], **plain)[1]
        assert any("ELBOW STICKS OUT" in b for b in bad) == told, (hand, bad)


def hit_tests(run, tmp):
    """Strikes: the arm speeds up into the hit, and a hit that is weaker, later or less backed by the body than a real one is noticed."""
    punch = json.loads((Path(__file__).resolve().parents[1] / "references" / "examples" / "cross_punch.json").read_text())
    names = lambda bad: {b.split("  ")[0] for b in bad}
    X, _, B, *_ = measure(str(tmp / "cross_punch.glb"))[2]
    gap = norm(X[:, B["hand_r"]] - X[:, B["upperarm_r"]]) * 100
    opens = np.diff(gap[6:9])
    assert opens[1] > 1.3 * opens[0] > 0 and gap[8] > 53, f"the arm must open faster and faster, almost to straight: {gap[5:11].round(1)}"

    # a hand a little too far away gives a straight arm. Much too far is a mistake
    def moved(cm):
        keys = json.loads(json.dumps(punch["keys"]))
        for k in keys:
            if k.get("name") in ("hit", "drives through"):
                k["pose"]["hand_r"][0] += cm
        return run("far", keys=keys, length=punch["length"], weapon={})[2]
    assert not moved(0) and any("OUT OF REACH  hand_r" in x for x in moved(8)), (moved(0), moved(8))

    # the same punch, slower: soft. Without a hit_start nobody called it an attack, so nobody complains
    slow = [k | {"frame": k["frame"] + 6 * (k["frame"] > 5) - 2 * (k["frame"] == 7)} for k in punch["keys"]]
    late = {"keys": slow, "length": punch["length"] + 6, "weapon": {}}
    assert "SOFT HIT" in names(run("slow", events={"hit_start": 13, "hit_end": 16}, **late)[1]), "a slow punch must be flagged"
    assert "SOFT HIT" not in names(run("slow", events={}, **late)[1])

    # who arrives first
    def order(hips, hand):
        keys = [{"frame": f, "ease": "accelerate", "pose": {"hips": [40 * u, 0, 84], "hips_rot": {"turn": 40 - 60 * u}, "chest_rot": {"turn": 70 - 100 * u}}} for f, u in zip(hips, (0, 1))]
        keys += [{"frame": f, "ease": "accelerate", "pose": {"hand_r": p}} for f, p in zip(hand, ([-20, 30, 0], [68, 10, 4]))]
        return names(run("order", keys=[{"frame": 0, "pose": {"foot_l": [50, -15, 0], "foot_r": [-30, 20, 0], "foot_r_rot": {"lean": 40}}}] + keys, weapon={}, events={}, length=24)[1])
    for hips, told in (((10, 16), {"ARM LEADS THE BODY"}), ((9, 14), {"ARM LEADS THE BODY"}), ((7, 11), {"EVERYTHING AT ONCE"}), ((5, 10), set())):
        found = order(hips, (6, 10) if told else (7, 10)) & {"ARM LEADS THE BODY", "EVERYTHING AT ONCE"}
        assert found == told, (hips, found)

    # a clip with several hits is measured hit by hit, and only the one that is weak is called weak
    flurry = json.loads((Path(__file__).resolve().parents[1] / "references" / "examples" / "flurry_fists.json").read_text())
    def several(change=lambda keys: None, **moved):
        keys = json.loads(json.dumps(flurry["keys"]))
        change({k["frame"]: k["pose"] for k in keys})
        return run("several", keys=keys, length=flurry["length"], weapon={}, life="ready", events=flurry["events"] | moved)[:2]
    R, bad = several()
    assert not bad and [r.split(" ")[1] for r in R if r.startswith("hit") and "m/s" in r and "order" not in r] == ["hand_l", "hand_r", "hand_l", "foot_r"], (R, bad)
    found = several(lambda pose: (pose[13].update(hand_r=[38, 14, 0]), pose[15].update(hand_r=[38, 14, 0])))[1]
    assert [b[:14] for b in found if b.startswith("SOFT")] == ["SOFT HIT  hit2"], found
    found = several(hit3_start=25, hit3_end=28)[1]
    assert [b[:35] for b in found if b.startswith("HIT")] == ["HIT WINDOW MISSES THE SWING  hit3: "], found


def weapon_tests(run, tmp):
    """Weapons, and arms against the body: the edge leads the cut, nothing goes through the body, and every fault is noticed when it is put in by hand."""
    folder = Path(__file__).resolve().parents[1] / "references" / "examples"
    names, plain = lambda bad: {b.split("  ")[0] for b in bad}, {"weapon": {}, "events": {}, "length": 20}
    edges = lambda R: [int(r.split(", edge ")[1].split(" ")[0]) for r in R if ", edge " in r]

    def made(source, poses={}, **more):
        """An example (all of them are clean, see joint_tests) with some of its poses changed, by frame."""
        clip = json.loads((folder / f"{source}.json").read_text()) | {"name": "armed"} | more
        for k in clip["keys"]:
            k["pose"] |= poses.get(k["frame"], {})
        (tmp / "armed.json").write_text(json.dumps(clip))
        return build(tmp / "armed.json", tmp)

    # a cut that would land on the flat side is turned onto its edge. A club has none: it stays as it is, and nobody complains
    flat = {8: ([4, -34, 6], [-.6, -.5, .6]), 10: ([24, -36, 6], [-.1, -.8, .6]), 11: ([52, 20, -4], [.85, -.2, .4]), 12: ([40, 46, -4], [.75, .6, .25]), 14: ([4, 56, -4], [.1, .95, .3])}
    flat = {f: {"hand_r": hand, "blade_r": blade} for f, (hand, blade) in flat.items()}
    (sword, bad, notes, _), club = made("backhand", flat), made("backhand", flat, weapon={"hand": "r", "length": 85, "edge": False})
    assert edges(sword)[0] < 25 and not bad and not notes, (edges(sword), bad, notes)
    assert edges(club[0])[0] > 40 and not club[1] and not club[2], (edges(club[0]), club[1:3])

    # the second arm of a two-handed grip finds its way round the belly, and the same pose still gives the same arm
    low = {"hand_r": [30, 6, -26], "blade_r": [.55, -.1, .8]}
    _, bad, notes, out = made("greatsword_heavy", {0: low, 44: low})
    X, _, B, *_ = measure(out + ".glb")[2]
    elbow = X[:, B["lowerarm_l"]] - X[:, B["upperarm_l"]]
    assert not bad and not notes and norm(elbow[0] - elbow[-1]) < .01, (bad, notes, elbow[[0, -1]])

    # an arm may rest on the body, but not go through it
    for hand, told in (([22, 2, -30], False), ([4, 0, -30], True)):
        bad = run("belly", keys=[{"frame": 0, "pose": {"hand_l": hand}}], **plain)[1]
        assert ("THROUGH THE BODY" in names(bad)) == told, (hand, bad)

    # two arms do not go through each other. On one handle they make room, the leading one as well
    for left, right, told in (([30, -14, -8], [30, 14, -6], False), ([30, 14, -8], [30, -10, -6], True)):
        bad = run("arms", keys=[{"frame": 0, "pose": {"hand_l": left, "hand_r": right}}], **plain)[1]
        assert ("THROUGH THE BODY" in names(bad)) == told, (left, right, bad)
    for hand, blade in (([28, -12, -34], [0, -1, .1]), ([28, -12, -34], [-.2, -1, .2])):
        bad = run("crossed", keys=[{"frame": 0, "pose": {"hand_r": hand, "blade_r": blade}}], **plain | {"weapon": {"hand": "r", "length": 80, "offhand": 17}})[1]
        assert "THROUGH THE BODY" not in names(bad), (hand, blade, bad)

    # an arm gives way only as far as the rest can take it: all the way round, the first sword would point 18 deg off, and the second elbow would jump.
    # Nothing helps the third, so its arm stays in. Going round would turn the blade another 50 deg away and onto its flat side
    for more, path, told in (({}, (([31, 2, -12], [.8, .3, -.4]), ([15, 4, -28], [.8, .1, -.5]), ([20, -2, -11], [1, 0, 0])), set()),
                             ({"offhand": 17}, (([33, 8, -3], [0, -1, -.3]), ([46, -7, 7], [.3, -.9, .4]), ([34, -23, 4], [-.1, -1, -.2])), set()),
                             ({"offhand": 17}, (([29, 21, -11], [-.2, .5, -.8]), ([15, 26, -16], [.4, .4, -.8]), ([11, 14, -28], [.4, .3, -.9])), {"BLADE OUT OF REACH", "THROUGH THE BODY"})):
        keys = [{"frame": 6 * i, "pose": {"hand_r": hand, "blade_r": blade}} for i, (hand, blade) in enumerate(path)]
        _, bad, notes, _ = run("gentle", keys=keys, **plain | {"length": 12, "life": "none", "weapon": {"hand": "r", "length": 80} | more})
        assert names(bad + notes) == told, (path, bad, notes)

    # and even around such a move, the first and the last pose have the arms that they have on their own
    ends, ready = [], ([35, 0, -15], [.9, -.2, -.4])
    for poses in ([ready], [ready, *path, ready]):
        keys = [{"frame": 8 * i, "pose": {"hand_r": hand, "blade_r": blade}} for i, (hand, blade) in enumerate(poses)]
        X, _, B, *_ = measure(run("ends", keys=keys, **plain | {"length": 32, "life": "none", "weapon": {"hand": "r", "length": 80, "offhand": 17}})[3] + ".glb")[2]
        ends.append(X[[0, -1]][:, [B["lowerarm_l"], B["lowerarm_r"]]])
    assert np.abs(ends[0] - ends[1]).max() < .01, ends

    # a tip that dips into the floor is noticed
    for up, told in ((-.3, set()), (-3, {"THROUGH THE FLOOR"})):
        bad = run("deep", keys=[{"frame": 0, "pose": {"hand_r": [30, 24, -36], "blade_r": [1, 0, up]}}], **plain | {"weapon": {"hand": "r", "length": 120}})[1]
        assert names(bad) == told, (up, bad)

    # each check fires when its fault is put into a good clip, and only that one
    def broken(path, change):
        clip, keys = read_clip(path)
        W, P, _ = solve(clip, keys)
        change({b: W[:, i] for i, b in enumerate(NAMES)})
        write_glb(tmp / "broken.glb", clip, W, P)
        return names(measure(tmp / "broken.glb", events=clip["events"], weapon=clip["weapon"])[1])

    def twist(axis, deg, a=0, z=None):
        """Turn the weapon in its hand, from frame a up to z."""
        def change(W): W["weapon_r"][a:z] = W["weapon_r"][a:z] @ about(axis, np.array([deg]))[0]
        return change

    def slip(W): W["lowerarm_l"][22:28] = about(LEFT, np.array([15.]))[0] @ W["lowerarm_l"][22:28]      # and the hand goes along with its forearm
    slash, heavy, still = folder / "slash.json", folder / "greatsword_heavy.json", tmp / "still.json"
    run("still", keys=[{"frame": 0, "pose": {"hand_r": [34, 4, -26], "blade_r": [1, 0, 0]}}], **plain | {"weapon": {"hand": "r", "length": 90}})
    for path, change, told in ((slash, twist(FWD, 15.), set()), (slash, twist(FWD, 90.), {"FLAT BLADE"}), (slash, twist(UP, 25., 20, 21), {"TIP JUMPS"}), (heavy, slip, {"HAND OFF THE HANDLE"}),
                               (still, twist(UP, 0.), set()), (still, twist(UP, 180.), {"THROUGH THE BODY"})):
        found = broken(path, change)
        assert found == told, (path.stem, told, found)

    # several cuts in one clip from elsewhere are measured hit by hit once somebody says where they hit, also without a bone for the weapon
    build(folder / "flurry_katana.json", tmp)
    file, say, hold = tmp / "flurry_katana.glb", hits_from("46,10,28-31,19"), weapon_from("r:78:both")
    assert say == {"hit1_start": 10, "hit2_start": 19, "hit3_start": 28, "hit3_end": 31, "hit4_start": 46} and hold == {"hand": "r", "length": 78, "offhand": True}, (say, hold)
    R, _, data = measure(file)
    assert any("--hits 9,18,28,45" in r for r in R), R
    R, bad, _ = measure(file, events=say, weapon=hold)
    kimodo_bvh(tmp / "bare.bvh", data)
    bare = measure(tmp / "bare.bvh", events=say, weapon=hold)[0]
    assert not bad and len(edges(R)) == 4 and max(edges(R)) < 20 and np.abs(np.subtract(edges(R), edges(bare))).max() < 12, (bad, edges(R), edges(bare))
    for parse, wrong in ((hits_from, ("9,", "9-8", "1-2-3", "a")), (weapon_from, ("r", "x:90", "r:0", "r:90:two"))):
        for text in wrong:
            try:
                parse(text)
                raise AssertionError(f"{text} must be refused")
            except argparse.ArgumentTypeError:
                pass

    # the same clip as a .gltf, with its numbers in a file beside it or inside
    raw = file.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    head, data = json.loads(raw[20:20 + size]), raw[28 + size:]
    for uri in ("its numbers.bin", "data:application/octet-stream;base64," + base64.b64encode(data).decode()):
        (tmp / "its numbers.bin").write_bytes(data)
        head["buffers"][0]["uri"] = uri.replace(" ", "%20")
        (tmp / "text.gltf").write_text(json.dumps(head))
        assert measure(tmp / "text.gltf", events=say, weapon=hold)[0] == R, uri[:40]


def kick_tests(run, tmp):
    """Kicks: the leg folds and opens, the ankle does as it is told, and a kick that leaves the rest of the body out is noticed."""
    folder = Path(__file__).resolve().parents[1] / "references" / "examples"
    names = lambda bad: {b.split("  ")[0] for b in bad}

    def kick(name, change=lambda keys: None, **more):
        """An example (all of them are clean, see joint_tests) with something changed. Its poses go by their names."""
        c = json.loads((folder / f"{name}.json").read_text())
        change({k.get("name", k["frame"]): k["pose"] for k in c["keys"][:-1]})
        return run("kick", **{"weapon": {}, "life": "ready"} | {k: c[k] for k in ("keys", "length", "events")} | more)

    # a foot that is only lifted: the leg stays bent, the body stands still and the sole stays flat to the floor
    lift = [{"frame": f, "ease": e, "pose": {"foot_r": p, "foot_r_rot": {"lean": a}, "hips": h}} for f, e, p, a, h in (
        (0, "smooth", [-24, 16, 0], 10, [0, 0, 86]), (5, "accelerate", [10, 16, 50], 20, [10, -4, 90]), (8, "settle", [92, 4, 104], -60, [22, -8, 91]), (13, "smooth", [20, 14, 50], 10, [14, -4, 90]), (22, "smooth", [-24, 16, 0], 10, [0, 0, 86]))]
    R, bad, _, _ = run("kick", keys=[{"frame": 0, "pose": {"foot_l": [30, -10, 0]}}] + lift, weapon={}, events={"hit_start": 7, "hit_end": 9}, length=22)
    assert any(r.startswith("fastest foot moment") for r in R) and {"SOFT HIT", "LEG ONLY", "BROKEN ANKLE"} <= names(bad), (R, bad)

    # a leg that does not open is soft, and the advice about it is enough to mend it
    def nearer(cm):
        def change(pose):
            for k in ("hit", "drives through"):
                pose[k]["foot_r"][0] -= cm
        return change
    soft = next((b for b in kick("front_kick", nearer(12))[1] if b.startswith("SOFT HIT")), "")
    assert "cm further out" in soft, soft
    mended = kick("front_kick", nearer(12 - float(soft.split(" cm further")[0].split()[-1])))
    assert not mended[1] and not mended[2], mended[1:3]

    # a standing foot that does not turn with the hips, hips far behind it, a foot pulled into its own hip
    def stuck(pose):
        for p in pose.values():
            p.pop("foot_l_rot", 0)
    assert "KNEE TWIST" in names(kick("roundhouse", stuck)[1])
    def behind(pose):
        for k in ("fold", "hit", "drives through"):
            (x, y, z), foot = pose[k]["hips"], pose[k]["foot_r"]
            pose[k] |= {"hips": [x - 65, y, z - 21], "foot_r": [foot[0] - 65, *foot[1:]]}
    assert "OFF BALANCE" in names(kick("side_kick", behind)[1])
    assert "KNEE FOLDS TOO FAR" in names(kick("side_kick", lambda pose: pose["fold"].update(foot_r=[78, -8, 96]))[1])

    # a foot pulled back right past its own hip throws the knee round, and the advice about it is enough to mend it
    past = lambda up: kick("side_kick", lambda pose: pose["pulls back"].update(foot_r=[62, 5, up]))[1]
    thrown = [b for b in past(70) if b.startswith("KNEE")]
    assert len(thrown) == 1 and thrown[0].startswith("KNEE JUMPS  knee_r") and "cm further away" in thrown[0], thrown
    assert not any(b.startswith("KNEE") for b in past(70 - float(thrown[0].split(" cm further away")[0].split()[-1])))
    assert "KNEE JUMPS" not in names(measure(kick("roundhouse")[3] + ".glb", fps=120)[1]), "a fast knee is not a jump, whatever the frame rate"

    # an ankle key holds the foot to its shin in the air. On the floor, before its first key and after a null foot_r_rot decides
    def ankle(*keys):
        pose = {"foot_l": [0, -10, 0], "foot_r": [30, 10, 60], "foot_r_rot": {}}
        out = kick("front_kick", keys=[{"frame": f, "pose": pose | p} for f, p in keys], length=20, events={}, life="none")[3]
        _, M, B, *_ = measure(out + ".glb")[2]
        shin, foot = M[:, B["calf_r"], :3, :3], M[:, B["foot_r"], :3, :3]
        bend = -np.degrees(np.arcsin((np.swapaxes(shin, -1, -2) @ foot @ FWD)[:, 1]))
        return bend, np.degrees(np.arccos(np.clip((foot @ UP)[:, 1], -1, 1)))      # to the shin, to the floor
    for name, (bend, _) in ANKLE.items():
        assert abs(ankle((0, {"ankle_r": name}))[0][10] - bend) < 1, name
    bend, floor = ankle((0, {}), (8, {"ankle_r": {"bend": 30}}), (20, {"ankle_r": None}))
    assert floor[[0, 20]].max() < 1 and abs(bend[8] - 30) < 1, (bend, floor)
    assert ankle((0, {"ankle_r": "point", "foot_r": [10, 10, 0]}))[1].max() < 1, "an ankle key must not lift a foot off the floor"
    for wrong in ({"ankle_r": "up"}, {"ankle_r": {"turn": 3}}, {"ankle_r": 20}):
        try:
            ankle((0, wrong))
            raise AssertionError(f"{wrong} must be refused")
        except SystemExit:
            pass

    # the other leg does the same
    def mirror(key):
        turn = lambda v: v if isinstance(v, str) else [v[0], -v[1], *v[2:]] if isinstance(v, list) else {a: d if a in ("lean", "bend", "side") else -d for a, d in v.items()}
        swap = lambda name: "_".join({"l": "r", "r": "l"}.get(w, w) for w in name.split("_"))
        return key | {"pose": {swap(name): turn(v) for name, v in key["pose"].items()}}
    right = measure(kick("roundhouse")[3] + ".glb")[2]
    left = measure(kick("roundhouse", keys=[mirror(k) for k in json.loads((folder / "roundhouse.json").read_text())["keys"]])[3] + ".glb")[2]
    off = max(norm(left[0][:, left[2][f"{b}_l"]] * [-1, 1, 1] - right[0][:, right[2][f"{b}_r"]]).max() for b in ("calf", "foot", "ball", "hand"))
    assert off < .03, f"a kick with the left leg is {off * 100:.0f} cm off its mirror image"

    # only the name of its event tells a knee strike from a step
    knee = lambda title: kick("front_kick", events={f"{title}_start": 7, f"{title}_end": 9})
    assert any("knee_r" in r and "m/s" in r for r in knee("hit_knee")[0]) and not {"SOFT HIT", "LEG ONLY"} & names(knee("hit_knee")[1])


def flow_tests(run, tmp):
    """What the body does without being told: it never freezes, its parts do not arrive together, it settles, tips over and has working hands."""
    load = lambda out, fps=30: measure(out + ".glb", fps=fps)[2]
    plain = {"weapon": {}, "events": {}}
    guard = {"hips": [0, 0, 86], "foot_l": [30, -12, 0], "foot_r": [-14, 14, 0], "hand_l": [38, -10, -8], "hand_r": [30, 8, -10], "hips_rot": {"tilt": 0}, "chest_rot": {"turn": 20, "lean": 12, "tilt": 0}}

    # a held pose stays alive, starts and ends exactly on its keys, and does nothing at all when told so
    held = lambda life, **more: run("held", keys=[{"frame": 0, "pose": guard}], **plain | {"length": 60, "life": life} | more)
    dead = load(held("none")[3])[0]
    assert np.abs(dead - dead[0]).max() < 1e-6, "life none must not move anything"
    for life, least in (("calm", .4), ("ready", 2)):
        X, _, B, *_ = load(held(life)[3])
        slow = np.convolve(norm(np.diff(X[:, B["pelvis"]], axis=0)) * 3000, np.ones(8) / 8, "valid").min()
        assert slow > least and .002 < norm(X - dead).max() < .05, f"{life}: hips at {slow:.1f} cm/s, up to {norm(X - dead).max() * 100:.1f} cm from the pose"
        assert norm(X[[0, -1]] - dead[[0, -1]]).max() < 1e-3, f"{life} must begin and end on the pose"
        assert norm(load(held(life, length=120, fps=60)[3], 60)[0][::2] - X).max() < .005, f"{life} moves differently at 60 fps"

    # a fighter on guard bounces once a second and breathes with the shoulders, hardly moves sideways, and is not taken for a robot
    stance = json.loads((Path(__file__).resolve().parents[1] / "references" / "examples" / "stance.json").read_text())
    X, _, B, *_ = load(run(**plain | stance)[3])
    moved = lambda b, over=0: np.ptp(X[:, B[b]] - over, axis=0) * 100
    over = (X[:, [B["upperarm_l"], B["upperarm_r"]]].mean(1) - X[:, B["chest"]])[:, 1] * 100
    beats = lambda y: int(np.abs(np.fft.rfft(y[:-1] - y[:-1].mean())).argmax())      # how often it comes round in these 4 seconds
    assert max(moved(b)[0] for b in ("pelvis", "chest", "head")) < 1 and max(moved(f"calf_{s}")[0] for s in "lr") < 3, {b: moved(b).round(1) for b in ("pelvis", "chest", "head", "calf_l", "calf_r")}
    assert 2 < moved("pelvis")[1] < 3.5 and 2.5 < np.ptp(over) < 4.5 and (beats(X[:, B["pelvis"], 1]), beats(over)) == (4, 2), (moved("pelvis"), np.ptp(over), beats(X[:, B["pelvis"], 1]), beats(over))
    bounce = [{"frame": f, "pose": guard | {"hips": [0, 0, 86 - f // 10 % 2 * 5]}} for f in range(0, 61, 10)]
    assert not run("bounce", keys=bounce, **plain | {"length": 60, "loop": True})[1], "a fighter who only bounces is no robot"

    # one key for the whole body: hips first, hands last, no robot stops. And a run past the last pose before it settles there
    swing = lambda u: {"hips": [10 * u, 0, 88 - 8 * u], "hips_rot": {"turn": 30 * u}, "chest_rot": {"turn": 50 * u, "lean": 10 + 10 * u}, "head_rot": {"turn": 10 * u}, "hand_l": [20 + 25 * u, -20, -20 + 20 * u], "hand_r": [44 - 25 * u, 20, -20]}
    sway = {"keys": [{"frame": f, "pose": swing(u)} for f, u in ((0, 0), (10, 1), (20, 0), (30, 1), (44, 0))]} | plain | {"length": 44}
    turns = {}
    for life in ("none", "ready"):
        _, bad, _, out = run("sway", life=life, **sway)
        X, M, B, *_ = load(out)
        spin = lambda b: np.degrees(np.unwrap(np.arctan2(-M[:, B[b], 0, 2], M[:, B[b], 2, 2])))
        turns[life] = [int(v[5:16].argmax()) + 5 for v in (spin("pelvis"), X[:, B["hand_l"], 2])], spin("chest")
        assert any("ROBOT STOPS" in b for b in bad) == (life == "none"), (life, bad)
    assert turns["none"][0] == [10, 10] and turns["ready"][0][0] < turns["ready"][0][1], turns
    (_, before), (_, now) = turns["none"], turns["ready"]
    past = (now[-1] - now[-12:]).max() / 50
    assert abs(now[-1] - before[-1]) < .5 and .03 < past < .15 and (before[-1] - before[-12:]).max() < .1, f"the chest runs {past * 100:.0f}% past its last pose"

    # a root that moves while the game blends drags standing feet along
    for places, end in ({0: 0, 12: 30, 30: 30}, "first"), ({0: 0, 10: 0, 30: 30}, "last"), ({0: 0, 2: 0, 22: 30, 30: 30}, None):
        said = [b for b in run("root", keys=[{"frame": f, "pose": {"root": [x, 0]} | (guard if not f else {})} for f, x in places.items()], **plain | {"length": 30})[1] if "ROOT DRAGS" in b]
        assert len(said) == (end is not None) and all(end in b for b in said), (places, said)

    # shoulders tip towards the lower hand unless told otherwise, the same way on both sides, and a stepping leg lets its hip drop
    def tips(low, high, **pose):
        X, _, B, *_ = load(run("tip", keys=[{"frame": 0, "pose": {"foot_l": [20, -12, 14], f"hand_{low}": [30, 20 if low == "r" else -20, -40], f"hand_{high}": [30, 20 if high == "r" else -20, 30]} | pose}], **plain | {"life": "ready"})[3])
        return [np.degrees(np.arcsin(unit(X[0, B[f"{b}_r"]] - X[0, B[f"{b}_l"]])[1])) for b in ("clavicle", "thigh")]
    (r, hip), (l, _) = tips("r", "l"), tips("l", "r")
    assert r < -10 and abs(r + l) < 1 and hip > 4, (r, l, hip)
    assert np.abs(tips("r", "l", chest_rot={"tilt": 0}, hips_rot={"tilt": 0})).max() < .1, "a tilt that is given must be kept"

    # between its keys a hand, and the weapon in it, swings with the chest instead of cutting across
    X, M, B, *_ = load(run("across", keys=[{"frame": f, "pose": {"chest_rot": {"turn": 60 * k}, "hand_r": [22, 38 * k, 0], "blade_r": [.5, .87 * k, 1]}} for f, k in ((0, 1), (12, -1))],
                           **plain | {"length": 12, "weapon": {"hand": "r", "length": 90}})[3])
    middle, up = (X[6, B["hand_r"]] - (X[6, B["upperarm_l"]] + X[6, B["upperarm_r"]]) / 2) @ FWD * 100, M[6, B["weapon_r"], 1, 2]
    assert middle > 36 and abs(up - .71) < .06, f"half way the hand is only {middle:.0f} cm in front of the chest, or the weapon rises: {up:.2f}"

    # a foot too far back lifts its heel instead of coming off the floor
    _, _, notes, out = run("heel", keys=[{"frame": 0, "pose": {"hips": [20, 0, 84], "foot_l": [40, -10, 0], "foot_r": [-22, 12, 0]}}], **plain)
    X, _, B, *_ = load(out)
    assert not notes and X[0, B["foot_r"], 1] > .13 and X[0, B["ball_r"], 1] < .021, (notes, X[0, B["foot_r"]], X[0, B["ball_r"]])
    # and one that is out of reach even on its toes says so, instead of tipping over them
    _, _, notes, out = run("tiptoe", keys=[{"frame": 0, "pose": {"hips": [48, 0, 72], "foot_l": [74, -13, 0], "foot_r": [-26, 11, 0], "foot_r_rot": {"lean": 44}}}], **plain)
    X, _, B, *_ = load(out)
    assert any("OUT OF REACH  foot_r" in x for x in notes) and .03 < (X[0, B["foot_r"]] - X[0, B["ball_r"]]) @ FWD < .055, (notes, X[0, B["foot_r"]], X[0, B["ball_r"]])

    # fingers: a fist is closed with the thumb outside it, an open hand is open, and a fist is loose until it hits
    def hand(shape, **more):
        X, _, B, *_, hands = load(run("hand", keys=[{"frame": 0, "pose": {"hand_r": [40, 14, -4], "hand_l": [40, -14, -4], "fingers_r": shape, "fingers_l": shape}}], **plain | more)[3])
        (_, along, _, palm, _, digits, _), left = hands["r"], hands["l"][5]
        assert np.abs(norm(digits[0, :, 3]) - norm(left[0, :, 3])).max() < 1e-3, f"{shape}: the two hands differ"
        return (digits[:, :, 3] * along[:, None]).sum(-1) * 100, (digits[:, :, 3] * palm[:, None]).sum(-1) * 100      # finger tips along the hand and out of the palm, cm: [frame, thumb to little finger]
    (closed, over), (wide, _), (half, _) = hand("fist"), hand("open"), hand(.5)
    assert closed[0, 1:].max() < 8.5 and over[0, 0] > over[0, 1:].max() and wide[0, 1:].min() > 13 and closed[0, 2] < half[0, 2] < wide[0, 2], (closed[0], over[0], wide[0], half[0])
    along, over = hand("fist", life="ready", length=30, events={"hit_start": 10, "hit_end": 12})
    loose = np.hypot(along[25, 1] - along[11, 1], over[25, 1] - over[11, 1])
    assert loose > .5 and over[25, 1] > over[11, 1], f"the index finger opens only {loose:.1f} cm after the hit"
    for names in (["LeftHandIndex1", "LeftHandThumb2", "LeftHandPinky3"], ["index_01_l", "thumb_02_l", "pinky_03_l"], ["leftIndexProximal", "leftThumbProximal", "leftLittleDistal"]):
        assert find_bones(names) == {"index_01_l": 0, "thumb_02_l": 1, "pinky_03_l": 2}, (names, find_bones(names))

    # shoulders that stay level through a strike are noticed
    flat = json.loads((Path(__file__).resolve().parents[1] / "references" / "examples" / "cross_punch.json").read_text())
    for k in flat["keys"]:
        k["pose"] |= {"chest_rot": k["pose"]["chest_rot"] | {"tilt": 0, "lean": 0}} if "chest_rot" in k["pose"] else {}
        k["pose"] |= {f"hand_{s}": k["pose"][f"hand_{s}"][:2] + [0] for s in "lr" if f"hand_{s}" in k["pose"]}
    assert any("LEVEL SHOULDERS" in b for b in run("level", keys=flat["keys"], length=28, weapon={}, events=flat["events"])[1]), "a turret must be flagged"


def stance_tests(tmp):
    """A strike that starts and ends in the stance of a game is still the same strike."""
    home, at = Path(__file__).resolve().parents[1] / "references" / "examples", NAMES.index
    legs = {b for b in NAMES if b.startswith(("thigh", "calf", "foot", "ball"))}

    def made(name, source, **pose):
        """A stance that takes over the first pose of an example, with some of it changed."""
        clip = json.loads((home / f"{source}.json").read_text())
        clip["keys"] = [{"frame": 0, "pose": clip["keys"][0]["pose"] | pose}]
        (tmp / f"{name}.json").write_text(json.dumps(clip | {"name": name, "length": 60, "loop": True, "events": {}}))
        return tmp / f"{name}.json"

    def both(name, stance, change=lambda clip: None):
        """The clip as it is, the same clip from the stance, and how far they differ while it hits: where joints are (cm) and how they are turned (degrees)."""
        clip, done = json.loads((home / f"{name}.json").read_text()), []
        change(clip)
        for file, more in (("own", {}), (name, {"stance": str(stance)})):
            (tmp / f"{file}.json").write_text(json.dumps(clip | {"name": file} | more))
            done += solve(*read_clip(tmp / f"{file}.json"))[:2]
        turn, own, turned_, new = done
        hits = [f for e, f in clip["events"].items() if e.startswith("hit")]
        w = slice(min(hits) + 1, max(hits) + 1)       # from the frame it lands on
        return own * 100, new * 100, norm(new - own)[w].max(0) * 100, degrees_of(np.swapaxes(turn, -1, -2) @ turned_)[w].max(0)

    def start(stance):
        clip, keys = read_clip(stance)
        return solve(clip | {"loop": False}, keys)[1][0] * 100

    fists = home / "stance.json"
    sword = made("sword", "slash", foot_l=[28, -12, 0], foot_r=[-20, 15, 0], hips=[2, 1, 87], hand_r=[33, 20, -14], blade_r=[.5, -.1, .85], hand_l=[24, -14, -14])
    for name, stance, kicks in (("jab", fists, ""), ("shove", fists, ""), ("roundhouse", fists, "_r"), ("spin_kick", fists, "_r"), ("slash", sword, "")):
        own, new, off, turned_ = both(name, stance)
        ends = norm(new[[0, -1]] - new[[0, -1], :1] - start(stance)).max(0)
        assert ends.max() < .2, f"{name}: {NAMES[int(ends.argmax())]} is {ends.max():.1f} cm from the stance at one of the ends"
        same = [i for i, b in enumerate(NAMES) if b != "root" and (b not in legs or kicks and b.endswith(kicks))]
        assert off[same].max() < 2 and turned_[same].max() < 8, f"{name}: the stance moves {NAMES[same[int(off[same].argmax())]]} {off[same].max():.1f} cm at the hit, or turns {NAMES[same[int(turned_[same].argmax())]]} {turned_[same].max():.0f} deg"
        steps = [at(f"ball_{s}") for s in "lr" if f"_{s}" != kicks]
        assert abs(new[12, steps[0], 2] - own[12, steps[0], 2]) < 1 and np.diff(new[:, steps, 2], axis=0).min() > -1, f"{name}: the front foot must land where it did, and no foot may go back"
        assert (new[-1, 0, 2] - new[12:, 0, 2]).max() < 3, f"{name}: after the hit the root goes back {(new[-1, 0, 2] - new[12:, 0, 2]).max():.0f} cm too far and forward again"
        assert name == "shove" or not build(tmp / f"{name}.json", tmp)[1], f"{name} has problems when it starts from the stance"

    for name in ("cross_punch", "side_kick", "thrust"):      # nothing may change if it already starts from there
        weapon = json.loads((home / f"{name}.json").read_text()).get("weapon")
        own, new, *_ = both(name, made("same", name, **({} if weapon else {"fingers_l": "fist", "fingers_r": "fist"})))
        assert norm(new - own).max() < .2, f"{name}: a stance that is its own guard moves it {norm(new - own).max():.1f} cm"

    # hands that the stance holds in another way are back to their own way for the hit, also when the clip says nothing about them
    other = made("other", "stance", palm_l="down", palm_r="down", elbow_r=[0, 1, 0], wrist_l={"bend": 20}, fingers_l="open", fingers_r="open")
    for silent in (False, True):
        _, new, off, turned_ = both("jab", other, lambda clip: [k["pose"].pop(c, None) for k in clip["keys"] for c in ("palm_l", "palm_r") if silent])
        arms = [i for i, b in enumerate(NAMES) if b.endswith(("_l", "_r")) and b not in legs]
        assert off[arms].max() < 1.5 and turned_[arms].max() < 8, (silent, NAMES[arms[int(turned_[arms].argmax())]], turned_[arms].max(), off[arms].max())
        tip = norm(new[[0, 8, -1], at("middle_03_l")] - new[[0, 8, -1], at("hand_l")])
        assert min(tip[0], tip[2]) > tip[1] + 4, f"an open hand in the stance must be open at both ends and a fist at the hit: {tip}"

    _, new, *_ = both("jab", fists, lambda clip: clip["keys"][1]["pose"].update(palm_r=clip["keys"][0]["pose"].pop("palm_r")))
    assert norm(new[0] - start(fists)).max() < .2, "a palm that is only given later on must still start as in the stance"

    # a sword that the stance does not have stays in the hand the way the clip holds it
    own, new, off, _ = both("slash", fists)
    held = lambda x: unit(x[[0, 7, -1], at("weapon_r")] - x[[0, 7, -1], at("hand_r")])
    assert (held(own) * held(new)).sum(-1).min() > .99 and off[at("weapon_r")] < 1.5, "a stance without a sword must leave the sword arm alone"

    # a clip that ends somewhere else only starts in the stance
    def cut(clip):
        clip["length"], clip["keys"], clip["events"]["cancel"] = 12, [k for k in clip["keys"] if k["frame"] <= 12], 12
        for k in clip["keys"]:
            k["pose"] = {c: v for c, v in k["pose"].items() if c != "hips" or not 7 <= k["frame"] <= 10}
    own, new, *_ = both("jab", fists, cut)
    assert norm(new[0] - start(fists)).max() < .2 and norm(new[-1] - own[-1]).max() < .5, "without a way back to its guard only the start of a clip may change"
    other_way = made("other_way", "stance", foot_l=[-26, -11, 0], foot_r=[26, 11, 0])
    for wrong in ({"stance": "nowhere.json"}, {"stance": str(fists), "loop": True}, {"stance": str(fists), "hands_space": "world"}, {"stance": str(other_way)}, {"stance": "wrong.json"}):
        (tmp / "wrong.json").write_text(json.dumps(json.loads((home / "jab.json").read_text()) | wrong))
        try:
            read_clip(tmp / "wrong.json")
        except SystemExit:
            continue
        raise AssertionError(f"{wrong} must be refused")


def combo_tests(tmp):
    """A combo with one clip per hit: each hit is finished, starts where the one before it hands over, and every fault between two of them is noticed."""
    home, here = Path(__file__).resolve().parents[1] / "references" / "examples", tmp / "combo"
    here.mkdir()
    fists, cuts = (sorted(home.glob(f"{name}_[1-9]_*.json")) for name in ("fists", "katana"))
    names = lambda bad: [b.split("  ")[0] for b in bad]
    joint = [i for i, b in enumerate(NAMES) if not b.startswith((*FINGERS, "weapon_l"))]        # what has to be in the same place when one hit takes over from another

    def copy(files, change={}, **more):
        """The clips of a combo in a folder of their own, with some of them changed: {the number of the hit: what to do with it}."""
        for i, f in enumerate(files, 1):
            clip = json.loads(f.read_text()) | (more if i == 1 else {})
            change.get(i, lambda clip: None)(clip)
            (here / f.name).write_text(json.dumps(clip))
        return [here / f.name for f in files]

    def play(files, known=None):
        """The problems of every hit, those of the combo, and the hits themselves. known: gets what the builder says about each file."""
        known = {} if known is None else known
        solved(files[-1], known)
        hits, fps = follow(files[-1], known)
        return (*judge(hits, fps), hits)

    def judge(hits, fps=30):
        own = [measure(M, False, fps, events, weapon, hits[0][1])[1] for _, M, events, weapon in hits]
        return own, combo([(*hit, bad) for hit, bad in zip(hits, own)], fps)[1]

    def apart(a, b):
        """How far two poses are from each other, both seen from their root: cm, and degrees."""
        a, b = (np.linalg.inv(m[0]) @ m[joint] for m in (a, b))
        return norm(a[:, :3, 3] - b[:, :3, 3]).max() * 100, degrees_of(np.swapaxes(a[:, :3, :3], -1, -2) @ b[:, :3, :3]).max()

    # all eight hits of the two examples are clean, and so are the combos, also from another stance. Every hit starts in the pose in which the one before
    # it hands over, and ends in the one in which the first begins: seen from the root, which starts at zero and is at rest from then on
    narrow = json.loads((home / "stance.json").read_text())
    for k in narrow["keys"]:
        k["pose"] |= {c: [x + dx, *yz] for c, dx in (("foot_l", -9), ("foot_r", 11)) for x, *yz in [k["pose"][c]] if c in k["pose"]}
    (here / "narrow.json").write_text(json.dumps(narrow))
    for files, more in ((fists, {}), (cuts, {}), (fists, {"stance": str(home / "stance.json")}), (fists, {"stance": "narrow.json"})):
        own, bad, hits = play(copy(files, **more))
        assert not any(own) and not bad, (files[0].stem, more, own, bad)
        first = hits[0][1][2][0]
        for i, (name, (*_, M, _), events, _) in enumerate(hits):
            cm, deg = apart(M[-1], first)
            assert cm < 1 and deg < 4, f"{name} ends {cm:.1f} cm and {deg:.0f} deg from the guard"
            root, there = ungl(M[:, 0, :3, 3]) * 100, events.get("next", len(M) - 1)
            assert np.abs(root[0]).max() < .01 and norm(root[there:] - root[-1]).max() < .5, f"{name}: the root is at {root[there]} and goes on to {root[-1]}"
            if i:
                cm, deg = apart(M[0], hits[i - 1][1][2][hits[i - 1][2]["next"]])
                assert cm < 1 and deg < 8, f"{name} starts {cm:.1f} cm and {deg:.0f} deg from where {hits[i - 1][0]} hands over"

    # what may be left out: the first pose, which is the guard of the first hit until the hand-over takes its place, then the last one and the root.
    # A hit finds its way home by itself, and its root goes along with the feet
    guard = json.loads(fists[0].read_text())["keys"][0]["pose"]
    whole = play(copy(fists))[2]
    said = play(copy(fists, {2: lambda clip: clip["keys"].insert(0, {"frame": 0, "pose": guard})}))[2]
    assert all(np.array_equal(a[1][2], b[1][2]) for a, b in zip(whole, said)), "a first pose that is left out must be the guard of the first hit"
    def short(clip):
        clip["keys"] = [k | {"pose": {c: v for c, v in k["pose"].items() if c != "root"}} for k in clip["keys"][:-1]]
    own, bad, less = play(copy(fists, dict.fromkeys(range(1, 5), short)))
    assert not any(own) and not bad, (own, bad)
    for (name, (*_, M, _), *_), (*_, L, _) in ((a, b[1]) for a, b in zip(whole, less)):
        assert apart(L[-1], less[0][1][2][0])[0] < 1.5 and norm(L[-1, 0, :3, 3] - M[-1, 0, :3, 3]) < .03, (name, apart(L[-1], less[0][1][2][0]), L[-1, 0, :3, 3], M[-1, 0, :3, 3])

    # single strikes become the hits of a combo with nothing but the two words, whatever the stance. This is the table in references/strikes.md
    takes_over = {"jab": 13, "cross_punch": 13, "uppercut": 14, "body_shot": 14, "overhand": 15, "rear_hook": 16, "lead_hook": 17, "shove": 19, "front_kick": 21, "low_kick": 22,
                  "roundhouse": 24, "side_kick": 26, "spin_kick": 29, "thrust": 12, "slash": 13, "backhand": 15}
    for stance, *strikes in ((None, "low_kick", "jab", "overhand", "lead_hook", "body_shot"), ("narrow.json", "front_kick", "lead_hook", "uppercut", "jab", "rear_hook", "jab"),
                             (str(home / "stance.json"), "shove", "jab", "roundhouse", "lead_hook", "cross_punch"), ("narrow.json", "side_kick", "jab", "spin_kick", "lead_hook", "body_shot", "jab"),
                             (None, "slash", "backhand", "thrust", "backhand")):
        files = []
        for i, strike in enumerate(strikes):
            clip = json.loads((home / f"{strike}.json").read_text()) | ({"after": files[-1].name} if i else {"stance": stance} if stance else {})
            clip["events"] |= {"next": takes_over[strike]} if i < len(strikes) - 1 else {}
            files.append(here / f"{i}_{strike}.json")
            files[-1].write_text(json.dumps(clip))
        own, bad, _ = play(files, known := {})
        assert not any(own) and not bad and not any(said for *_, said in known.values()), (stance, strikes, own, bad, [said for *_, said in known.values()])

    # what a player sees: the first hit until the click, then the next one from where the character is by now, faded in over the old one, which runs on meanwhile
    (*_, one, _), (*_, two, _) = whole[0][1], whole[1][1]
    for click in (12, 20, 28, 40):
        (*_, film, _), starts = played([whole[0][1], whole[1][1]], [click], 30)
        stood = film[min(click, 28), 0]
        assert starts == [0, click] and len(film) == click + len(two), (starts, len(film))
        assert np.allclose(film[:click + 1], one[np.minimum(np.arange(click + 1), 28)]), "nothing may change before the click"
        assert np.allclose(film[click + 4:], stood @ two[4:]) and np.allclose(film[click:, 0], stood @ two[:, 0]), "the new hit moves the character from the click on, and once it is faded in it is all there is"
        steps = norm(np.diff(film[click - 1:click + 4, :, :3, 3], axis=0)).max() * 100
        assert steps < 20, f"after a click at f{click} something jumps {steps:.0f} cm in one frame"

    # each fault is noticed when it is put into a good combo, and only that one
    def found(own, bad, *_):
        return {b for hit in own for b in names(hit)}, set(names(bad))

    def early(clip):                                  # the next hit may take over while this one still lands
        clip["events"]["next"] = 7

    def lazy(clip):                                   # the arm that has hit stays out
        next(k for k in clip["keys"] if k["frame"] == 11)["pose"]["hand_r"] = [66, 6, 2]

    def dragged(clip):                                # the back foot only comes along after the hand-over
        for k in clip["keys"]:
            if "foot_r" in k["pose"] and k["frame"] == 11:
                k["pose"]["foot_r"] = [-18, 23, 0]
        clip["keys"] += [{"frame": f, "pose": {"foot_r": p}} for f, p in ((16, [-18, 23, 0]), (18, [-10, 23, 4]), (20, [-2, 23, 0]))]
    jab, cross = whole[:2]
    sudden = *cross[:2], {"hit_start": 2, "hit_end": 5}, None
    for what, own, between in ((play(copy(fists[:3], {2: lazy})), set(), {"STILL OUT"}), (play(copy(fists[:2], {1: early})), {"NEXT BEFORE THE HIT"}, {"STILL OUT"}),
                               (play(copy(fists[:2], {1: dragged})), set(), {"BETWEEN TWO HITS"}), (judge([jab, jab]), set(), {"JUMPS INTO THE NEXT"}), (judge([jab, sudden]), set(), {"LANDS TOO SOON"})):
        assert found(*what) == (own, between), (own, between, what[:2])

    # a long clip that was cut into one piece per hit: every piece but the last stops halfway
    clip, _, W, P, _ = solved(home / "flurry_fists.json", {})
    (*tree, M, rest), hit = in_memory(W, P), clip["events"]
    pieces = [(f"piece {i}", (*tree, M[a:z + 1], rest), {"hit_start": hit[f"hit{i}_start"] - a, "hit_end": hit[f"hit{i}_end"] - a} | ({"next": z - a} if i < 4 else {}), None)
              for i, (a, z) in enumerate(((0, 9), (9, 16), (16, 25), (25, 54)), 1)]
    own, _ = judge(pieces)
    assert [names(b) for b in own] == [["ENDS HALFWAY"]] * 3 + [[]], own

    # what cannot work is refused
    for change, said in (({1: lambda clip: clip.update(after=fists[1].name)}, "in a circle"), ({2: lambda clip: clip.update(after="nowhere.json")}, "there is no clip at"),
                         ({1: lambda clip: clip["events"].pop("next")}, "does not say where"), ({2: lambda clip: clip.update(loop=True)}, "a loop never ends"),
                         ({2: lambda clip: clip.update(hands_space="world")}, "need the same hands_space"), ({2: lambda clip: clip.update(fps=60)}, "need the same fps")):
        try:
            play(copy(fists[:2], change))
        except SystemExit as e:
            assert said in str(e), (said, e)
            continue
        raise AssertionError(f"{said}: this must be refused")

    # the same from the command line, which also draws it, and from the files that it wrote
    def command(*args):
        return subprocess.run([sys.executable, __file__, *map(str, args), "-o", tmp / "out"], capture_output=True, text=True)
    made = command("build", *copy(fists[:2]))
    checked = command("check", *(tmp / "out" / f"{f.stem}.glb" for f in fists[:2]), "--hits", "5-8,5-8", "--next", "12")
    for ran in (made, checked):
        facts = ran.stdout.split("=== the combo: fists_1_jab -> fists_2_cross")[-1]
        assert not ran.returncode and ran.stdout.count("PROBLEMS  none") == 3 and "it lands at f6, f18: every 400 ms" in facts, ran
        assert all((tmp / "out" / f"fists_{when}_clicks{end}").stat().st_size > 1000 for when in ("quick", "late") for end in (".gif", "_sheet.png"))
    assert "needs one --hits for each" in command("check", *(tmp / "out" / f"{f.stem}.glb" for f in fists[:2]), "--hits", "5-8,5-8").stderr


def selftest():
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        clip = {"name": "t", "length": 20, "fps": 30, "life": "none", "weapon": {"hand": "r", "length": 90, "offhand": 20}, "events": {"hit_start": 9, "hit_end": 10}, "keys": [
            {"frame": 0, "pose": {"hips": [0, 0, 88], "foot_l": [30, -12, 0], "foot_r": [-10, 14, 0], "hand_r": [35, 10, -20], "blade_r": [1, 0, 1]}},
            {"frame": 10, "pose": {"hips": [12, 0, 84], "chest_rot": {"turn": -30, "lean": 10}, "hand_r": [40, -5, -10], "blade_r": [1, 0, 0]}},
            {"frame": 20, "pose": {"hips": [0, 0, 88], "chest_rot": {}, "hand_r": [35, 10, -20], "blade_r": [1, 0, 1]}}]}

        def run(name, **extra):
            (tmp / f"{name}.json").write_text(json.dumps(clip | {"name": name} | extra))
            return build(tmp / f"{name}.json", tmp)

        _, bad, _, out = run("clean")
        assert not any("SLIDE" in b or "FLOOR" in b for b in bad), bad
        assert any("HIT WINDOW TOO SHORT" in b for b in bad), "a 33 ms window must be flagged"
        assert not any("CANCEL" in b for b in bad), bad
        assert any("CANCEL BEFORE" in b for b in run("early", events={"hit_start": 9, "hit_end": 12, "cancel": 5})[1]), "a cancel before the hit must be flagged"
        _, _, data = measure(out + ".glb")
        X, M, B = data[:3]
        kimodo_bvh(tmp / "kimodo.bvh", data)
        _, _, (X2, M2, B2, _, n2, fps2, *_) = measure(tmp / "kimodo.bvh")
        assert (n2, fps2, set(B2)) == (20, 30, {b for b in B if not b.startswith(HELPERS[1:])}), (n2, fps2, set(B) ^ set(B2))
        for b in set(B2) - {"root"}:
            assert np.allclose(X2[:, B2[b]], X[:, B[b]], atol=1e-4) and np.allclose(M2[:, B2[b], :3, :3], M[:, B[b], :3, :3], atol=1e-4), f"{b} moved in the .bvh round trip"
        (tmp / "cut.bvh").write_text((tmp / "kimodo.bvh").read_text().rsplit("\n", 1)[0])
        try:
            read_bvh(tmp / "cut.bvh")
            raise AssertionError("a .bvh with missing frames must be refused")
        except SystemExit:
            pass
        at = lambda b, f: (X[f, B[b]] @ np.array([[0, -1, 0], [0, 0, 1], [1, 0, 0]])) * 100   # back to [forward, right, up] cm
        assert np.allclose(at("ball_l", 13), [30, -12, 2], atol=.2), at("ball_l", 13)
        assert np.allclose(at("pelvis", 10), [12, 0, 84], atol=.2), at("pelvis", 10)
        assert at("hand_r", 0)[1] > 0 > at("foot_l", 0)[1], "right is +, left is -"
        assert M[10, B["weapon_r"], :3, 2] @ FWD > .98, "blade should point forward at frame 10"
        assert np.allclose(norm(X[:, B["hand_r"]] - X[:, B["hand_l"]]) * 100, 20, atol=.5), "off hand must stay on the grip"
        assert np.allclose(rot(np.array([[30., 0, 0]]))[0] @ UP, [0, np.cos(np.pi / 6), .5]), "lean goes forward"
        assert (rot(np.array([[0., 0, 30]]))[0] @ FWD)[0] < 0, "turn goes right"
        assert (rot(np.array([[0., 30, 0]]))[0] @ UP)[0] < 0, "tilt goes right"
        c = curve({0: ([0], "smooth"), 5: ([10], "smooth"), 9: ([10], "smooth")}, 9, False)
        assert c.max() <= 10 + 1e-9, "smooth must not overshoot"
        stiff = [{"frame": f, "pose": {"hand_r": p}} for f, p in ((0, [22, 14, -12]), (5, [50, 10, -2]), (14, [22, 14, -12]))]
        assert any("ARM ONLY" in b for b in run("stiff", keys=stiff, weapon={}, events={"hit_start": 3, "hit_end": 6})[1]), "an arm-only punch must be flagged"
        clip["keys"][1]["pose"]["foot_l"] = [50, -12, 0]
        assert any("FOOT SLIDE" in b for b in run("dragged")[1]), "a dragged foot must be flagged"
        clip["keys"][1]["pose"]["hand_r"] = [140, 0, 0]
        assert any("OUT OF REACH" in x for x in run("reach")[2]), "an impossible reach must be flagged"
        try:
            run("locked", keys=[{"frame": 0, "pose": {"hand_l": [20, -10, 0], "blade_r": [1, 0, 0]}}])
            raise AssertionError("keys on a hand locked to the grip must be refused, not ignored")
        except SystemExit:
            pass
        stiff[1]["pose"]["hand_r"] = [0, 18, -4]
        assert any("TOO CLOSE" in x for x in run("folded", keys=stiff, weapon={}, events={})[2]), "a hand inside the shoulder must be flagged"
        joint_tests(run, tmp)
        hit_tests(run, tmp)
        weapon_tests(run, tmp)
        kick_tests(run, tmp)
        flow_tests(run, tmp)
        stance_tests(tmp)
        combo_tests(tmp)
    print("selftest ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("build", "check", "selftest"))
    ap.add_argument("file", nargs="*", help="one clip, or all hits of a combo in their order")
    ap.add_argument("-o", default=".", help="output folder")
    ap.add_argument("--stepped", action="store_true", help="build only: blocking pass, hold each pose with no in-betweens")
    ap.add_argument("--loop", action="store_true", help="check only: the clip is meant to cycle")
    ap.add_argument("--hits", type=lambda text: [hits_from(text), *map(hits_from, text.split(","))], help="check only: the frames on which it hits, e.g. 9,24,41, or 8-11,23-26 for the frames in "
                    "which the game looks for a hit. With several files, which are then checked as one combo: one for each file")
    ap.add_argument("--next", type=lambda text: [int(f) for f in text.split(",")], help="check only, for several files: the frame of each but the last on which the next one takes over")
    ap.add_argument("--weapon", type=weapon_from, help="check only: hand:length_cm, e.g. r:90, and r:110:both if the other hand holds it too")
    ap.add_argument("--fps", type=int, help="check only: rate to sample at (default: 30, or the rate of a .bvh)")
    a = ap.parse_args()
    if a.cmd == "selftest":
        selftest()
    elif not a.file:
        ap.error("give a file")
    elif a.cmd == "build":
        known, before = {}, set()
        for f in a.file:
            print(*[f"\n=== {f}"] * (len(a.file) > 1))
            report(*build(f, a.o, a.stepped, known))
        for f in a.file:                              # and every combo from its first hit to its last
            before |= {known[p][0].get("follows") for p in known}
            if not a.stepped and "follows" in known[Path(f).resolve()][0] and Path(f).resolve() not in before:
                told(*chain(*follow(f, known), a.o))
    else:
        fps, clips = a.fps or 30, []
        if len(a.file) > 1 and (len(a.hits or []) != len(a.file) + 1 or len(a.next or []) != len(a.file) - 1):
            ap.error("a combo of several clips needs one --hits for each of them, and one --next for each but the last: --hits 8,8-10,9 --next 13,13")
        for i, f in enumerate(a.file):
            events = a.hits[i + 1 if len(a.file) > 1 else 0] if a.hits else None
            if len(a.file) > 1:
                print(f"\n=== {f}")
                clips.append((Path(f).stem, read_bvh(f, fps)[:4] if f.lower().endswith(".bvh") else read_glb(f, fps), events | ({"next": a.next[i]} if i < len(a.next) else {}), a.weapon))
                events = clips[-1][2]
            R, bad, data = measure(f, a.loop, a.fps or (fps if clips else None), events, a.weapon, clips[0][1] if clips else None)
            Path(a.o).mkdir(parents=True, exist_ok=True)
            out = str(Path(a.o) / Path(f).stem)
            hits = {a: name for name, a, _ in windows(events)}
            rest = [f for f in (round(i * data[4] / 9) for i in range(10)) if all(abs(f - h) > 1 for h in hits)]
            pictures(data, out, sorted({*rest, *hits}), hits, events or {})
            report(R, bad, [], out)
        if clips:
            told(*chain(clips, fps, a.o))
