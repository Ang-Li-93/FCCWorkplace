#!/usr/bin/env python3
"""
check_ffq_field.py - which way do the final-focus quadrupole fields of the k4geo MDI act on each beam?

Loads only the <fields> of FFQuads_v01.xml (with one FFQuads_params file) into DD4hep, reads the
field 10 mm off the axis of each of the four beam-line arms and prints whether the force on the
beam particle of that arm (e+ towards -z, e- towards +z) points back to the axis (focusing) or
away from it. QC1 (K < 0) must focus vertically and QC2 (K > 0) horizontally for BOTH beams.

  source setup_MAPS.sh
  python3 fcc_maps_wrapper_pixesl/analysis/check_ffq_field.py            # MDI_o1_CADBased_v02, LCC 106-2-2 Z
  python3 check_ffq_field.py --mdi <dir with FFQuads_v01.xml> --params FFQuads_params_v572_Z.xml
"""
import argparse, math, re, tempfile
from pathlib import Path

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--mdi", default=str(Path(__file__).resolve().parents[2] / "k4geo/FCCee/MDI/compact/MDI_o1_CADBased_v02"))
ap.add_argument("--params", default="FFQuads_params_LCC_106-2-2_Z.xml")
ap.add_argument("--half-angle", type=float, default=0.015, help="half crossing angle [rad]")
args = ap.parse_args()

mdi = Path(args.mdi)
fields = re.search(r"<fields>(.*?)</fields>", (mdi / "FFQuads_v01.xml").read_text(), re.S).group(1)
xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<lccdd>
  <info name="FFQ fields" title="FFQ fields" author="check" url="no" status="test" version="1.0"><comment>field check</comment></info>
  <includes><gdmlFile ref="{mdi}/local_elements.xml"/><gdmlFile ref="{mdi}/local_materials.xml"/></includes>
  <define>
    <constant name="world_size" value="25*m"/><constant name="world_x" value="world_size"/>
    <constant name="world_y" value="world_size"/><constant name="world_z" value="world_size"/>
    <constant name="CrossingAngle" value="{2 * args.half_angle}*rad"/>
  </define>
  <include ref="{mdi}/{args.params}"/>
  <fields>{fields}</fields>
</lccdd>
"""
import dd4hep, ROOT                                   # noqa: E402
with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as f:
    f.write(xml)
det = dd4hep.Detector.getInstance(); det.fromXML(f.name)
fld = det.field()
print(f"\n{mdi.name}/FFQuads_v01.xml with {args.params}; field 10 mm off the axis of each arm")
print(f"{'arm':28s} {'|z| [m]':>8s}  {'Bx at y=+10mm [T]':>18s}  {'vertical':>11s}   {'By at x=+10mm [T]':>18s}  {'horizontal':>11s}")
for name, q, vz, zsign, xsign in (("e+ incoming (z>0, x<0)", +1, -1, +1, -1), ("e- incoming (z<0, x<0)", -1, +1, -1, -1),
                                  ("e+ outgoing (z<0, x>0)", +1, -1, -1, +1), ("e- outgoing (z>0, x>0)", -1, +1, +1, +1)):
    for zabs in (2.8, 3.9, 5.2, 7.2, 8.6):
        z, x0 = zsign * zabs * dd4hep.m, xsign * zabs * dd4hep.m * math.tan(args.half_angle)
        bx = fld.magneticField(ROOT.Math.XYZVector(x0, 10 * dd4hep.mm, z)).x() / dd4hep.tesla
        by = fld.magneticField(ROOT.Math.XYZVector(x0 + 10 * dd4hep.mm, 0, z)).y() / dd4hep.tesla
        fy, fx = q * vz * bx, -q * vz * by                # F = q v x B for v along z, at positive offset
        word = lambda f_: "focusing" if f_ < 0 else "DEFOCUSING" if f_ > 0 else "no field"
        print(f"{name:28s} {zabs:8.1f}  {bx:+18.3f}  {word(fy):>11s}   {by:+18.3f}  {word(fx):>11s}")
