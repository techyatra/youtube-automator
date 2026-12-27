"""A daylight test shot: an original young left-handed batter lofting the ball.

    blender -b -P scripts/blender/batter_shot.py -- OUT_DIR [--stills 0,45,75] [--res 1080x1920]

Needs Blender with the MPFB add-on and the MakeHuman system assets (CC0). The player is
generated from MakeHuman's generic sliders; he is not modelled on any real person.
The camera looks along +Y; the bowler is at -X.
"""

import argparse
import math
import random
import sys
import time
from pathlib import Path

import addon_utils
import bpy
from mathutils import Matrix, Vector

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--stills", default="")
ap.add_argument("--res", default="1080x1920")
args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
OUT = Path(args.out)
OUT.mkdir(parents=True, exist_ok=True)
FPS, FRAMES = 30, 150
rnd = random.Random(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
addon_utils.enable("bl_ext.blender_org.mpfb", default_set=True)
from bl_ext.blender_org.mpfb.services.humanservice import HumanService  # noqa: E402
from bl_ext.blender_org.mpfb.services.locationservice import LocationService  # noqa: E402
from bl_ext.blender_org.mpfb.services.targetservice import TargetService  # noqa: E402

scene = bpy.context.scene
DATA = Path(LocationService.get_user_data())


# ---------------------------------------------------------------- materials and shapes
def mat(name, color, rough=0.55, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_fake_user = True
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*[c ** 2.2 for c in color], 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m


JERSEY = mat("jersey", (0.98, 0.45, 0.08), 0.7)
TROUSERS = mat("trousers", (0.97, 0.97, 0.95), 0.75)
WHITE = mat("white", (0.96, 0.96, 0.97), 0.45)
NAVY = mat("navy", (0.05, 0.16, 0.45), 0.22, 0.25)
STEEL = mat("steel", (0.78, 0.8, 0.84), 0.3, 0.8)
WOOD = mat("wood", (0.87, 0.68, 0.4), 0.4)
GRIP = mat("grip", (0.1, 0.2, 0.5), 0.7)
BALL = mat("ball", (0.8, 0.06, 0.08), 0.25)
SEAM = mat("seam", (0.95, 0.92, 0.82), 0.5)


def link(obj, parent=None):
    scene.collection.objects.link(obj)
    if parent:
        obj.parent = parent
    return obj


def mesh_obj(name, verts, faces, material, parent=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.materials.append(material)
    for p in me.polygons:
        p.use_smooth = smooth
    return link(bpy.data.objects.new(name, me), parent)


def empty(name, parent=None):
    return link(bpy.data.objects.new(name, None), parent)


def box(name, size, loc, material, parent=None, bevel=0.0):
    x, y, z = (s / 2 for s in size)
    v = [(sx * x, sy * y, sz * z) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    o = mesh_obj(name, v, f, material, parent, smooth=bevel > 0)
    o.location = loc
    if bevel:
        mod = o.modifiers.new("b", "BEVEL")
        mod.width, mod.segments = bevel, 4
    return o


def tube(name, points, radius, material, parent=None):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = "3D", radius, 4, True
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for i, p in enumerate(points):
        sp.points[i].co = (*p, 1)
    cu.materials.append(material)
    return link(bpy.data.objects.new(name, cu), parent)


def ellipsoid(name, radii, loc, material, parent=None, cut=None, n=32):
    """A smooth ellipsoid; cut keeps only the part above that fraction of its height (-1..1)."""
    rows = n // 2
    verts, faces = [], []
    low = -1.0 if cut is None else cut
    for r in range(rows + 1):
        phi = math.asin(low + (1 - low) * r / rows)
        for c in range(n):
            th = 2 * math.pi * c / n
            verts.append((radii[0] * math.cos(phi) * math.cos(th), radii[1] * math.cos(phi) * math.sin(th), radii[2] * math.sin(phi)))
    for r in range(rows):
        for c in range(n):
            a, b = r * n + c, r * n + (c + 1) % n
            faces.append((a, b, b + n, a + n))
    o = mesh_obj(name, verts, faces, material, parent)
    o.location = loc
    return o


# ---------------------------------------------------------------- the player
info = TargetService.get_default_macro_info_dict()
info.update(gender=1.0, age=0.5, muscle=0.68, weight=0.47, height=0.55, proportions=0.75)
info["race"] = {"asian": 0.6, "caucasian": 0.4, "african": 0.0}
body = HumanService.create_human(macro_detail_dict=info, feet_on_ground=True, scale=0.1)
rig = HumanService.add_builtin_rig(body, "game_engine")
HumanService.set_character_skin(str(DATA / "skins/young_asian_male/young_asian_male.mhmat"), body, skin_type="GAMEENGINE")
clothes = {}
for kind, name, kind_name in [("clothes", "male_casualsuit04", "Clothes"), ("clothes", "shoes01", "Clothes"),
                              ("hair", "short02", "Hair"), ("eyes", "high-poly", "Eyes"), ("eyebrows", "eyebrow001", "Eyebrows")]:
    f = next((DATA / kind / name).glob("*.mhclo"), None)
    if f:
        clothes[name] = HumanService.add_mhclo_asset(str(f), body, asset_type=kind_name, material_type="GAMEENGINE")
bpy.context.view_layer.update()


def paint(obj, chooser, materials):
    obj.data.materials.clear()
    for m in materials:
        obj.data.materials.append(m)
    for p in obj.data.polygons:
        p.material_index = chooser(obj.matrix_world @ p.center)


bones = rig.data.bones
waist = (rig.matrix_world @ bones["pelvis"].head_local).z + 0.07
paint(clothes["male_casualsuit04"], lambda c: 1 if c.z < waist else 0, [JERSEY, TROUSERS])
paint(clothes["shoes01"], lambda c: 0, [WHITE])
height = max((body.matrix_world @ Vector(c)).z for c in body.bound_box)
head_rest = rig.matrix_world @ bones["head"].head_local
ARM = [bones["upperarm_r"].length + bones["lowerarm_r"].length, bones["upperarm_l"].length + bones["lowerarm_l"].length]
print(f"[player] height {height:.2f} m, arm {ARM[0]:.2f} m, pelvis {waist - 0.07:.2f} m")

# Arms and legs follow targets; the joint bends towards a pole.
targets = {}
for name, bone in [("hand_r", "lowerarm_r"), ("hand_l", "lowerarm_l"), ("foot_r", "calf_r"), ("foot_l", "calf_l")]:
    t, pole = empty("t_" + name), empty("p_" + name)
    c = rig.pose.bones[bone].constraints.new("IK")
    c.target, c.pole_target, c.chain_count, c.use_stretch = t, pole, 2, False
    targets[name] = (t, pole, c, bone)


def pole_angle(bone, pole_at):
    """The IK pole angle that keeps a bone's rest bend pointing at the pole."""
    pb = rig.pose.bones[bone]
    root, tip = pb.parent.bone, pb.bone
    x_axis = root.matrix_local.to_3x3().col[0]
    normal = (tip.tail_local - root.head_local).cross(pole_at - root.head_local)
    projected = normal.cross(root.tail_local - root.head_local)
    angle = x_axis.angle(projected)
    if x_axis.cross(projected).angle(root.tail_local - root.head_local) < 1:
        angle = -angle
    return angle


for name, (t, pole, c, bone) in targets.items():
    mid = rig.pose.bones[bone].bone.head_local
    bend = Vector((0, 0.6, 0)) if name.startswith("hand") else Vector((0, -0.6, 0))
    c.pole_angle = pole_angle(bone, mid + bend)

# ---------------------------------------------------------------- kit
bat = empty("bat")
tube("handle", [(0, 0, -0.09), (0, 0, 0.21)], 0.019, GRIP, bat)
outline = [(-0.02, 0.2), (0.02, 0.2), (0.054, 0.29), (0.054, 0.77), (0.035, 0.81), (-0.035, 0.81), (-0.054, 0.77), (-0.054, 0.29)]
n = len(outline)
verts = [(x, y, z) for y in (-0.022, 0.022) for x, z in outline]
faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, i + n, (i + 1) % n + n, (i + 1) % n) for i in range(n)]
blade = mesh_obj("blade", verts, faces, WOOD, bat, smooth=False)
bev = blade.modifiers.new("b", "BEVEL")
bev.width, bev.segments = 0.012, 3

gloves = []
for i in range(2):
    g = empty(f"glove{i}", bat)
    g.location = (0, 0, 0.0 if i == 0 else 0.105)
    ellipsoid("palm", (0.056, 0.052, 0.052), (0, 0.012, 0), WHITE, g)
    for k in range(4):
        z = -0.036 + k * 0.024
        tube("finger", [(0.05 * math.cos(a), 0.05 * math.sin(a) - 0.004, z) for a in [math.radians(d) for d in range(150, 391, 24)]], 0.014, WHITE, g)
    tube("cuff", [(0, 0.035, 0.0), (0, 0.095, 0.0)], 0.036, NAVY, g)
    gloves.append(g)

helmet = empty("helmet")
ellipsoid("dome", (0.125, 0.14, 0.12), (0, 0.012, 0.09), NAVY, helmet, cut=-0.08)
box("brim", (0.15, 0.085, 0.014), (0, -0.145, 0.078), NAVY, helmet, bevel=0.006)
for z, w in [(0.022, 0.108), (-0.012, 0.104), (-0.046, 0.09)]:
    tube("grill", [(w * math.sin(a), -0.035 - 0.115 * math.cos(a), z) for a in [math.radians(d) for d in range(-95, 96, 12)]], 0.0055, STEEL, helmet)
for x in (-0.108, 0.108):
    ellipsoid("ear", (0.022, 0.062, 0.075), (x, 0.01, 0.035), NAVY, helmet)
    tube("strut", [(x * 0.96, -0.05, 0.07), (x * 0.94, -0.048, -0.05)], 0.005, STEEL, helmet)

pads = []
for side in "rl":
    p = empty("pad_" + side)
    for k in range(-2, 3):
        x = k * 0.037
        tube("cane", [(x, -0.082 + abs(k) * 0.012, -0.24), (x, -0.092 + abs(k) * 0.013, 0.0), (x, -0.082 + abs(k) * 0.012, 0.19)], 0.024, WHITE, p)
    for z in (0.06, 0.135):
        tube("knee", [(-0.095, -0.07, z), (0, -0.118, z), (0.095, -0.07, z)], 0.03, WHITE, p)
    ellipsoid("flap", (0.072, 0.03, 0.085), (0, -0.07, 0.24), WHITE, p)
    for z in (-0.17, -0.02):
        tube("strap", [(-0.08, -0.04, z), (-0.055, 0.04, z), (0.055, 0.04, z), (0.08, -0.04, z)], 0.01, JERSEY, p)
    pads.append(p)

ball = empty("ball")
ellipsoid("leather", (0.045, 0.045, 0.045), (0, 0, 0), BALL, ball)
tube("seam", [(0.0456 * math.cos(a), 0.0456 * math.sin(a), 0) for a in [i * math.pi / 20 for i in range(41)]], 0.0035, SEAM, ball)

# ---------------------------------------------------------------- the ground on a sunny day
random.seed(3)
grass_a, grass_b = mat("grass_a", (0.36, 0.69, 0.2), 0.95), mat("grass_b", (0.45, 0.77, 0.24), 0.95)
for i in range(-40, 40):
    mesh_obj("stripe", [(i * 2, -40, -0.01), (i * 2 + 2, -40, -0.01), (i * 2 + 2, 80, -0.01), (i * 2, 80, -0.01)], [(0, 1, 2, 3)], grass_a if i % 2 else grass_b, smooth=False)
pitch = mat("pitch", (0.86, 0.72, 0.5), 0.95)
nodes = pitch.node_tree.nodes
noise, ramp = nodes.new("ShaderNodeTexNoise"), nodes.new("ShaderNodeValToRGB")
noise.inputs["Scale"].default_value = 90
ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.35, 0.65
ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (0.55, 0.36, 0.17, 1), (0.76, 0.54, 0.28, 1)
pitch.node_tree.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
pitch.node_tree.links.new(ramp.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])
mesh_obj("pitch", [(-19, -1.5, 0), (2.2, -1.5, 0), (2.2, 1.5, 0), (-19, 1.5, 0)], [(0, 1, 2, 3)], pitch, smooth=False)
for x in (0.45, -0.75, -17.5, -16.3):
    box("crease", (0.05, 3.4, 0.004), (x, 0, 0.003), WHITE)
stump_wood = mat("stump", (0.95, 0.78, 0.45), 0.4)
for x in (0.7, -17.9):
    for y in (-0.11, 0, 0.11):
        tube("stump", [(x, y, 0), (x, y, 0.71)], 0.019, stump_wood)
    tube("bail", [(x, -0.12, 0.73), (x, 0.12, 0.73)], 0.011, stump_wood)

V0 = Vector
CENTRE = Vector((-8, 16, 0))
R = 40.0
tube("rope", [(CENTRE.x + R * math.cos(a), CENTRE.y + R * math.sin(a), 0.12) for a in [i * math.pi / 90 for i in range(181)]], 0.12, WHITE)
concrete = mat("concrete", (0.34, 0.4, 0.52), 0.85)
boards = [mat(f"board{i}", c, 0.5) for i, c in enumerate([(0.1, 0.45, 0.85), (0.98, 0.7, 0.1), (0.9, 0.25, 0.2), (0.15, 0.65, 0.55)])]
shirts = [mat(f"shirt{i}", c, 0.8) for i, c in enumerate([(0.95, 0.3, 0.25), (0.2, 0.5, 0.95), (0.98, 0.8, 0.2), (0.95, 0.95, 0.95), (0.3, 0.75, 0.45), (0.95, 0.55, 0.15), (0.6, 0.4, 0.85)])]


def ring(name, r0, r1, z0, z1, material, seg=72):
    verts, faces = [], []
    for i in range(seg + 1):
        a = 2 * math.pi * i / seg
        for r, z in ((r0, z0), (r1, z1)):
            verts.append((CENTRE.x + r * math.cos(a), CENTRE.y + r * math.sin(a), z))
    for i in range(seg):
        faces.append((i * 2, i * 2 + 1, i * 2 + 3, i * 2 + 2))
    return mesh_obj(name, verts, faces, material, smooth=False)


for i in range(36):
    a0 = 2 * math.pi * i / 36
    seg = [(CENTRE.x + (R + 3) * math.cos(a), CENTRE.y + (R + 3) * math.sin(a), 0) for a in (a0, a0 + 0.17)]
    mesh_obj("board", [seg[0], seg[1], (*seg[1][:2], 1.3), (*seg[0][:2], 1.3)], [(0, 1, 2, 3)], boards[i % 4], smooth=False)
ring("stand", R + 4, R + 22, 1.4, 12.5, concrete)
ring("back", R + 22, R + 22.5, 12.5, 14, boards[0])
ring("roof", R + 14, R + 25, 17.5, 16.5, WHITE)
# the crowd: all the fans of one shirt colour in a single mesh
fan = ellipsoid("fan", (0.23, 0.23, 0.36), (0, 0, 0), shirts[0], n=8)
skin_fan = [v.co.copy() for v in fan.data.vertices]
fan_faces = [tuple(p.vertices) for p in fan.data.polygons]
bpy.data.objects.remove(fan)
crowd = [([], []) for _ in shirts]
for row in range(12):
    r = R + 5 + row * 1.4
    z = 1.4 + (r - R - 4) / 18 * 11.1 + 0.35
    for i in range(int(2 * math.pi * r / 0.72)):
        a = 2 * math.pi * (i + random.random() * 0.5) / int(2 * math.pi * r / 0.72)
        if math.sin(a) < -0.35 or random.random() < 0.08:  # behind the camera: never seen
            continue
        verts, faces = crowd[random.randrange(len(shirts))]
        at = V0((CENTRE.x + r * math.cos(a), CENTRE.y + r * math.sin(a), z + random.random() * 0.15))
        base = len(verts)
        verts.extend(tuple(at + v) for v in skin_fan)
        faces.extend(tuple(base + i for i in f) for f in fan_faces)
for (verts, faces), shirt in zip(crowd, shirts):
    mesh_obj("fans", verts, faces, shirt)
for a in (0.55, 1.15, 1.95, 2.6):
    x, y = CENTRE.x + (R + 26) * math.cos(a), CENTRE.y + (R + 26) * math.sin(a)
    tube("pole", [(x, y, 0), (x, y, 27)], 0.35, STEEL)
    box("lamps", (5, 0.6, 3), (x, y, 28), WHITE, bevel=0.2)

world = bpy.data.worlds.new("sky")
scene.world = world
world.use_nodes = True
nt = world.node_tree
bg = nt.nodes["Background"]
coord, sep, ramp = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeSeparateXYZ"), nt.nodes.new("ShaderNodeValToRGB")
nt.links.new(coord.outputs["Generated"], sep.inputs[0])
nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.0, 0.55
ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (0.72, 0.86, 1.0, 1), (0.14, 0.4, 0.9, 1)
cloud, soft, mix = nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeMapRange"), nt.nodes.new("ShaderNodeMixRGB")
cloud.inputs["Scale"].default_value, cloud.inputs["Detail"].default_value = 3.2, 8
mapping = nt.nodes.new("ShaderNodeMapping")
mapping.inputs["Scale"].default_value = (1, 1, 2.6)
nt.links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
nt.links.new(mapping.outputs["Vector"], cloud.inputs["Vector"])
soft.inputs["From Min"].default_value, soft.inputs["From Max"].default_value = 0.52, 0.7
nt.links.new(cloud.outputs["Fac"], soft.inputs["Value"])
nt.links.new(soft.outputs["Result"], mix.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], mix.inputs["Color1"])
mix.inputs["Color2"].default_value = (1, 1, 1, 1)
nt.links.new(mix.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 0.62

sun = bpy.data.lights.new("sun", "SUN")
sun.energy, sun.color, sun.angle = 2.5, (1.0, 0.94, 0.84), math.radians(3)
link(bpy.data.objects.new("sun", sun)).rotation_euler = (math.radians(48), math.radians(-30), 0)
fill = bpy.data.lights.new("fill", "AREA")
fill.energy, fill.size = 25, 3
f = link(bpy.data.objects.new("fill", fill))
f.location, f.rotation_euler = (1.5, -3.5, 1.8), (math.radians(85), 0, math.radians(22))

# ---------------------------------------------------------------- the swing
# h = grip, d = bat direction, hy/cy = hip and chest turn (negative turns to the bowler),
# f/b = front and back foot. p: 0 stance, 1 backlift, 2 downswing, 3 contact, 4 follow, 5 finish.
V = Vector
P = [
    dict(h=V((0.06, -0.3, 0.93)), d=V((0.2, -0.05, -1)), hy=0, cy=0, hip=V((0.04, 0, -0.06)), f=V((-0.3, -0.02, 0.08)), b=V((0.32, 0, 0.08))),
    dict(h=V((0.36, -0.12, 1.46)), d=V((0.42, 0.18, 0.9)), hy=0.15, cy=0.5, hip=V((0.08, 0, -0.06)), f=V((-0.34, -0.02, 0.1)), b=V((0.33, 0, 0.08))),
    dict(h=V((0.14, -0.3, 1.1)), d=V((0.95, -0.1, 0.15)), hy=-0.4, cy=0.1, hip=V((-0.02, 0, -0.08)), f=V((-0.48, -0.04, 0.08)), b=V((0.33, 0, 0.08))),
    dict(h=V((-0.18, -0.38, 0.98)), d=V((-0.14, -0.04, -1)), hy=-0.65, cy=-0.4, hip=V((-0.08, 0, -0.05)), f=V((-0.48, -0.04, 0.08)), b=V((0.3, 0, 0.1))),
    dict(h=V((-0.38, -0.3, 1.45)), d=V((-0.75, -0.02, 0.66)), hy=-0.9, cy=-0.9, hip=V((-0.1, 0, -0.03)), f=V((-0.48, -0.04, 0.08)), b=V((0.24, -0.03, 0.13))),
    dict(h=V((-0.06, -0.14, 1.62)), d=V((0.75, 0.35, 0.55)), hy=-1.0, cy=-1.1, hip=V((-0.11, 0, -0.02)), f=V((-0.48, -0.04, 0.08)), b=V((0.2, -0.05, 0.16))),
]


def pose_at(p):
    p = min(5.0, max(0.0, p))
    i = min(4, int(p))
    u = p - i
    z, a, b, c = P[max(0, i - 1)], P[i], P[i + 1], P[min(5, i + 2)]

    def cr(k):
        return 0.5 * (2 * a[k] + (b[k] - z[k]) * u + (2 * z[k] - 5 * a[k] + 4 * b[k] - c[k]) * u * u + (3 * a[k] - z[k] - 3 * b[k] + c[k]) * u ** 3)

    return {k: cr(k) for k in a}


def ease(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


HIT = 66  # the frame of contact


def phase(f):
    """Which part of the swing frame f shows: a quick lift, slow motion round the hit."""
    if f < 12:
        return 0.0
    if f < 42:
        return ease((f - 12) / 30)
    if f < 52:
        return 1.0 + 0.1 * (f - 42) / 10
    if f < HIT:
        return 1.1 + 1.9 * ((f - 52) / (HIT - 52)) ** 1.3
    if f < 90:
        return 3.0 + 0.25 * (f - HIT) / 24
    return 3.25 + 1.75 * ease((f - 90) / 30)


def turn(angle):
    return Matrix.Rotation(angle, 4, "Z")


def set_bone(name, rot_world=None, move=None):
    """Turns a bone about the vertical through its own head, and optionally moves it."""
    pb = rig.pose.bones[name]
    bpy.context.view_layer.update()
    m = pb.matrix.copy()
    head = m.translation.copy()
    if rot_world is not None:
        m = Matrix.Translation(head) @ rot_world @ Matrix.Translation(-head) @ m
    if move is not None:
        m = Matrix.Translation(move) @ m
    pb.matrix = m


def swing(f):
    s = pose_at(phase(f))
    for pb in rig.pose.bones:
        pb.matrix_basis.identity()
    set_bone("pelvis", turn(s["hy"]), s["hip"])
    for name in ("spine_01", "spine_02", "spine_03"):
        set_bone(name, turn((s["cy"] - s["hy"]) / 3))
    set_bone("neck_01", turn((-1.15 - s["cy"]) / 2))
    set_bone("head", turn((-1.15 - s["cy"]) / 2))
    for side in "rl":
        rig.pose.bones["hand_" + side].scale = (0.12, 0.12, 0.12)
    bpy.context.view_layer.update()
    # keep the grip where both arms can reach it
    h, d = s["h"].copy(), s["d"].normalized()
    shoulders = [rig.matrix_world @ rig.pose.bones["upperarm_r"].head, rig.matrix_world @ rig.pose.bones["upperarm_l"].head]
    offsets = [d * 0.0, d * 0.105]
    for _ in range(8):
        for i in range(2):
            off = h + offsets[i] - shoulders[i]
            most = ARM[i] + 0.035
            if off.length > most:
                h -= off.normalized() * (off.length - most)
    for i, side in enumerate("rl"):
        grip = h + offsets[i]
        t, pole, _, _ = targets["hand_" + side]
        t.location = grip + (shoulders[i] - grip).normalized() * 0.075
        pole.location = shoulders[i] + turn(s["cy"]) @ (V((-0.5, -0.45, -0.7)) if side == "r" else V((0.5, 0.25, -0.7)))
        foot = s["f"] if side == "r" else s["b"]
        t, pole, _, _ = targets["foot_" + side]
        t.location = foot
        pole.location = foot + V((-0.45 if side == "r" else 0.1, -1.2, 0.5))
    bpy.context.view_layer.update()
    bat.location = h
    bat.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    # helmet, pads and feet follow the bones
    head = rig.pose.bones["head"]
    rest = bones["head"].matrix_local
    delta = rig.matrix_world @ head.matrix @ rest.inverted()
    helmet.matrix_world = delta @ Matrix.Translation(head_rest + V((0, -0.012, 0.028)))
    for pad, side in zip(pads, "rl"):
        calf = rig.pose.bones["calf_" + side]
        a, b = rig.matrix_world @ calf.head, rig.matrix_world @ calf.tail
        up = (a - b).normalized()
        front = V((-0.45, -1, 0)).normalized() if side == "r" else V((-0.1, -1, 0)).normalized()
        yv = -(front - up * front.dot(up)).normalized()
        xv = yv.cross(up)
        pad.matrix_world = Matrix.Translation(a.lerp(b, 0.48)) @ Matrix((xv, yv, up)).transposed().to_4x4()
    return h, d


# ---------------------------------------------------------------- ball and camera
h, d = swing(HIT)
CONTACT = h + d * 0.62 + V((0, -0.05, 0))


def ball_at(f):
    if f <= HIT:
        u = max(0.0, (f - 30) / (HIT - 30))
        start = V((-9.0, -0.2, 1.7))
        at = start.lerp(CONTACT, u)
        at.z += 0.15 * math.sin(math.pi * u) - (0.35 * math.sin(math.pi * min(1, u / 0.8)) if u < 0.8 else 0)
        return at
    t = (f - HIT) / 30
    slow = t * 0.35 if t < 0.8 else 0.28 + (t - 0.8) * 1.0
    return CONTACT + V((-11 * slow, 7 * slow, 10.5 * slow - 2.2 * slow * slow))


flame = bpy.data.materials.new("flame")
flame.use_fake_user = True
flame.use_nodes = True
pb_ = flame.node_tree.nodes["Principled BSDF"]
pb_.inputs["Emission Color"].default_value = (1.0, 0.22, 0.01, 1)
pb_.inputs["Emission Strength"].default_value = 1.6
pb_.inputs["Base Color"].default_value = (0.6, 0.1, 0.0, 1)
streak = tube("streak", [(0, 0, 0)] * 14, 0.028, flame)


def set_streak(f):
    streak.hide_render = f <= HIT + 1
    pts = streak.data.splines[0].points
    for i, point in enumerate(pts):
        at = ball_at(max(HIT, f - (len(pts) - 1 - i) * 0.4))
        point.co = (*at, 1)
        point.radius = i / (len(pts) - 1)


cam = bpy.data.cameras.new("cam")
cam.lens, cam.sensor_fit, cam.sensor_height = 55, "VERTICAL", 36
cam_o = link(bpy.data.objects.new("cam", cam))
scene.camera = cam_o
cam.dof.use_dof = True
cam.dof.aperture_fstop = 2.2


def shoot_from(f):
    """A low hero angle that pushes in for the hit, then follows the ball up."""
    push = ease((f - 30) / 34) - ease((f - 88) / 26)
    pos = V((1.6, -5.7, 0.85)).lerp(V((-1.2, -5.0, 0.65)), push)
    look = V((-0.18, 0, 1.08)).lerp(V((-0.35, 0, 0.95)), push)
    follow = ease((f - 114) / 30)
    look = look.lerp(look.lerp(ball_at(f), 0.7), follow)
    cam.lens = 55 - 17 * follow
    if HIT <= f < HIT + 12:  # the shake of the hit
        k = 0.035 * math.exp(-(f - HIT) / 4)
        look += V((math.sin(f * 7.1) * k, 0, math.cos(f * 5.3) * k))
    cam_o.location = pos
    cam_o.rotation_euler = (look - pos).to_track_quat("-Z", "Y").to_euler()
    cam.dof.focus_distance = (V((0, -0.2, 1.1)) - pos).length * (1 + 2 * follow)


width, hgt = (int(x) for x in args.res.split("x"))
r = scene.render
r.engine = "BLENDER_EEVEE"
r.resolution_x, r.resolution_y = width, hgt
r.image_settings.file_format = "PNG"
scene.eevee.taa_render_samples = 24
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"

frames = [int(x) for x in args.stills.split(",") if x] or range(FRAMES)
started = time.time()
for f in frames:
    swing(f)
    at = ball_at(f)
    ball.location, ball.rotation_euler = at, (f * 0.6, f * 0.25, 0)
    ball.scale = (1 + 2.5 * ease((f - HIT) / 40),) * 3
    set_streak(f)
    shoot_from(f)
    r.filepath = str(OUT / f"f{f:04d}.png")
    bpy.ops.render.render(write_still=True)
    print(f"[frame] {f} done, {time.time() - started:.0f} s", flush=True)
