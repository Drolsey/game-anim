"""Puts clips of this set straight onto a character in Unreal Engine. It writes an Animation Sequence on the character's own skeleton,
with the wrists, fists and feet of the clip: no import, no IK Rig, no Retargeter.

It runs inside the Unreal editor, with the Python Editor Script Plugin on. In the console at the bottom, with full paths:
  py "C:/game-anim/scripts/to_unreal.py" "C:/clips/cross_punch.glb" --mesh /Game/Characters/Hero/SKM_Hero --to /Game/Anim/Combat
Or without opening the editor:
  UnrealEditor-Cmd.exe C:/Game/Game.uproject -run=pythonscript -script="C:/game-anim/scripts/to_unreal.py C:/clips/*.glb --mesh /Game/... --to /Game/..."

  --prefix AS_       goes in front of the names, which are those of the files
  --export C:/out    also writes each new sequence as .glb, to measure it with motion.py check

The character needs the bone names of Unreal's own mannequins (Manny, Quinn, UEFN, UE4, MetaHuman). For any other skeleton use the
IK Retargeter: references/unreal.md.
"""
import glob
import json
import math
import os
import re
import struct
import sys

import unreal

# A character in Unreal looks along Y, X points to its left and Z up. Centimetres.
FRONT, UP = (0, 1, 0), (0, 0, 1)
FINGERS = ("index", "middle", "ring", "pinky")
THUMB = (.72, .62, -.31)                                  # how the thumb points in our T-pose: out along the arm, to the front, down
HIPS, LEG, ANKLE, BALL, HEEL = 96, 87, 9, 14, -5          # of our own skeleton: height of the hips, hip to ankle, ankle to floor, ankle to ball and to heel
AIR = 3, 20                                               # cm under the sole: up to here a foot belongs to the floor, from here on to the leg
SPINE, NECK = ("pelvis", "spine_01", "spine_02", "spine_03"), ("spine_03", "neck_01", "head")
LIMBS = ("clavicle", "upperarm", "lowerarm", "hand", "thigh", "calf", "foot", "ball")
MARK = "game-anim"                                        # the metadata tag of a sequence that this script made, and so may write over
LINES = []                                                # what was said since the last report
COPIES = {"ik_foot_l": "foot_l", "ik_foot_r": "foot_r", "ik_hand_gun": "hand_r", "ik_hand_l": "hand_l", "ik_hand_r": "hand_r"}     # helper bones of the mannequins


class Stop(Exception):
    pass


# ---------- a little vector maths: Unreal's Python comes without numpy ----------
def add(a, b, k=1):
    return tuple(x + y * k for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def unit(v):
    size = math.sqrt(dot(v, v))
    return tuple(x / size for x in v) if size > 1e-9 else v


def mul(a, b):
    """first turn b, then turn a"""
    v = add(add(cross(a, b), a[:3], b[3]), b[:3], a[3])
    return *v, a[3] * b[3] - dot(a[:3], b[:3])


def inv(q):
    return -q[0], -q[1], -q[2], q[3]


def turn(q, v):
    t = cross(q[:3], v)
    return add(add(v, t, 2 * q[3]), cross(q[:3], t), 2)


def between(a, b):
    """the shortest turn from one direction to another"""
    a, b = unit(a), unit(b)
    if dot(a, b) < -.9999:
        return *unit(cross(a, (1, 0, 0) if abs(a[0]) < .9 else (0, 1, 0))), 0
    return unit((*cross(a, b), 1 + dot(a, b)))


def axes(main, side):
    """the turn of something whose first axis points along main and whose second axis points towards side"""
    main = unit(main)
    side = unit(add(side, main, -dot(side, main)))
    first = between((1, 0, 0), main)
    now = turn(first, (0, 1, 0))
    angle = math.atan2(dot(cross(now, side), main), dot(now, side)) / 2
    return mul((*(x * math.sin(angle) for x in main), math.cos(angle)), first)


def mix(a, b, t):
    """t of the way from turn a to turn b"""
    b = b if dot(a, b) >= 0 else tuple(-x for x in b)
    angle = math.acos(min(1, dot(a, b)))
    if angle < 1e-4:
        return unit(add(a, add(b, a, -1), t))
    return tuple((x * math.sin((1 - t) * angle) + y * math.sin(t * angle)) / math.sin(angle) for x, y in zip(a, b))


# ---------- the clip ----------
def read(path):
    """A .glb of this set -> its fps, and per bone and frame how far it has turned from the T-pose and where it is, in Unreal's axes."""
    raw = open(path, "rb").read()
    size = struct.unpack_from("<I", raw, 12)[0] if raw[:4] == b"glTF" else 0
    doc = json.loads(raw[20:20 + size]) if size else {}
    if "game-anim" not in doc.get("asset", {}).get("generator", ""):
        raise Stop(f"{path} is not a .glb of motion.py or kimodo.py. Import it and use the IK Retargeter instead: references/unreal.md")

    def numbers(i):
        a = doc["accessors"][i]
        wide = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
        flat = struct.unpack_from(f"<{a['count'] * wide}f", raw, 28 + size + doc["bufferViews"][a["bufferView"]].get("byteOffset", 0))
        return [flat[k:k + wide] for k in range(0, len(flat), wide)]

    nodes, anim = doc["nodes"], doc["animations"][0]
    parent = {c: i for i, nd in enumerate(nodes) for c in nd.get("children", [])}
    tracks = {(c["target"]["node"], c["target"]["path"]): numbers(anim["samplers"][c["sampler"]]["output"]) for c in anim["channels"]}
    times = numbers(anim["samplers"][0]["input"])
    n, turns, places = len(times), {}, {}
    for i, nd in enumerate(nodes):                        # parents come first in these files
        if (i, "rotation") not in tracks:
            continue
        x, y, z = nd.get("translation", (0, 0, 0))
        spot = [(p[0] * 100, p[2] * 100, p[1] * 100) for p in tracks.get((i, "translation"), [(x, y, z)] * n)]
        own = [(-q[0], -q[2], -q[1], q[3]) for q in tracks[i, "rotation"]]
        up = nodes[parent[i]]["name"] if i in parent else None
        turns[nd["name"]] = [mul(a, b) for a, b in zip(turns[up], own)] if up else own
        places[nd["name"]] = [add(p, turn(q, s)) for p, q, s in zip(places[up], turns[up], spot)] if up else spot
    return round((n - 1) / times[-1][0]), turns, places


# ---------- the character ----------
def rest_of(seq, mesh):
    """bone -> parent, place, turn and local place in the character's own rest pose. Parents first."""
    poses, options = unreal.AnimPoseExtensions, unreal.AnimPoseEvaluationOptions()
    options.set_editor_property("optional_skeletal_mesh", mesh)
    pose, rest = poses.get_anim_pose_at_frame(seq, 0, options), {}
    for name in poses.get_bone_names(pose):
        world, local = (poses.get_ref_bone_pose(pose, name, space) for space in (unreal.AnimPoseSpaces.WORLD, unreal.AnimPoseSpaces.LOCAL))
        path = [str(b) for b in unreal.AnimationLibrary.find_bone_path_to_root(seq, name)]
        rest[str(name)] = path[1] if len(path) > 1 else None, xyz(world.translation), xyz(world.rotation), xyz(local.translation)
    missing = [b for b in ["root", "pelvis", "spine_01", "neck_01", "head"] + [f"{b}_{s}" for b in LIMBS for s in "lr"] if b not in rest]
    if missing:
        raise Stop(f"{mesh.get_name()} has no bone {', '.join(missing[:4])}. This script knows the bone names of Unreal's mannequins. "
                   "For another skeleton use the IK Retargeter: references/unreal.md")
    return rest


def xyz(v):
    return (v.x, v.y, v.z, v.w) if hasattr(v, "w") else (v.x, v.y, v.z)


def fit(rest):
    """For every bone the turn that takes it from its place in the character's rest pose to our T-pose: arms out, palms down, fingers straight."""
    at, fix = lambda b: rest[b][1], {}
    if at("ball_l")[1] - at("foot_l")[1] < 5 or at("hand_l")[0] < 5:
        raise Stop("in its rest pose this character does not look along the Y axis, as Unreal's mannequins do. Use the IK Retargeter")
    way = lambda a, b: add(at(b), at(a), -1)
    for s, k in ("l", 1), ("r", -1):
        out = (k, 0, 0)
        fix[f"upperarm_{s}"] = mul(axes(out, FRONT), inv(axes(way(f"upperarm_{s}", f"lowerarm_{s}"), way(f"lowerarm_{s}", f"hand_{s}"))))
        fix[f"lowerarm_{s}"] = mul(axes(out, FRONT), inv(axes(way(f"lowerarm_{s}", f"hand_{s}"), way(f"lowerarm_{s}", f"upperarm_{s}"))))
        fix[f"thigh_{s}"] = mul(axes((0, 0, -1), FRONT), inv(axes(way(f"thigh_{s}", f"calf_{s}"), FRONT)))
        fix[f"calf_{s}"] = mul(axes((0, 0, -1), FRONT), inv(axes(way(f"calf_{s}", f"foot_{s}"), FRONT)))
        x, y, _ = way(f"foot_{s}", f"ball_{s}")
        fix[f"foot_{s}"] = fix[f"ball_{s}"] = mul(axes(FRONT, UP), inv(axes((x, y, 0), UP)))
        if any(f"{f}_01_{s}" not in rest for f in ("index", "middle", "pinky")):       # a hand without fingers
            fix[f"hand_{s}"] = mul(axes(out, FRONT), inv(axes(way(f"lowerarm_{s}", f"hand_{s}"), FRONT)))
            continue
        thumb_side = way(f"pinky_01_{s}", f"index_01_{s}")
        fix[f"hand_{s}"] = fix[f"weapon_{s}"] = mul(axes(out, FRONT), inv(axes(way(f"hand_{s}", f"middle_01_{s}"), thumb_side)))
        for f in FINGERS + ("thumb",):
            for j in 1, 2, 3:
                b = f"{f}_0{j}_{s}"
                if f"{f}_03_{s}" not in rest:
                    continue
                if j < 3:
                    d = way(b, f"{f}_0{j + 1}_{s}")
                else:                                     # the last bone has no end, but it points the way the one before it does
                    before = f"{f}_02_{s}"
                    d = turn(mul(rest[b][2], inv(rest[before][2])), way(before, b))
                ours, side = (out, FRONT), thumb_side
                if f == "thumb":
                    thumb = (THUMB[0] * k, *THUMB[1:])
                    ours, side = (thumb, cross(thumb, (0, -k, 0))), cross(way(f"thumb_01_{s}", f"thumb_02_{s}"), tuple(-k * x for x in thumb_side))
                fix[b] = mul(axes(*ours), inv(axes(d, side)))
    return fix


def along(chain, turns, share):
    """the turn at this share of a chain of our bones"""
    at = share * (len(chain) - 1)
    i = min(int(at), len(chain) - 2)
    return mix(turns[chain[i]], turns[chain[i + 1]], at - i)


def bend(P, D, a, b, c, goal, fold):
    """Turns a and b so that c gets to its goal. The joint between them stays on its side: where it stands now or, on a limb that is nearly straight, where this one would fold to."""
    upper, lower = (math.dist(P[p], P[q]) for p, q in ((a, b), (b, c)))
    first, second = add(P[b], P[a], -1), add(P[c], P[b], -1)
    was, way = unit(add(P[c], P[a], -1)), unit(add(goal, P[a], -1))
    off = add(first, was, -dot(first, was))               # how far the joint stands off the line from a to c, and on which side
    off = add(off, fold, max(4 - math.sqrt(dot(off, off)), 0))
    side = turn(between(was, way), off)
    side = unit(add(side, way, -dot(side, way)))
    far = min(max(math.dist(goal, P[a]), abs(upper - lower) + .1), (upper + lower) * .9995)
    x = (upper ** 2 + far ** 2 - lower ** 2) / (2 * far)
    middle = add(add(P[a], way, x), side, math.sqrt(max(upper ** 2 - x ** 2, 0)))
    end = add(P[a], way, far)
    D[a] = mul(mul(axes(add(middle, P[a], -1), side), inv(axes(first, off))), D[a])
    D[b] = mul(mul(axes(add(end, middle, -1), side), inv(axes(second, off))), D[b])
    P[b], P[c] = middle, end


def grip_of(turns, places):
    """The hand that holds on to the weapon of the other one: (main hand, other hand, cm further down the handle), or None"""
    for main, other in "rl", "lr":
        down = [turn(inv(turns[f"weapon_{main}"][f]), add(places[f"hand_{other}"][f], places[f"hand_{main}"][f], -1)) for f in range(len(turns["root"]))]
        middle = [sum(x) / len(down) for x in zip(*down)]
        if max(math.dist(d, middle) for d in down) < 1.5 and 4 < -middle[1] < 60 and abs(middle[0]) + abs(middle[2]) < 4:
            return main, other, -middle[1]
    return None


def put_on(turns, places, rest):
    """Per frame, for every bone of the character: how far it is turned from its own rest pose, and where it is."""
    at, fix = lambda b: rest[b][1], fit(rest)
    size = (math.dist(at("thigh_l"), at("calf_l")) + math.dist(at("calf_l"), at("foot_l"))) / LEG
    lift = (0, at("pelvis")[1], at("pelvis")[2] - HIPS * size)
    chains = {b: (SPINE, i / len(spine)) for spine in [sorted(b for b in rest if re.fullmatch(r"spine_\d+", b))] for i, b in enumerate(spine, 1)}
    neck = sorted(b for b in rest if re.fullmatch(r"neck_\d+", b)) + ["head"]
    chains |= {b: (NECK, i / len(neck)) for i, b in enumerate(neck, 1)}
    both, frames, fist = grip_of(turns, places) if "weapon_r" in turns else None, [], {}
    for s in "lr":                                        # the middle of a closed hand, where a handle goes through
        if all(f"{f}_01_{s}" in rest for f in FINGERS):
            knuckles = [at(f"{f}_01_{s}") for f in FINGERS]
            f = unit(add(at(f"middle_01_{s}"), at(f"hand_{s}"), -1))
            palm = unit(cross(f, add(knuckles[0], knuckles[3], -1)))
            palm = palm if dot(palm, add(at(f"middle_03_{s}"), at(f"middle_01_{s}"), -1)) > 0 else tuple(-x for x in palm)
            fist[s] = add(add(add(tuple(sum(x) / 4 for x in zip(*knuckles)), at(f"hand_{s}"), -1), palm, 2.7), f, -.6)
    for i in range(len(turns["root"])):
        now, D, P = {b: t[i] for b, t in turns.items()}, {}, {}
        for b, (up, *_) in rest.items():
            if b in chains:
                D[b] = along(chains[b][0], now, chains[b][1])
            elif b in now:
                D[b] = mul(now[b], fix[b]) if b in fix else now[b]
            else:
                D[b] = D[up] if up else now["root"]       # twist, palm and helper bones go along with the bone they hang on
            P[b] = add(P[up], turn(D[up], add(at(b), at(up), -1))) if up else at(b)
            if b in ("root", "pelvis"):
                P[b] = add(tuple(x * size for x in places[b][i]), lift if b == "pelvis" else at(b))
        for s in "lr":                                    # a foot on the floor goes where the clip has it, sole down
            foot, ball = f"foot_{s}", add(at(f"ball_{s}"), at(f"foot_{s}"), -1)
            soles = []
            for ours, theirs in ((BALL, (ball[0], ball[1], -at(foot)[2])), (HEEL, (0, HEEL * size, -at(foot)[2]))):
                spot = add(places[foot][i], turn(now[foot], (0, ours, -ANKLE)))
                soles.append((spot[2], add(tuple(x * size for x in spot), turn(D[foot], theirs), -1)))
            low = min(max((soles[1][0] - soles[0][0]) / 3 + 1, 0), 1)                  # 1: the foot stands on its ball, also when it is flat, 0: on its heel
            goal = add(soles[1][1], add(soles[0][1], soles[1][1], -1), low)
            # Up in the air the leg keeps the turns of the clip instead. Hips sit differently on every body, and a kick that has to end on one spot stays bent.
            air = min(max((min(soles[0][0], soles[1][0]) - AIR[0]) / (AIR[1] - AIR[0]), 0), 1)
            if air < 1:
                goal = add(goal, add(P[foot], goal, -1), air * air * (3 - 2 * air))
                bend(P, D, f"thigh_{s}", f"calf_{s}", foot, goal, turn(now[f"thigh_{s}"], FRONT))
        if both and len(fist) == 2:                       # the second hand stays on the handle
            main, other, down = both
            grip = add(add(P[f"hand_{main}"], turn(D[f"hand_{main}"], fist[main])), turn(now[f"weapon_{main}"], FRONT), -down * size)
            bend(P, D, f"upperarm_{other}", f"lowerarm_{other}", f"hand_{other}", add(grip, turn(D[f"hand_{other}"], fist[other]), -1), turn(now[f"upperarm_{other}"], (0, -1, 0)))
        for b, (up, *_) in rest.items():                  # once more down the chains, now that the arms and legs have moved
            if up and b != "pelvis":
                if b not in now and b not in chains:
                    D[b] = D[up]
                P[b] = add(P[up], turn(D[up], add(at(b), at(up), -1)))
                if b[:-1] == "weapon_" and b[-1] in fist:
                    P[b] = add(P[f"hand_{b[-1]}"], turn(D[f"hand_{b[-1]}"], fist[b[-1]]))
        for b, of in COPIES.items():
            if b in rest:
                D[b], P[b] = D[of], add(P[of], turn(D[of], add(at(b), at(of), -1)))
        frames.append((D, P))
    return frames, size


# ---------- into the project ----------
def sequence(folder, name, mesh, fps):
    """the Animation Sequence of this name, if this script made it, or a new one"""
    target, assets, skeleton = f"{folder}/{name}", unreal.EditorAssetLibrary, mesh.get_editor_property("skeleton")
    if assets.does_asset_exist(target):
        seq = unreal.load_asset(target)
        if not isinstance(seq, unreal.AnimSequence) or str(assets.get_metadata_tag(seq, MARK)) != "yes" or seq.get_editor_property("skeleton") != skeleton:
            raise Stop(f"{target} exists already, and this script did not make it for this skeleton. It stays as it is. Choose another folder or a --prefix")
        rate = re.search(r"Numerator=(\d+),Denominator=(\d+)", seq.get_editor_property("platform_target_frame_rate").export_text())
        if int(rate[1]) != fps * int(rate[2]):
            raise Stop(f"{target} exists already and plays at {int(rate[1]) / int(rate[2]):g} fps, this clip has {fps}. A script cannot change that. "
                       "Delete the old one, or choose a --prefix")
        return seq
    # A new sequence plays at the frame rate of the project, 30 as a rule, whatever is written into it: a clip of 60 fps would lose every second frame,
    # and Unreal crashes if the length does not fit. So the project gets the rate of the clip for this moment. In memory only, nothing is saved.
    settings = unreal.get_default_object(unreal.AnimationSettings)
    usual = settings.get_editor_property("default_frame_rate")
    usual = unreal.FrameRate(usual.numerator, usual.denominator)
    settings.set_editor_property("default_frame_rate", unreal.FrameRate(fps, 1))
    try:
        factory = unreal.AnimSequenceFactory()
        factory.set_editor_property("target_skeleton", skeleton)
        factory.set_editor_property("preview_skeletal_mesh", mesh)
        seq = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.AnimSequence, factory)
        if not seq:
            raise Stop(f"Unreal could not make {target}. Is {folder} a folder of this project?")
        assets.set_metadata_tag(seq, MARK, "yes")
        return seq
    finally:
        settings.set_editor_property("default_frame_rate", usual)


def write(path, mesh, folder, prefix="", export=None):
    fps, turns, places = read(path)
    name = prefix + re.sub(r"\W", "_", os.path.splitext(os.path.basename(path))[0])
    folder, assets = folder.rstrip("/"), unreal.EditorAssetLibrary
    new = not assets.does_asset_exist(f"{folder}/{name}")
    seq = sequence(folder, name, mesh, fps)
    try:
        rest = rest_of(seq, mesh)
        frames, size = put_on(turns, places, rest)
    except Stop:                                          # not a character for this script: leave nothing behind
        if new:
            assets.delete_asset(f"{folder}/{name}")
        raise
    driven = [b for b in rest if b in turns or b in COPIES or re.fullmatch(r"(spine|neck)_\d+", b)]
    keys, whole = {}, []
    for D, P in frames:
        G = {b: mul(D[b], rest[b][2]) for b in rest}
        whole.append((G, P))
        for b in driven:
            up = rest[b][0]
            q = mul(inv(G[up]), G[b]) if up else G[b]
            p = turn(inv(G[up]), add(P[b], P[up], -1)) if b == "pelvis" or b in COPIES or "weapon" in b else rest[b][3] if up else P[b]
            row = keys.setdefault(b, ([], []))
            row[0].append(p)
            row[1].append(q if not row[1] or dot(q, row[1][-1]) >= 0 else tuple(-x for x in q))
    control, n = seq.get_editor_property("controller"), len(frames)
    control.open_bracket("game-anim", False)
    control.remove_all_bone_tracks(False)
    control.set_frame_rate(unreal.FrameRate(fps, 1), False)
    control.set_number_of_frames(unreal.FrameNumber(n - 1), False)
    for b in driven:                                      # the root comes first in every skeleton. Unreal needs that to find its movement
        control.add_bone_curve(b, False)
        control.set_bone_track_keys(b, [unreal.Vector(*p) for p in keys[b][0]], [unreal.Quat(*q) for q in keys[b][1]], [unreal.Vector(1, 1, 1)] * n, False)
    control.close_bracket(False)
    root = keys["root"]
    moves = max(math.dist(p, root[0][0]) for p in root[0]) > 1 or min(abs(dot(q, root[1][0])) for q in root[1]) < .9999
    seq.set_editor_property("enable_root_motion", moves)
    # Several characters can share a skeleton, as Manny and Quinn do. Unreal fits a sequence to the one that plays it, and for that it has to know
    # whose proportions the keys have. Without this it takes those of the skeleton, and Quinn stood 4 to 6 cm off.
    seq.set_editor_property("retarget_source_asset", mesh)
    saved = assets.save_loaded_asset(seq, False)

    cm = deg = 0                                          # read it back out of Unreal
    options = unreal.AnimPoseEvaluationOptions()
    options.set_editor_property("optional_skeletal_mesh", mesh)
    for i in sorted({0, n // 4, n // 2, 3 * n // 4, n - 1}):
        pose = unreal.AnimPoseExtensions.get_anim_pose_at_frame(seq, i, options)
        for b in driven:
            t = unreal.AnimPoseExtensions.get_bone_pose(pose, b, unreal.AnimPoseSpaces.WORLD)
            cm = max(cm, math.dist(xyz(t.translation), whole[i][1][b]))
            deg = max(deg, 2 * math.degrees(math.acos(min(1, abs(dot(unit(xyz(t.rotation)), whole[i][0][b]))))))
    end = add(places["root"][-1], places["root"][0], -1)
    say(f"WROTE  {folder}/{name}: {n - 1} frames at {fps} fps on {mesh.get_name()}, " + (f"root motion on ({end[1] * size:.0f} cm to the front)" if moves else "it stays on the spot"))
    say(f"  read back: at most {cm:.2f} cm and {deg:.1f} degrees from the clip" + ("" if cm < .5 and deg < 1 else ". THAT IS TOO MUCH, look at it before you use it"))
    if not saved:
        say("  NOT SAVED. Unreal could not write the file. Is it read-only, or is it checked out by someone else?")
    if "index_01_l" not in turns:
        say("  this clip was made before version 1.5 and has no fingers. Build it again with the newest motion.py")
    if export:
        write_glb(seq, os.path.join(export, name + ".glb"))
    return seq


def write_glb(seq, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    options = unreal.GLTFExportOptions()
    for key, value in {"export_preview_mesh": True, "export_vertex_skin_weights": True, "export_animation_sequences": True, "export_proxy_materials": False,
                       "bake_material_inputs": unreal.GLTFMaterialBakeMode.DISABLED, "texture_image_format": unreal.GLTFTextureImageFormat.NONE}.items():
        options.set_editor_property(key, value)
    old = os.path.getmtime(path) if os.path.exists(path) else 0
    unreal.GLTFExporter.export_to_gltf(seq, path, options, set())
    there = os.path.exists(path) and os.path.getmtime(path) > old
    say(f"  exported: {path}" if there else f"  NOT EXPORTED: Unreal wrote no {path}")
    return there


def say(text, log=unreal.log):
    LINES.append(text)
    log(text)


def report(args):
    """The same as main, for a connected model that cannot see the Output Log: gives back what was written there."""
    LINES.clear()
    main(args)
    return "\n".join(LINES)


def main(args):
    files, given = [], {"--prefix": ""}
    args = list(args)
    while args:
        a = args.pop(0)
        if a in ("--mesh", "--to", "--prefix", "--export"):
            given[a] = args.pop(0) if args else ""
        else:
            files += sorted(glob.glob(a)) or [a]
    done = []
    try:
        if not files or not given.get("--mesh") or not given.get("--to"):
            raise Stop("give it one or more .glb files, --mesh /Game/.../SKM_Name and --to /Game/Folder")
        if not given["--to"].startswith("/"):
            raise Stop(f"--to {given['--to']} is not a folder of the project. It starts with /Game/")
        mesh = unreal.load_asset(re.sub(r"^.*'(.*)'$", r"\1", given["--mesh"]))   # Copy Reference in Unreal gives SkeletalMesh'/Game/...'
        if not isinstance(mesh, unreal.SkeletalMesh):
            raise Stop(f"{given['--mesh']} is not a skeletal mesh")
        for f in files:
            if not os.path.isfile(f):
                raise Stop(f"there is no file {f}. Give the full path")
            done.append(write(f, mesh, given["--to"], given["--prefix"], given.get("--export")))
    except Stop as why:
        say(f"NOT DONE: {why}", unreal.log_error)
    return done


if __name__ == "__main__":
    main(sys.argv[1:])
