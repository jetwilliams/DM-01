# case/

The printed tray, v0.7.20: the body of the V2 prototype.

| File | |
|---|---|
| `tray-v0.7.20.stl` | Print this |
| `make_tray.py` | Generates the STL from the stack's measured size |

## Print

PLA, in the orientation the STL comes in (22 cm2 on the bed). Earlier versions (v0.6 and its print file) are in the git history.

## Regenerate

```
pip install manifold3d trimesh numpy
python make_tray.py 76.7 58.3
```

76.7 x 58.3 mm is the Pi + PiSugar stack at its widest. Writes `tray-v0.7.20.stl`, identical to the one here.

## Assemble

1. Screw the Camera Module 3 to the outside of the floor, lens out: 4 x M2 x 4 mm into the printed holes.
2. Feed its ribbon through the slot in the floor beside the camera.
3. Drop the stack in, top end first under the two ears, then the bottom end.
4. Two M2.5 screws through the ears into the Pi's top corners.
5. Lights, if you use them, slide into the shoes on top.
