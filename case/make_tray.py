"""DM-01 tray v0 (23 Nov 2026, after the U-clip was dropped). Owner: "make the box".
The stack lies battery-down in a flat tray. Low walls (battery height) hold it sideways, 2 short towers on the top
wall carry ears that go under the 2 existing top Pi screws (screen side). The HQ cam screws straight onto the
outside of the floor (pocket for its back parts + ribbon channel), so there are no posts and the whole thing prints
floor-down on the bed. Insert: top end first, under the ears, then drop the bottom in, then the 2 screws.
Frame: x across (0 = centre), z along the camera (0 = stack top edge, + toward the bottom), y up from the floor's
inner face (= battery back). Bed = the floor's outer face (y = -FT).
Usage: python make_tray.py L W   (stack outline at its widest, mm)"""
import sys, manifold3d as m3d, trimesh, numpy as np

L, W = float(sys.argv[1]), float(sys.argv[2])
C = 0.8                      # clearance each side
FT, WT = 5.0, 2.5            # floor, wall thickness (v0.1: 5 so the 3 mm cam pocket leaves 2 mm)
WALL_H = 9.0                 # battery height only (PiSugar ports, Pi ports, wire all above this)
PI_TOP = 17.7                # Pi top face above the battery back (owner measured)
EAR_T = 3.0                  # v0.3: 1.5 snapped when clamped (owner 23 Nov)
SCREW_X, SCREW_Z = 49 / 2, 3.5   # Pi std hole spacing; Pi top edge = stack top edge
PI_CX = -0.9                 # owner: 58.3 wide incl. the battery wire on the right, 56.5 without -> body centre is 0.9 left
TOWER_L = 12.0
CAM_Z = L / 2; HOLE = 15.0

ix, iz0, iz1 = W / 2 + C, -C, L + C          # inner cavity
def box(x0, x1, y0, y1, z0, z1):
    return m3d.Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])
def cyl_y(x, z, r, y0, y1, n=40):
    return m3d.Manifold.cylinder(y1 - y0, r, r, n).rotate([-90, 0, 0]).translate([x, y0, z])

ox, oz0, oz1 = ix + WT, iz0 - WT, iz1 + WT
u = box(-ox, ox, -FT, 0, oz0, oz1)                                   # floor
u += box(-ox, ox, 0, WALL_H, oz0, oz1) - box(-ix, ix, -1, WALL_H + 1, iz0, iz1)   # low walls
for s in (-1, 1):
    xa, xb = sorted((s * ox, s * (ix - TOWER_L)))
    u += box(xa, xb, 0, PI_TOP + 0.3 + EAR_T, oz0, iz0)              # tower on the top wall
    ea, eb = sorted((s * ix, PI_CX + s * (SCREW_X - 4.0)))
    u += box(ea, eb, PI_TOP + 0.3, PI_TOP + 0.3 + EAR_T, iz0, SCREW_Z + 4.5)   # ear shelf over the Pi corner (just past the screw head)
    if s < 0:   # left top corner: the tower also runs down the side wall, so the ear is held on 2 edges
        u += box(-ox, -ix, 0, PI_TOP + 0.3 + EAR_T, oz0, SCREW_Z + 2.6)   # side-wall tower length unchanged from v0.2 (left-side ports cleared)
        u += box(-ix - 0.01, eb, PI_TOP + 0.3, PI_TOP + 0.3 + EAR_T, iz0, SCREW_Z + 4.5)
    u -= cyl_y(PI_CX + s * SCREW_X, SCREW_Z, 1.7, PI_TOP, PI_TOP + 0.3 + EAR_T + 1, 32)
    u -= cyl_y(PI_CX + s * SCREW_X, SCREW_Z, 3.1, PI_TOP + 0.3 + 1.5, PI_TOP + 0.3 + EAR_T + 1, 40)   # v0.5: head counterbore, 1.5 mm left under the head = same screw reach as v0.2 (owner: original screws too short for 3 mm ear)   # v0.3: round 3.4 hole (owner: v0.2 slot let the screw head fall through)
# v0.2: print standing on the TOP wall (owner: "fix it in the file"). Then the ears are vertical fins on the towers and
# nothing hangs in the air. For that: no bottom wall (open end), left wall open from the cam to the bottom end (ribbon),
# right wall open at the top for the battery wire with a 45 deg top edge on the gap.
u -= box(-ox - 1, ox + 1, 0, WALL_H + 1, iz1, oz1 + 1)
u -= box(-ox - 1, -ix + 1, 2.0, WALL_H + 1, CAM_Z - 12, oz1 + 1)
hy = WALL_H + 1 - 2.0
cs = m3d.CrossSection([[(2.0, iz0 + 0.5), (WALL_H + 1, iz0 + 0.5), (WALL_H + 1, 14 + hy * 1.732), (2.0, 14)]])   # v0.4: 60 deg roof (45 printed rough, owner 24 Nov)
cut = m3d.Manifold.extrude(cs, ox + 1 - (ix - 1)).transform(np.array([[0, 0, 1, ix - 1], [1, 0, 0, 0], [0, 1, 0, 0]], float))
u -= cut
# camera: holes through the floor (M2.5 self-tap 2.2), pocket on the outer face for the board's back parts,
# ribbon channel from the pocket to the left edge
pocket = box(-17, 17, -FT - 1, -FT + 3.5, CAM_Z - 17, CAM_Z + 17)   # v0.5: 3.5 deep (owner: cam board bowed slightly)
for dx in (-HOLE, HOLE):
    for dz in (-HOLE, HOLE):
        pocket -= box(dx - 4, dx + 4, -FT - 2, -FT + 4, CAM_Z + dz - 4, CAM_Z + dz + 4)
u -= pocket
u -= box(-ox - 1, -17 + 1, -FT - 1, -FT + 3.0, CAM_Z - 10.5, CAM_Z + 10.5)   # ribbon channel (21 wide for the 16 mm ribbon, 3 deep), centred on the cam edge
for dx in (-HOLE, HOLE):
    for dz in (-HOLE, HOLE):
        u -= cyl_y(dx, CAM_Z + dz, 1.1, -FT - 1, -1.0, 24)   # v0.3: blind, 4 deep from the pad face, 1 mm cap under the battery
u -= box(-10, 10, -FT - 1, 1, CAM_Z - 10, CAM_Z + 10)             # window: air + lighter

# v0.6: wrist-strap eyelets (owner 24 Nov, thin cord loop). One rib on each side wall's outer face, standing on the bed
# (top-wall end), on the floor edge so it never touches the wire gap (y >= 2) or the ribbon exit (z >= CAM_Z - 10.5).
# Cord hole runs front-back (y), 3.6 mm, 1.6 mm wall outside it.
LUG_W, LUG_H, LUG_R = 7.0, 14.0, 1.8
for s in (-1, 1):
    xa, xb = sorted((s * (ox - 0.01), s * (ox + LUG_W)))
    u += box(xa, xb, -FT, 2.0, oz0, oz0 + LUG_H)
    u -= cyl_y(s * (ox + 3.6), oz0 + LUG_H - 4.5, LUG_R, -FT - 1, 3.0, 32)
m = u.to_mesh()
t = trimesh.Trimesh(vertices=m.vert_properties[:, :3], faces=m.tri_verts); t.merge_vertices(); print("manifold status", u.status())
# no rotation: z (along the camera) is up, so the top wall + towers sit on the bed
t.apply_translation(-t.bounds[0])
print("watertight", t.is_watertight, "size", np.round(t.extents, 1), "vol cm3", round(t.volume / 1000, 2))
t.export("tray-v0.6.stl")
