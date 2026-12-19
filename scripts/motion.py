"""Turn key poses into a skinned .glb, and measure any humanoid .glb or .bvh clip.

  python motion.py build clip.json [-o outdir] [--stepped]   key poses -> .glb + preview + report
  python motion.py check clip.glb  [-o outdir] [--loop] [--weapon r:90] [--fps 30]   (or clip.bvh, in centimetres)
  python motion.py selftest

Clip format: ../references/clip-format.md. Needs numpy and Pillow.
Maths runs in glTF space: metres, Y up, +Z forward, +X = the character's LEFT.
"""
import argparse, json, struct, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

UP, FWD, LEFT = np.array([0., 1, 0]), np.array([0., 0, 1]), np.array([1., 0, 0])
unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)
norm = lambda v: np.linalg.norm(v, axis=-1)


def gl(v):
    """[forward, right, up] -> glTF axes. Units are left alone."""
    v = np.asarray(v, float)
    return np.stack([-v[..., 1], v[..., 2], v[..., 0]], -1)


# name: (parent, rest position [forward, right, up] in cm, box half-thickness in cm). UE5 mannequin names, T-pose.
BONES = {"root": (None, (0, 0, 0), 0), "pelvis": ("root", (0, 0, 96), 10), "spine_01": ("pelvis", (0, 0, 106), 10),
         "spine_02": ("spine_01", (0, 0, 118), 11), "spine_03": ("spine_02", (0, 0, 130), 12),
         "neck_01": ("spine_03", (0, 0, 150), 5), "head": ("neck_01", (0, 0, 160), 8)}
for s, k in (("l", -1), ("r", 1)):
    BONES |= {f"clavicle_{s}": ("spine_03", (0, 4 * k, 145), 5), f"upperarm_{s}": (f"clavicle_{s}", (0, 18 * k, 145), 4.5),
              f"lowerarm_{s}": (f"upperarm_{s}", (0, 46 * k, 145), 3.5), f"hand_{s}": (f"lowerarm_{s}", (0, 72 * k, 145), 3),
              f"thigh_{s}": ("pelvis", (0, 10 * k, 96), 7), f"calf_{s}": (f"thigh_{s}", (0, 10 * k, 52), 5),
              f"foot_{s}": (f"calf_{s}", (0, 10 * k, 9), 4), f"ball_{s}": (f"foot_{s}", (14, 10 * k, 2), 3.5)}
NAMES = list(BONES)
PARENT = [NAMES.index(BONES[n][0]) if BONES[n][0] else -1 for n in NAMES]
REST = gl([BONES[n][1] for n in NAMES]) / 100
TIP = {"head": (0, 0, 180), "hand_l": (0, -90, 145), "hand_r": (0, 90, 145), "ball_l": (21, -10, 2), "ball_r": (21, 10, 2)}

ROT = ("lean", "tilt", "turn")
DEFAULTS = {"root": [0, 0], "root_turn": [0], "hips": [0, 0, 94], "hips_rot": [0, 0, 0], "chest_rot": None, "head_rot": [0, 0, 0],
            "foot_l": [14, -10, 0], "foot_r": [14, 10, 0], "foot_l_rot": [0, 0, 0], "foot_r_rot": [0, 0, 0],
            "hand_l": [4, -26, -52], "hand_r": [4, 26, -52], "elbow_l": [-.6, -.5, -.6], "elbow_r": [-.6, .5, -.6],
            "blade_l": None, "blade_r": None}
EASES = ("smooth", "linear", "hold", "accelerate", "settle")


def fail(msg):
    sys.exit(f"ERROR: {msg}")


# ---------- key poses -> curves ----------
def read_clip(path):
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
            if name.endswith("_rot"):
                if not isinstance(v, dict) or set(v) - set(ROT):
                    fail(f"frame {f}: {name} takes an object with {ROT}")
                v = [v.get(a, 0) for a in ROT]
            v = [float(x) for x in np.atleast_1d(v)]
            want = len(DEFAULTS[name] or [0, 0, 0])
            if len(v) != want:
                fail(f"frame {f}: {name} needs {want} number(s), got {len(v)}")
            chans.setdefault(name, {})[f] = (v, ease)
    weapon = clip.get("weapon", {})
    free = "hand_" + ("l" if weapon.get("hand", "r") == "r" else "r")
    if weapon.get("offhand") and free in chans:
        fail(f"{free} has keys, but weapon.offhand locks that hand to the grip so they would be ignored. "
             f"One-handed weapon: remove offhand. Two-handed: remove the {free} keys.")
    for name, frame in clip.get("events", {}).items():
        if not 0 <= frame <= clip["length"]:
            fail(f"event '{name}' at frame {frame} is outside the clip")
    return clip, chans


def curve(keys, length, loop, stepped=False):
    """Sample one control at every frame. 'smooth' is a monotone cubic, so it never overshoots a key."""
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
            m[i] = np.where(a * b > 0, (w1 + w2) / (w1 / a + w2 / b), 0)
    out = np.empty((length + 1, y.shape[1]))
    for n, tt in enumerate(t):
        i = int(np.clip(np.searchsorted(x, tt, "right") - 1, 0, len(fr) - 2))
        u, e = float(np.clip((tt - x[i]) / h[i, 0], 0, 1)), "hold" if stepped else ease[i]
        if e == "smooth":
            out[n] = ((1 + 2 * u) * (1 - u) ** 2 * y[i] + u * (1 - u) ** 2 * h[i] * m[i]
                      + u * u * (3 - 2 * u) * y[i + 1] + u * u * (u - 1) * h[i] * m[i + 1])
        else:
            u = {"linear": u, "hold": float(u >= 1), "accelerate": u ** 2.2, "settle": 1 - (1 - u) ** 2.2}[e]
            out[n] = y[i] + (y[i + 1] - y[i]) * u
    return out


# ---------- curves -> skeleton ----------
def rot(a):
    """lean = bend forward, tilt = towards the character's right, turn = towards the character's right (degrees)."""
    (cl, ct, cy), (sl, st, sy) = np.cos(np.radians(a)).T, np.sin(np.radians(a)).T
    sy, o, i = -sy, np.zeros_like(cl), np.ones_like(cl)
    mat = lambda *r: np.stack(r, -1).reshape(-1, 3, 3)
    return mat(cy, o, sy, o, i, o, -sy, o, cy) @ mat(i, o, o, o, cl, -sl, o, sl, cl) @ mat(ct, -st, o, st, ct, o, o, o, i)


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


def solve(clip, chans, stepped=False):
    n, loop, notes = clip["length"], clip.get("loop", False), []

    def sample(c):
        return curve(chans[c], n, loop, stepped) if c in chans else np.repeat([DEFAULTS[c]], n + 1, 0).astype(float)

    W, P = {}, {}                                     # world rotations and positions, per bone
    off = lambda child: REST[NAMES.index(child)] - REST[PARENT[NAMES.index(child)]]

    def place(b):
        P[b] = P[BONES[b][0]] + W[BONES[b][0]] @ off(b)

    hips_a, head_a = sample("hips_rot"), sample("head_rot")
    chest_a = sample("chest_rot") if "chest_rot" in chans else hips_a
    P["root"] = gl(np.c_[sample("root"), np.zeros(n + 1)]) / 100
    W["root"] = rot(np.c_[np.zeros((n + 1, 2)), sample("root_turn")])
    P["pelvis"] = gl(sample("hips")) / 100
    for b, a in (("pelvis", hips_a), ("spine_01", hips_a + (chest_a - hips_a) / 3), ("spine_02", hips_a + (chest_a - hips_a) * 2 / 3),
                 ("spine_03", chest_a), ("neck_01", (chest_a + head_a) / 2), ("head", head_a)):
        W[b] = rot(a)
        if b != "pelvis":
            place(b)
    chest = P["spine_03"] + W["spine_03"] @ (gl([0, 0, 15]) / 100)   # midpoint of the shoulder line
    short, weapon = {}, clip.get("weapon", {})
    main = weapon.get("hand", "r")
    for s in (main, "l" if main == "r" else "r"):
        out = LEFT if s == "l" else -LEFT
        # legs: the control is the ball of the foot, so lifting the heel pivots on planted toes
        foot_a, hip, foot, ball = sample(f"foot_{s}_rot"), f"thigh_{s}", f"foot_{s}", f"ball_{s}"
        W[foot] = rot(foot_a)
        place(hip)
        want = gl(sample(foot) + [0, 0, 2]) / 100 - W[foot] @ off(ball)
        toes = rot(foot_a * [0, 0, 1]) @ FWD + W["pelvis"] @ FWD * .5
        W[hip], W[f"calf_{s}"], P[f"calf_{s}"], P[foot], short[foot] = limb(P[hip], want, toes, .44, .43, -UP, FWD)
        place(ball)
        flat = (foot_a[:, :1] < 0).astype(float)      # toes stay flat when the heel lifts
        W[ball] = rot(foot_a * np.c_[flat, flat, np.ones(n + 1)])
        # arms
        hand, W[f"clavicle_{s}"] = f"hand_{s}", W["spine_03"]
        place(f"clavicle_{s}")
        place(f"upperarm_{s}")
        sh = P[f"upperarm_{s}"]
        blade = unit(gl(sample(f"blade_{s}"))) if f"blade_{s}" in chans else None
        if weapon.get("offhand") and s != main:       # second hand stays locked to the grip
            tgt, blade = P[f"hand_{main}"] - main_blade * weapon["offhand"] / 100, main_blade
        else:
            base = 0 if clip.get("hands_space") == "world" else chest
            tgt = base + gl(sample(hand)) / 100
            tgt = tgt if stepped else arc(tgt, sh, chans.get(hand, {}), hand, notes)
        near = norm(tgt - sh) * 100
        if near.min() < 12:
            notes.append(f"TOO CLOSE  {hand} is {near.min():.0f} cm from its own shoulder at frame {int(near.argmin())}: an arm cannot fold that far and the elbow will pop. Keep 15 or more.")
        pole = gl(sample(f"elbow_{s}"))
        if f"elbow_{s}" not in chans:                 # raised hands push the elbow out and forward, or it flips overhead
            lift = np.clip(unit(tgt - sh) @ UP + .3, 0, 1)[:, None]
            pole = pole + lift * (out * 1.2 + FWD * 1.4)
        pole = unit(np.einsum("fij,fj->fi", W["spine_03"], pole))
        W[f"upperarm_{s}"], W[f"lowerarm_{s}"], P[f"lowerarm_{s}"], P[hand], short[hand] = limb(sh, tgt, pole, .28, .26, out, -FWD)
        fore = unit(P[hand] - P[f"lowerarm_{s}"])
        W[hand] = W[f"lowerarm_{s}"] if blade is None else basis(blade, unit(fore + .1 * pole)) @ basis(FWD, out).T
        if s == main:
            main_blade = blade
            if weapon.get("offhand") and blade is None:
                fail(f"weapon.offhand needs blade_{main} keys")
    for b, gap in short.items():
        if gap.max() > .01:
            f = int(gap.argmax())
            notes.append(f"OUT OF REACH  {b}: target is {gap.max() * 100:.0f} cm too far at frame {f} "
                         f"(short on {int((gap > .01).sum())} frames). Move the hips/chest closer or pull the target in.")
    twist = np.abs(chest_a - hips_a)[:, 2]
    if twist.max() > 70:
        notes.append(f"OVER-TWIST  chest is turned {twist.max():.0f} deg from the hips at frame {int(twist.argmax())} (people stop near 60).")
    return np.stack([W[b] for b in NAMES], 1), np.stack([P[b] for b in NAMES], 1), notes


def arc(p, shoulder, keys, name, notes):
    """Straight lines between hand keys cut through the body, so blend the distance from the shoulder between keys instead."""
    fr = sorted(keys)
    p, rel = p.copy(), p - shoulder
    for a, b in zip(fr, fr[1:]):
        if b - a < 2 or keys[a][1] == "hold" or np.allclose(keys[a][0], keys[b][0]):
            continue
        s = slice(a, b + 1)
        r, want = norm(rel[s]), np.linspace(norm(rel[a]), norm(rel[b]), b - a + 1)
        if r.min() < .4 * want.min():
            notes.append(f"NEEDS A BREAKDOWN  {name} passes close to its shoulder between frames {a} and {b}: key a pose in between to choose the arc.")
            continue
        p[s] = shoulder[s] + rel[s] * (want / r)[:, None]
    return p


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
    for j, b in enumerate(NAMES):
        kids = [c for c in NAMES if BONES[c][0] == b and c[:5] not in ("thigh", "clavi")]
        if b == "root":
            continue
        end = gl(TIP[b]) / 100 if b in TIP else REST[NAMES.index(kids[0])]
        axis = unit(end - REST[j])
        u = unit(np.cross(axis, FWD if abs(axis @ FWD) < .9 else UP))
        v, t, n0 = np.cross(axis, u), BONES[b][2] / 100, len(verts)
        verts += [c + (u * x + v * y) * t for c in (REST[j], end) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        joints += [[j, 0, 0, 0]] * 8
        idx += [n0 + i for i in (0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7)]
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
    """Any .glb -> node names, parents, per-frame world matrices, rest world matrices (metres)."""
    raw = Path(path).read_bytes()
    if raw[:4] != b"glTF":
        fail(f"{path} is not a .glb. Export one from Unreal (Asset Actions > Export) or Blender (File > Export > glTF).")
    size = struct.unpack_from("<I", raw, 12)[0]
    doc, blob = json.loads(raw[20:20 + size]), raw[28 + size:]
    if not doc.get("animations"):
        fail("this .glb holds no animation")

    def get(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        t = np.dtype({5126: "<f4", 5123: "<u2", 5122: "<i2", 5121: "u1", 5120: "i1"}[a["componentType"]])
        w = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
        at, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", w * t.itemsize)
        x = np.array([np.frombuffer(blob, t, w, at + k * step) for k in range(a["count"])], float)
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
                 "calf": "calf shin lowerleg leg", "foot": "foot", "ball": "ball toe toebase toes"}.items():
        ALIASES[f"{k}_{s}"] = [x for w in v.split() for x in (w + s, side + w)]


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


def measure(path, loop=False, fps=None, events=None, weapon=None):
    """Returns (facts, problems, data for the pictures)."""
    if Path(path).suffix.lower() == ".bvh":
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
    key = [j for k, j in B.items() if k != "root"]
    label = {j: k for k, j in B.items()}
    ms = lambda f: f"f{f} ({f * 1000 / fps:.0f} ms)"
    sp = lambda p: np.r_[norm(np.diff(p, axis=0)) * fps * 100, 0]          # cm/s leaving each frame
    flat = lambda v: norm(v * [1, 0, 1])
    R.append(f"length {n} frames at {fps} fps = {n / fps:.2f} s")
    hips = X[:, B["pelvis"]]
    travel = hips[-1] - hips[0]
    fwd = unit(np.cross(rest[B["thigh_l"], :3, 3] - rest[B["thigh_r"], :3, 3], UP))
    R.append(f"hips travel {travel @ fwd * 100:.0f} cm forward, {travel @ np.cross(fwd, UP) * 100:.0f} cm right; "
             f"height {hips[:, 1].min() * 100:.0f} to {hips[:, 1].max() * 100:.0f} cm")
    if "root" in B:
        gap = flat(hips - X[:, B["root"]]) * 100
        if gap.max() > 40:
            bad.append(f"ROOT LEFT BEHIND  hips are {gap.max():.0f} cm from the root bone at f{int(gap.argmax())}: the capsule will not follow. Key the root, or accept an in-place clip.")
    treadmill = []
    for s in "lr":
        b = B.get(f"ball_{s}", B[f"foot_{s}"])
        p, floor = X[:, b] * 100, rest[b, 1, 3] * 100
        if p[:, 1].min() - floor < -1.5:
            bad.append(f"THROUGH THE FLOOR  foot_{s} sinks {floor - p[:, 1].min():.0f} cm at f{int(p[:, 1].argmin())}")
        lowest = p[:, 1].min() if abs(p[:, 1].min() - floor) < 6 else floor      # retargeted clips often hover a little
        down = spans((p[:, 1] < lowest + 2) & (abs(np.gradient(p[:, 1])) * fps < 20))   # low and not peeling off
        R.append(f"foot_{s} on the ground: " + (", ".join(f"f{a}-f{z}" for a, z in down) or "never"))
        for a, z in down:
            slide = flat(p[a:z + 1] - p[a])
            if z - a >= 2 and slide.max() > 3:
                v = flat(p[z] - p[a]) / (z - a) * fps
                if loop and flat(travel) < .1 and v > 40:
                    treadmill.append(v)
                else:
                    bad.append(f"FOOT SLIDE  foot_{s} slips {slide.max():.0f} cm while planted, f{a}-f{z}")
    if treadmill:
        R.append(f"in-place cycle: planted feet imply a ground speed of {np.mean(treadmill):.0f} cm/s (range {min(treadmill):.0f}-{max(treadmill):.0f}). Move the capsule at that speed or the feet will slide.")
    elif loop and flat(travel) > .1:
        R.append(f"cycle speed {flat(travel) * 100 / (n / fps):.0f} cm/s")
    # who leads: hips, then chest, then hand
    pair = lambda a, b: (sp(X[:, B[a]]) + sp(X[:, B[b]])) / 2
    swing = {s: sp(X[:, B[f"hand_{s}"]] - hips) for s in "lr"}      # measured against the hips, so a lunge is not mistaken for a punch
    hand = "hand_" + max("lr", key=lambda s: swing[s].max())
    seq = {"hips": pair("thigh_l", "thigh_r")}
    if {"upperarm_l", "upperarm_r"} <= set(B):
        seq["chest"] = pair("upperarm_l", "upperarm_r")
    seq[hand] = swing[hand[-1]]
    peaks = {k: int(v.argmax()) for k, v in seq.items()}
    R.append("peak speed order: " + " -> ".join(f"{k} f{f} ({seq[k][f]:.0f} cm/s)" for k, f in peaks.items()))
    if not loop and seq[hand].max() > 300:
        hit = peaks[hand]
        R.append(f"fastest hand moment: {ms(hit)}, the likely contact point")
        v = seq[hand]
        hits = [f for f in range(n) if v[f] == v[max(0, f - 3):f + 4].max() > v.max() / 2]
        if len(hits) > 1:
            R.append(f"{hand} speeds up {len(hits)} times, possible hits: " + ", ".join(ms(f) for f in hits))
        if hit < peaks["hips"]:
            bad.append(f"ARM LEADS THE BODY  hand peaks at f{hit}, hips only at f{peaks['hips']}: power should travel hips -> chest -> hand")
        elif len(set(peaks.values())) == 1:
            bad.append(f"EVERYTHING AT ONCE  hips, chest and hand all peak on f{hit}: offset them by 1-3 frames")
    if not loop and "chest" in seq and (seq[hand].max() > 300 or "hit_start" in (events or {})):
        hit, other = peaks[hand], "hand_" + "rl"[hand[-1] == "r"]
        w = slice(max(0, hit - 12), min(n, hit + 4) + 1)
        line = X[w, B["upperarm_l"]] - X[w, B["upperarm_r"]]
        reach = lambda p: norm(np.ptp(p[w], axis=0)) * 100
        weak = [text for value, least, text in (
            (np.degrees(np.ptp(np.unwrap(np.arctan2(line[:, 2], line[:, 0])))), 15, "shoulders turn only {:.0f} deg (aim for 25 or more)"),
            (reach(hips), 12, "hips travel only {:.0f} cm (step, drop or shift 15 or more)"),
            (reach(X[:, B[other]] - hips), 15, other + " moves only {:.0f} cm (pull it back as the other goes out)"),
            (abs((X[hit, B["foot_l"]] - X[hit, B["foot_r"]]) @ fwd) * 100, 20, "feet are only {:.0f} cm apart front to back (aim for 40)")) if value < least for text in [text.format(value)]]
        if len(weak) > 1:
            bad.append("ARM ONLY  the body is not behind this strike: " + "; ".join(weak))
    body = np.stack([sp(X[:, j]) for j in key]).max(0)[:-1]
    still = [(a, z) for a, z in spans(body < 8) if z - a >= 3]
    if still:
        R.append("nearly still: " + ", ".join(f"f{a}-f{z + 1}" + (" (dead frozen, add a moving hold)" if body[a:z + 1].max() < .5 else "") for a, z in still))
    jolts = np.stack([norm(np.diff(X[:, j], 2, axis=0)) for j in key]) * 100
    jolt, strike = jolts.max(0), peaks[hand] if not loop and seq[hand].max() > 300 else -99
    pops = [f for f in np.flatnonzero((jolt > 12) & (jolt > 6 * np.median(jolt) + 1)) if abs(f + 1 - strike) > 4]
    if pops:
        bad.append("POP  sudden change away from the strike: " + ", ".join(f"f{f + 1} {label[key[int(jolts[:, f].argmax())]]} ({jolt[f]:.0f} cm)" for f in pops))
    if loop:
        rel = X[:, key] - hips[:, None] * [1, 0, 1]
        seam = norm(rel[-1] - rel[0]) * 100
        R.append(f"loop seam: {seam.max():.1f} cm")
        if seam.max() > 1:
            bad.append(f"LOOP POPS  {label[key[int(seam.argmax())]]} is {seam.max():.0f} cm off between the last and first frame")
    for k, f in (events or {}).items():
        R.append(f"event {k}: {ms(f)}")
    if events and {"hit_start", "hit_end"} <= set(events):
        a, z = events["hit_start"], events["hit_end"]
        if (z - a) / fps < .05:
            bad.append(f"HIT WINDOW TOO SHORT  {(z - a) * 1000 / fps:.0f} ms can be skipped on a slow frame; use a range of 50 ms or more")
        if not a - 1 <= peaks[hand] <= z + 1:
            bad.append(f"HIT WINDOW MISSES THE SWING  {hand} is fastest at f{peaks[hand]}, window is f{a}-f{z}")
        if events.get("cancel", z) < z:
            bad.append(f"CANCEL BEFORE THE HIT  cancel is f{events['cancel']}, window is f{a}-f{z}: the attack could be cancelled before it lands")
    return R, bad, (X, M, B, parent, n, fps, weapon)


# ---------- pictures ----------
VIEWS = (("side", -90, 0), ("front 3/4", -35, 8), ("game cam", 180, 18))
H = 230


def painter(data):
    X, M, B, parent, n, fps, weapon = data
    inv, links, tip = {j: k for k, j in B.items()}, [], None
    for j in B.values():                              # nearest mapped ancestor, so twist and helper bones are skipped
        p = parent[j]
        while p >= 0 and p not in inv:
            p = parent[p]
        if p >= 0 and inv[p] != "root":
            links.append((p, j))
    pts = X[:, list(B.values())].reshape(-1, 3)
    if weapon:
        h = B[f"hand_{weapon[0]}"]
        tip = X[:, h] + M[:, h, :3, 2] * weapon[1] / 100
        pts = np.concatenate([pts, tip])
    pts = np.concatenate([pts, pts * [1, 0, 1]])

    def view(az, el):
        a, e = np.radians(az), np.radians(el)
        c = np.array([np.sin(a), 0, np.cos(a)])
        axes = np.stack([np.cross(UP, c), UP * np.cos(e) - c * np.sin(e)])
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
        trail = tip if weapon else X[:, B["hand_r"]]
        if f:
            d.line([o(p) for p in trail[max(0, f - 8):f + 1]], fill="#e5484d", width=2)
        for a, b in links:
            d.line([o(X[f, a]), o(X[f, b])], fill={"_l": "#2f6fdb", "_r": "#e07b00"}.get(inv[b][-2:], "#30343b"), width=4)
        if "head" in B:
            x, y = o(X[f, B["head"]] + UP * .08)
            d.ellipse([x - 8, y - 9, x + 8, y + 9], fill="#30343b")
        if weapon:
            d.line([o(X[f, B[f"hand_{weapon[0]}"]]), o(tip[f])], fill="#7a818c", width=3)
    return view, draw


def pictures(data, out, frames, labels, events):
    n, fps = data[4], data[5]
    view, draw = painter(data)
    vs = [(name, *view(az, el)) for name, az, el in VIEWS]
    cw = max(150, max(w for _, _, w in vs))
    sheet = Image.new("RGB", (70 + cw * len(frames), 34 + H * 3), "white")
    d = ImageDraw.Draw(sheet)
    for r, (name, proj, w) in enumerate(vs):
        d.text((4, 34 + H * r + H // 2), name, fill="#666")
        for c, f in enumerate(frames):
            draw(d, proj, f, 70 + cw * c + (cw - w) // 2, 34 + H * r)
    for c, f in enumerate(frames):
        d.text((74 + cw * c, 4), f"f{f}  {f * 1000 / fps:.0f} ms\n{labels.get(f, '')}", fill="black")
    sheet.save(f"{out}_sheet.png")
    ims = []
    for f in range(n + 1):
        im = Image.new("RGB", (sum(max(w, 150) for _, _, w in vs), H + 22), "white")
        d, x = ImageDraw.Draw(im), 0
        for name, proj, w in vs:
            draw(d, proj, f, x, 22)
            x += max(w, 150)
        tag = "  ".join(k for k, v in events.items() if 0 <= f - v < 3)
        d.text((4, 4), f"f{f}/{n}  {f * 1000 / fps:.0f} ms   {tag}", fill="#c01820" if tag else "black")
        ims.append(im)
    # GIF timing has 10 ms steps, so spread the rounding instead of playing every frame too fast
    edges = np.round(np.arange(n + 2) * 100 / fps).astype(int)
    ims[0].save(f"{out}.gif", save_all=True, append_images=ims[1:], duration=(np.diff(edges) * 10).tolist(), loop=0)


def report(R, bad, notes, out):
    print("\n".join(["MEASURED"] + [f"  {r}" for r in R] + ["", "PROBLEMS" if bad or notes else "PROBLEMS  none found by measurement"]
                    + [f"  {b}" for b in notes + bad] + ["", f"PREVIEW  {out}.gif  {out}_sheet.png"]))


def build(path, outdir, stepped=False):
    clip, chans = read_clip(path)
    Path(outdir).mkdir(parents=True, exist_ok=True)
    out = str(Path(outdir) / (clip["name"] + ("_blocking" if stepped else "")))
    W, P, notes = solve(clip, chans, stepped)
    write_glb(out + ".glb", clip, W, P)
    w, ev = clip.get("weapon"), clip.get("events", {})
    R, bad, data = measure(out + ".glb", clip.get("loop", False), clip.get("fps", 30), ev, w and (w.get("hand", "r"), w.get("length", 90)))
    if stepped:                                       # held poses jump by design, so only pose faults mean anything here
        bad = [b for b in bad if not b.startswith(("POP", "FOOT SLIDE", "ARM LEADS", "EVERYTHING", "HIT WINDOW MISSES"))]
    pictures(data, out, sorted({k["frame"] for k in clip["keys"]}), {k["frame"]: k.get("name", "") for k in clip["keys"]}, ev)
    return R, bad, notes, out


def kimodo_bvh(path, data):
    """Test helper: write a measured clip the way Kimodo does (still Root, travel on Hips, its joint names, no End Sites)."""
    X, M, B, parent, n, fps, _ = data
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
        for c in (c for c, q in enumerate(PARENT) if q == j):
            joint(c)
        out.append("}")

    joint(0)
    out.extend(["MOTION", f"Frames: {n + 1}", f"Frame Time: {1 / fps}"] + [" ".join(map(str, r)) for r in rows])
    Path(path).write_text("\n".join(out))


def selftest():
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        clip = {"name": "t", "length": 20, "fps": 30, "weapon": {"hand": "r", "length": 90, "offhand": 20}, "events": {"hit_start": 9, "hit_end": 10}, "keys": [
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
        _, _, (X2, M2, B2, _, n2, fps2, _) = measure(tmp / "kimodo.bvh")
        assert (n2, fps2, set(B2)) == (20, 30, set(B)), (n2, fps2, set(B) ^ set(B2))
        for b in set(B) - {"root"}:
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
        assert np.allclose(M[10, B["hand_r"], :3, 2], FWD, atol=.02), "blade should point forward at frame 10"
        assert np.allclose(norm(X[:, B["hand_r"]] - X[:, B["hand_l"]]) * 100, 20, atol=.5), "off hand must stay on the grip"
        assert np.allclose(rot(np.array([[30., 0, 0]]))[0] @ UP, [0, np.cos(np.pi / 6), .5]), "lean goes forward"
        assert (rot(np.array([[0., 0, 30]]))[0] @ FWD)[0] < 0, "turn goes right"
        assert (rot(np.array([[0., 30, 0]]))[0] @ UP)[0] < 0, "tilt goes right"
        c = curve({0: ([0], "smooth"), 5: ([10], "smooth"), 9: ([10], "smooth")}, 9, False)
        assert c.max() <= 10 + 1e-9, "smooth must not overshoot"
        assert not any("ARM ONLY" in b for b in bad), bad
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
    print("selftest ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("build", "check", "selftest"))
    ap.add_argument("file", nargs="?")
    ap.add_argument("-o", default=".", help="output folder")
    ap.add_argument("--stepped", action="store_true", help="build only: blocking pass, hold each pose with no in-betweens")
    ap.add_argument("--loop", action="store_true", help="check only: the clip is meant to cycle")
    ap.add_argument("--weapon", help="check only: hand:length_cm, e.g. r:90 (only for clips made by 'build')")
    ap.add_argument("--fps", type=int, help="check only: rate to sample at (default: 30, or the rate of a .bvh)")
    a = ap.parse_args()
    if a.cmd == "selftest":
        selftest()
    elif not a.file:
        ap.error("give a file")
    elif a.cmd == "build":
        report(*build(a.file, a.o, a.stepped))
    else:
        w = a.weapon and (a.weapon.split(":")[0], float(a.weapon.split(":")[1]))
        R, bad, data = measure(a.file, a.loop, a.fps, weapon=w)
        Path(a.o).mkdir(parents=True, exist_ok=True)
        out = str(Path(a.o) / Path(a.file).stem)
        pictures(data, out, sorted({round(i * data[4] / 9) for i in range(10)}), {}, {})
        report(R, bad, [], out)
