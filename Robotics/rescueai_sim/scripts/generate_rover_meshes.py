import bpy
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "meshes"
OUT.mkdir(exist_ok=True)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

def make_hull(name, stations, filename, side=1):
    vertices = []
    faces = []

    for x, width, bottom, top in stations:
        c = min(width * 0.22, (top - bottom) * 0.20)
        section = [
            (-width + c, bottom),
            ( width - c, bottom),
            ( width, bottom + c),
            ( width, top - c),
            ( width - c, top),
            (-width + c, top),
            (-width, top - c),
            (-width, bottom + c),
        ]
        for y, z in section:
            vertices.append((x, y * side, z))

    count = 8
    faces.append(tuple(range(count - 1, -1, -1)))

    for ring in range(len(stations) - 1):
        for j in range(count):
            a = ring * count + j
            b = ring * count + (j + 1) % count
            c = (ring + 1) * count + (j + 1) % count
            d = (ring + 1) * count + j
            faces.append((a, b, c, d))

    last = (len(stations) - 1) * count
    faces.append(tuple(last + j for j in range(count)))

    mesh = bpy.data.meshes.new(name + "_mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    import addon_utils
    addon_utils.enable("io_mesh_stl", default_set=True, persistent=True)

    bpy.ops.export_mesh.stl(
        filepath=str(OUT / filename),
        use_selection=True,
        ascii=False
    )
    print("EXPORTED:", filename)

# Main white hull: tapered front, wider shoulders, chamfered edges.
make_hull(
    "White_Main_Hull",
    [
        (-0.245, 0.105, 0.115, 0.225),
        (-0.205, 0.145, 0.105, 0.260),
        (-0.135, 0.160, 0.105, 0.275),
        ( 0.095, 0.160, 0.105, 0.275),
        ( 0.175, 0.145, 0.110, 0.255),
        ( 0.215, 0.125, 0.120, 0.225),
    ],
    "white_main_hull.stl"
)

# Orange front wedge, narrowing toward the front bumper.
make_hull(
    "Orange_Front_Nose",
    [
        (0.145, 0.145, 0.115, 0.205),
        (0.205, 0.145, 0.105, 0.215),
        (0.270, 0.115, 0.105, 0.185),
        (0.292, 0.105, 0.115, 0.165),
    ],
    "orange_front_nose.stl"
)

# Recessed-looking dark upper equipment deck.
make_hull(
    "Graphite_Roof",
    [
        (-0.125, 0.105, 0.270, 0.282),
        (-0.095, 0.120, 0.270, 0.292),
        ( 0.105, 0.120, 0.270, 0.292),
        ( 0.145, 0.105, 0.260, 0.282),
    ],
    "graphite_roof.stl"
)

# Separate tapered side armour panels.
def make_side_panel(name, side, filename):
    vertices = []
    faces = []

    stations = [
        (-0.205, 0.145, 0.135),
        (-0.155, 0.166, 0.225),
        ( 0.105, 0.166, 0.225),
        ( 0.205, 0.145, 0.165),
    ]

    for x, y, z in stations:
        thickness = 0.012
        vertices.extend([
            (x, side * y, z),
            (x, side * (y + thickness), z),
        ])

    faces = [
        (0, 2, 4, 6),
        (1, 3, 5, 7),
        (0, 1, 3, 2),
        (2, 3, 5, 4),
        (4, 5, 7, 6),
        (6, 7, 1, 0),
    ]

    mesh = bpy.data.meshes.new(name + "_mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    bpy.ops.export_mesh.stl(
        filepath=str(OUT / filename),
        use_selection=True,
        ascii=False
    )
    print("EXPORTED:", filename)


make_side_panel("Left_Side_Armour", 1, "left_side_armour.stl")
make_side_panel("Right_Side_Armour", -1, "right_side_armour.stl")

print("\\nALL RESCUE ROVER MESHES GENERATED")
