"""George tray v0 (23 Nov 2026, after the U-clip was dropped). Owner: "make the box".
The stack lies battery-down in a flat tray. Low walls (battery height) hold it sideways, 2 short towers on the top
wall carry ears that go under the 2 existing top Pi screws (screen side). The HQ cam screws straight onto the
outside of the floor (pocket for its back parts + ribbon channel), so there are no posts and the whole thing prints
floor-down on the bed. Insert: top end first, under the ears, then drop the bottom in, then the 2 screws.
Frame: x across (0 = centre), z along the camera (0 = stack top edge, + toward the bottom), y up from the floor's
inner face (= battery back). Bed = the floor's outer face (y = -FT).
Usage: python make_tray.py L W   (stack outline at its widest, mm)
v0.7.6: python make_tray_v076_shoe_top_right.py 76.7 58.3 -> tray-v0.7.6-shoe-top-right.stl (v0.7.2 + cold shoe on his top edge, right end)
v0.7.8: python make_tray_v078_grip.py 76.7 58.3 -> tray-v0.7.8-grip.stl (v0.7.6 + a hand grip on his LEFT end)
v0.7.9: python make_tray_v079_upright.py 76.7 58.3 -> tray-v0.7.9-upright.stl (held UPRIGHT, CM3 turned 90 deg, ribbon through the floor)
v0.7.10: python make_tray_v0710_sidegrip.py 76.7 58.3 -> tray-v0.7.10-sidegrip.stl (v0.7.9 + full-height grip on the light side, light on top)
v0.7.15: python make_tray_v0715_wide_grip.py 76.7 58.3 -> tray-v0.7.15-wide-grip.stl (v0.7.12 + grip 3x wider, shoe where it was, strap lugs on both sides)
v0.7.16: python make_tray_v0716_cord_strap.py 76.7 58.3 -> tray-v0.7.16-cord-strap.stl (v0.7.15, lugs swapped for a hidden cord tunnel in the grip corner)
v0.7.17: python make_tray_v0717_twin_grip.py 76.7 58.3 -> tray-v0.7.17-twin-grip.stl (v0.7.16 + the grip mirrored onto the other side)
v0.7.18: python make_tray_v0718_light_other_side.py 76.7 58.3 -> tray-v0.7.18-twin-grip-light-right.stl (v0.7.17, light shoe moved to the other grip)
v0.7.19: python make_tray_v0719_mirrored.py 76.7 58.3 -> tray-v0.7.19-mirrored.stl (mirror-symmetric: grip, shoe, cord tunnel both sides; clean grip backs)
v0.7.20: python make_tray_v0720_mirrored_24.py 76.7 58.3 -> tray-v0.7.20-mirrored-24.stl (v0.7.19 with both grips halved, 48 -> 24 mm)"""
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
# v0.7.10: the left-wall cut for the ribbon is gone (the ribbon now goes through the floor slot), so the wall is whole again.
hy = WALL_H + 1 - 2.0
cs = m3d.CrossSection([[(2.0, iz0 + 0.5), (WALL_H + 1, iz0 + 0.5), (WALL_H + 1, 14 + hy * 1.732), (2.0, 14)]])   # v0.4: 60 deg roof (45 printed rough, owner 24 Nov)
cut = m3d.Manifold.extrude(cs, ox + 1 - (ix - 1)).transform(np.array([[0, 0, 1, ix - 1], [1, 0, 0, 0], [0, 1, 0, 0]], float))
u -= cut
# v0.7 (5 Dec 2026, owner: "just make a new plate to print"): Camera Module 3 instead of the HQ. Same spot (lens
# centred on the floor), connector edge toward -x so the ribbon uses the same channel to the left edge.
# CM3 board 24 (x) x 25 (z); 4 x 2.2 mm holes, 21 apart along z, 12.5 apart along x, the row 2 mm from the
# lens-side edge (+x). Board centre = (0, CAM_Z). M2 self-tap into a 1.6 mm pilot, blind.
# v0.7.9 (owner 6 Dec, photos/v2-upright-front-mark.jpg + v2-upright-back-path.jpg: "I could actually flip orientation
# of camera"): the camera is now held UPRIGHT (open end z = oz1 up, light on the upper left seen from the front). The CM3
# turns 90 deg with it, connector edge toward +z, so the ribbon runs straight up the front channel, over the open top
# end and down into the Pi socket just below it (his green line). Turning the CM3 with the body keeps photos landscape.
# Rotation: old (x, z) -> new (z, -x) about the board centre.
HOLES = [(dz, -dx) for dx in (12 - 2.0, 12 - 14.5) for dz in (-10.5, 10.5)]
pocket = box(-14, 14, -FT - 1, -FT + 3.5, CAM_Z - 13.5, CAM_Z + 13.5)   # room for the board's back parts + connector
for hx, hz in HOLES:
    pocket -= box(hx - 2.5, hx + 2.5, -FT - 2, -FT + 4, CAM_Z + hz - 2.5, CAM_Z + hz + 2.5)   # screw pads
u -= pocket
# Owner: "I'm keen to get the cable in the body" + "There's also space where the battery is there": no channel up the
# front. A slot through the floor right past the connector edge; the ribbon goes straight in and he feeds it up inside.
SLOT_Z0, SLOT_Z1 = CAM_Z + 13.5, CAM_Z + 16.1
u -= box(-9.0, 9.0, -FT - 2, 1, SLOT_Z0, SLOT_Z1)                      # 18 x 2.6 mm (ribbon 16 wide)
print("ribbon slot: x -9..9  z %.2f..%.2f (board edge at z %.2f)" % (SLOT_Z0, SLOT_Z1, CAM_Z + 12))
for hx, hz in HOLES:
    u -= cyl_y(hx, CAM_Z + hz, 1.0, -FT - 1, -1.0, 32)   # v0.7.1: 2.0 mm (owner 5 Dec: 1.6 printed WAY too small). 4 deep from the pad face: M2 x 4 (board 1 mm + 3 in)
u -= box(-7.5, 7.5, -FT - 1, 1, CAM_Z - 6, CAM_Z + 8)                # window (rotated): air + lighter, clear of the pads

# v0.7.2 (owner 5 Dec): strap eyelets removed ("doesnt need the camera loop bit").



# v0.7.10 (owner 6 Dec, photos/v2-upright-grip-side-mark.jpg + voice: "If we flip the orientation, maybe we can just
# have the grip there. That would be a good grip spot. Literally. And then we can change the light position as well."):
# upright hold; the grip runs the full height of the light side (-x), fingers wrap it like a handle. It stays below the
# 9 mm wall line, so the USB-C plug and the PiSugar LEDs above it stay clear. Its round edges are all vertical in print.
GW = 48.0                             # v0.7.15 (owner 7 Dec: "make grip QUITE wider... almost triple the grip"): 16 -> 48
GW = 24.0                             # v0.7.20 (owner 7 Dec, cancelled the v0.7.19 print: "the grip is way too wide on both sides u cn cut grip width in half on both"): 48 -> 24
GW_OLD = 16.0                         # v0.7.12 grip, the shoe stays on it ("leave the light where it is")
GY0, GY1 = -FT - 6.0, WALL_H          # front .. back
gc = [m3d.CrossSection.circle(r, 48).translate([x, y]) for (x, y, r) in (
    (-ox - GW + 8.0, GY0 + 8.0, 8.0), (-ox - GW + 5.0, GY1 - 5.0, 5.0), (-ox + 0.5, GY0 + 0.5, 0.5), (-ox + 0.5, GY1 - 0.5, 0.5))]
grip = m3d.Manifold.extrude(m3d.CrossSection.batch_hull(gc), oz1 - oz0).translate([0, 0, oz0])
# v0.7.12 (owner 6 Dec: "your mockup looked like a seperate piece on front" / "the grip can come forward obvs"):
# keep the forward grip but blend it into the lens face with a long flat ramp, so body + grip read as one piece.
fc = [m3d.CrossSection.circle(r, 48).translate([x, y]) for (x, y, r) in (
    (-ox - GW + 8.0, GY0 + 8.0, 8.0), (-ox + 14.0, -FT + 0.3, 0.3), (-ox - 2.0, -FT + 3.0, 0.3))]
fil = m3d.Manifold.extrude(m3d.CrossSection.batch_hull(fc), oz1 - oz0).translate([0, 0, oz0])
grip += fil ^ box(-ox - GW - 1, -ox + 15, GY0 - 1, -FT + 2.5, oz0, oz1)
u += grip
# v0.7.17 (owner 7 Dec: "add grip to left side aswell so it's even left n right hand grip"): the same grip mirrored
# onto the far wall (+x). The battery-wire gap in that wall (v0.2 cut, near the top-wall end) is cut through it again.
# v0.7.18 (owner 7 Dec: "It should just be a clean grip"): the gap is cut through the wall only, not the grip. The wire
# stays inside the cavity width (58.3 incl. wire vs 59.9 cavity), so it only needs the wall gone, and the grip back stays clean.
u += grip.mirror([1, 0, 0])
u -= m3d.Manifold.extrude(cs, ox - 0.3 - (ix - 1)).transform(np.array([[0, 0, 1, ix - 1], [1, 0, 0, 0], [0, 1, 0, 0]], float))
print("front blend: grip front to the lens face at x %.1f" % (-ox + 14.0))
print("side grip: x %.1f..%.1f  y %.1f..%.1f  z %.1f..%.1f" % (-ox - GW, -ox, GY0, GY1, oz0, oz1))
# The light moves to the TOP of the grip (z = oz1, the open end): ISO 518 shoe, slot width along x, the foot slides in
# along y toward the lens and stops at the front, so the light faces where the lens faces. The shoe overhangs the
# cavity by a few mm at the open end, on a pad that sits past the stack's end (z > iz1).
SLOT_W, OPEN_W, SLOT_T, LIP_T, RAIL, STOP_T = 18.6 + 0.3, 12.5 + 0.4, 2.0 + 0.3, 1.5, 2.0, 2.0
SHOE_Y0, SHOE_Y1 = GY0, 8.5          # v0.7.12: shoe front lines up with the grip front
SW = 2 * RAIL + SLOT_W
sx0 = -ox - GW_OLD; sx1 = sx0 + SW
zf = oz1; zs = zf + SLOT_T; zl = zs + LIP_T
xc = (sx0 + sx1) / 2
pad = box(sx0, sx1, SHOE_Y0, SHOE_Y1, iz1 + 0.1, zf + 0.01)                 # pad under the shoe
shoe = box(sx0, sx1, SHOE_Y0, SHOE_Y1, zf, zl)
shoe -= box(sx0 + RAIL, sx1 - RAIL, SHOE_Y0 + STOP_T, SHOE_Y1 + 1, zf - 0.01, zs)   # foot slot
shoe -= box(xc - OPEN_W / 2, xc + OPEN_W / 2, SHOE_Y0 + STOP_T, SHOE_Y1 + 1, zs - 0.01, zl + 1)   # opening between the lips
# v0.7.19 (owner 7 Dec: "hot shoe mount vibes and two straps" / "It's like mirrored sides" / "So I can hold in either
# hand"): the shoe + pad stay on the first grip AND are mirrored onto the second, so the body is mirror-symmetric.
u += pad + shoe
u += (pad + shoe).mirror([1, 0, 0])
# v0.7.16 strap (owner 7 Dec, photo of his thin-cord wrist strap: "Build for one of these straps instead"): no lugs.
# A hidden cord tunnel in the grip's top outer corner, like a phone strap hole: one hole down from the top face, one in
# from the outer side face, meeting inside; the 4 mm of grip between them and the corner is the bar the cord loop
# lark's-heads around. Holes 3.0 mm (doubled ~1 mm cord). The side hole is horizontal in print (3 mm bridge, fine);
# the top hole is vertical. Grip side only (wrist strap = the hand that holds the grip).
CORD_D, BAR = 3.0, 4.0
GXO = -ox - GW
TX = GXO + BAR + CORD_D / 2           # top hole centre, x
TZ = oz1 - BAR - CORD_D / 2           # side hole centre, z
TYC = -1.0                            # grip's flat outer face runs y -3..4
tun = m3d.Manifold.cylinder(BAR + CORD_D + 1.0, CORD_D / 2, CORD_D / 2, 32).translate([TX, TYC, TZ - CORD_D / 2])
tun += m3d.Manifold.cylinder(BAR + CORD_D + 1.0, CORD_D / 2, CORD_D / 2, 32).rotate([0, 90, 0]).translate([GXO - 1.0, TYC, TZ])
u -= tun + tun.mirror([1, 0, 0])      # v0.7.19: a cord tunnel in both grips
print("cord tunnel: top hole x %.1f, side hole z %.1f, d %.1f, bar %.1f" % (TX, TZ, CORD_D, BAR))

m = u.to_mesh()
t = trimesh.Trimesh(vertices=m.vert_properties[:, :3], faces=m.tri_verts); t.merge_vertices(); print("manifold status", u.status())
off = -t.bounds[0]; t.apply_translation(off)
print("watertight", t.is_watertight, "size", np.round(t.extents, 1), "vol cm3", round(t.volume / 1000, 2), "offset", np.round(off, 2))
n = t.face_normals; c = t.triangles_center; a = t.area_faces
dn = (n[:, 2] < -0.7) & (c[:, 2] > 0.05)
print("downward faces above bed: %.1f mm2" % a[dn].sum(), " bed contact: %.1f cm2" % (a[(n[:, 2] < -0.99) & (c[:, 2] < 0.05)].sum() / 100))
for zz in sorted(set(np.round(c[dn, 2], 2))):
    sel = dn & (np.round(c[:, 2], 2) == zz); print("   z %.2f: %.1f mm2" % (zz, a[sel].sum()))
t.export("tray-v0.7.20.stl")
