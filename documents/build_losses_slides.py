#!/usr/bin/env python3
"""Cover page + three slides for the 8 Dec 2026 MAPS meeting: beam-gas and Touschek backgrounds, and the threshold scan.

  v/bin/python documents/build_losses_slides.py [OUT.pptx]
    OUT default Presentations/MAPS/2026_12_08/2026_12_08_MAPS_Ang.pptx

Built on the 10 Nov deck (BNL template; its cover page is kept with the new date, the other slides are dropped), helpers of build_sr_slides.py. Plots from
outputs/BIB/hits_per_layer/compare/ (analysis/hits_per_layer.py compare); numbers from
outputs/BIB/hits_per_layer/README.md and documents/BIB_LOSSES_WALKTHROUGH.md sections 1 and 8.
The threshold slides use three plots made for this deck only (the standard compare/ folder keeps its no-threshold files):
  D=Presentations/MAPS/2026_12_08/plots; mkdir -p $D
  for t in sr_halo sr_core ipc qq beamgas_brems touschek beamgas_coulomb; do ln -sfn $PWD/outputs/BIB/hits_per_layer/$t $D/$t; done
  python3 fcc_maps_wrapper_pixesl/analysis/hits_per_layer.py compare --outdir $D --panel-cols 7 --plot-thresholds 0 1 10 30 50 100 \\
      --tags sr_halo sr_core ipc qq beamgas_brems touschek beamgas_coulomb --sample "LCC V106.2 @ Z; SR one beam, beam losses both beams"
Needs python-pptx (python3.12 venv, see pptx-tooling notes).
"""
import re
import sys
from pathlib import Path

_argv, sys.argv = sys.argv, sys.argv[:1]                       # the helper prefix reads sys.argv for its own IN / OUT
_src = open(Path(__file__).with_name("build_sr_slides.py"), encoding="utf8").read()
exec(_src[: _src.index("SK = Path(")])                         # imports, WS, H, bullets / caption / table / picture
sys.argv = _argv

P = WS / "Presentations/MAPS/2026_12_08/plots/compare"          # per-source threshold overlays and the 100 keV comparison (see above)
BASE = WS / "Presentations/MAPS/2026_11_10/2026_11_10_MAPS_Ang_SR.pptx"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else WS / "Presentations/MAPS/2026_12_08/2026_12_08_MAPS_Ang.pptx"

prs = Presentation(BASE)
layout = next(l for l in prs.slide_layouts if l.name == "Title Only")
extra = [copy.deepcopy(sh._element) for sh in prs.slides[1].shapes if sh.is_placeholder
         and sh.placeholder_format.type.__str__().split()[0].split(".")[-1] in ("FOOTER", "SLIDE_NUMBER")]
assert len(extra) == 2, "footer / slide number placeholders not found on slide 2 of the base deck"
lst = prs.slides._sldIdLst
for el in list(lst)[1:]:                                       # keep the cover page, drop every other slide of the base deck
    prs.part.drop_rel(el.rId); lst.remove(el)
DATE = "08 Dec. 2026"
n_date = 0
for sh in prs.slides[0].shapes:                                # the cover still carries the date of an earlier meeting
    if sh.has_text_frame:
        for par in sh.text_frame.paragraphs:
            for r in par.runs:
                new = re.sub(r"\d{1,2} [A-Z][a-z]{2}\.? 20\d\d", DATE, r.text)
                n_date += new != r.text; r.text = new
assert n_date == 1, f"expected one date on the cover page, found {n_date}"


def new_slide(title, notes):
    s = prs.slides.add_slide(layout)
    s.shapes.title.text = title
    for i, el in enumerate(extra):
        e = copy.deepcopy(el); e.find(qn("p:nvSpPr")).find(qn("p:cNvPr")).set("id", str(900 + i)); s.shapes._spTree.append(e)
    s.notes_slide.notes_text_frame.text = notes
    return s


def right_align(shp, cols):
    for r in shp.table.rows:
        for c in cols:
            r.cells[c].text_frame.paragraphs[0].alignment = PP_ALIGN.RIGHT


# ---------------------------------------------------------------- slide 1: beam-gas and Touschek
s = new_slide("Beam-gas and Touschek backgrounds",
              "The last two beam-background sources for the MAPS layers, after IPC and SR. Both are single-beam losses: a beam "
              "particle scatters (on the residual gas: bremsstrahlung or Coulomb; inside the bunch: Touschek), leaves the "
              "acceptance and hits the beam pipe near the IP. Samples: Xsuite multi-turn tracking with FLUKA collimators by "
              "G. Broggi, LCC V106.2 at the Z, v2 of 4 Nov 2026; one entry = one e+ or e- lost on the mdi_v2 CAD pipe wall within "
              "+-6 m of the IP with its rate; almost all at the full beam energy (median 44.8 GeV), about 5 mrad to the wall. "
              "Rates for one beam: bremsstrahlung 32.2 MHz, Coulomb 7.31 MHz, Touschek 1.56 MHz = 0.81 / 0.18 / 0.039 lost "
              "particles per BX at 39.688 MHz (12,000 bunches). e+ beam only in the files; the e- beam is the mirror image and is "
              "simulated separately because the solenoid is not mirror-symmetric. Own ddsim as for IPC and SR, no crossing-angle "
              "boost (the particles are already in the detector frame), one lost particle per event drawn in proportion to its "
              "rate, four regions along s so that the rare upstream losses get enough events: 900 jobs, 180,000 events. "
              "Per cm2 = whole layer / sensitive area: L3 2,710.5 cm2 (736 sensors), L4 12,020.7 cm2 (3,264 sensors). Whole layer, "
              "fired pixels per BX: bremsstrahlung 9.11e-3 / 8.53e-3, Touschek 5.77e-4 / 6.81e-4, Coulomb 1.45e-4 / 1.27e-4, sum "
              "9.83e-3 / 9.34e-3, IPC 0.355 / 0.731 (L3 / L4). The hottest sensors of the loss samples in L3-L4 hold 1 to 20 raw "
              "counts (hollow dots): counting noise, not a hot spot. SR is one beam; the second beam would mirror it in z. "
              "Result: bremsstrahlung is 92% of the sum; a crossing has a vertex-barrel hit from bremsstrahlung once in 43 "
              "crossings, Touschek once in 986, Coulomb once in 4,556. Losses upstream of the IP (s < -0.5 m) give three quarters "
              "or more of every layer; 87-99.6% of the loss rate is at 5.5-6 m moving away from the IP and gave 3 hit events in "
              "120,000. Caveats: beam-gas rates assume a pessimistic vacuum (1e-7 mbar in the arcs, about one hour of "
              "conditioning), up to 100 times lower when conditioned; losses beyond +-6 m and on the aperture step at -6 m are "
              "not in the samples (Coulomb 57%, bremsstrahlung 17%, Touschek 14% of the rate within +-10 m), so these numbers "
              "are a lower bound for the given vacuum; e+- only, no photons. e+ / e- difference: the e- files hold the same "
              "entries as the e+ ones, mirrored, so it is not statistics; the losses near the IP agree, the difference is all in "
              "the upstream losses inside QC1 (|z| > 2.4 m). Two effects: (1) in k4geo MDI_o1_CADBased_v02 FFQuads_v01.xml the "
              "gradient of the e+ arms has the opposite sign to the e- arms, which inverts the e+ line (QC1 defocuses vertically "
              "there); the e- line is right. (2) With the right field, part of the primaries never reach the wall (vertices "
              "20 um inside the vacuum, sub-mrad grazing angle): 24% of the upstream Coulomb primaries, 6% bremsstrahlung, 4% "
              "Touschek fly on through the IP. The quoted sum lies between the two; twice the e+ numbers would be 6-9% higher "
              "in L0-L2 and up to 17% in L3. Not yet reported to the authors (FFQuads: A. Ciarma; vertex placement: G. Broggi). "
              "The e+ quadrupoles also act on the IPC and SR samples (charged particles in the e+ arm bores beyond 2.4 m); "
              "not evaluated.")
picture(s, H / "compare/fired_pixels_per_BX_per_cm2.png", 0.25, 1.00, 6.55, "Fired pixels per BX per cm2")
caption(s, 0.35, 5.60, 6.5, "Fired pixels per BX per cm², no threshold. Line: layer average; band: 10–90 % of the sensors; dot: hottest sensor (hollow if fewer than 20 counts).")
bullets(s, 0.35, 6.05, 6.5, 1.1, [
    "Total is 36 times (L3) and 78 times (L4) lower than IPC",
    (1, "92 % of it is beam-gas bremsstrahlung"),
    (1, "more than 3/4 comes from losses upstream of the IP"),
], size=14, space=3, name="Result")
bullets(s, 7.00, 1.00, 6.10, 2.85, [
    "Beam-gas",
    (1, "beam particles scatter on the residual gas in the beam pipe"),
    (1, "they lose energy (bremsstrahlung) or change direction (Coulomb)"),
    "Touschek",
    (1, "two particles in a bunch scatter, one gains energy and one loses it"),
    "Lost-particle samples from G. Broggi (Xsuite + FLUKA), LCC V106.2",
    (1, "e± that hit the beam pipe within ±6 m of the IP"),
    "Simulated with ddsim, same setup as for IPC and SR",
    (1, "one lost particle per event, both beams, 180,000 events"),
    "Losses per BX = loss rate × time between BX (25.2 ns)",
    (1, "25.2 ns = 1 / 39.69 MHz, the average for 12,000 bunches"),
], size=13, space=4, name="Setup")
t = table(s, 7.05, 3.86, 6.0, [0.50, 0.25, 0.25],
          ["fired px / BX / cm²", "L3", "L4"],
          [["Beam-gas brems.", "3.36·10⁻⁶", "7.09·10⁻⁷"],
           ["Touschek", "2.13·10⁻⁷", "5.67·10⁻⁸"],
           ["Beam-gas Coulomb", "5.35·10⁻⁸", "1.06·10⁻⁸"],
           ["IPC", "1.31·10⁻⁴", "6.08·10⁻⁵"],
           ["SR core, one beam", "0.357", "0.080"],
           ["SR halo, one beam", "6.04", "1.71"],
           ["Z→qq, per event", "7.36·10⁻³", "1.93·10⁻³"]],
          size=11, row_h=0.26, name="Rates table")
right_align(t, (1, 2))
bullets(s, 7.00, 6.02, 6.10, 1.1, [
    "Limitations",
    (1, "pessimistic vacuum, rates can be up to 100 times lower"),
    (1, "losses further than 6 m from the IP are not in the samples"),
    (1, "e⁻ beam gives 12–16 % less than e⁺ in L0–L2, under investigation"),
], size=13, space=2, name="Caveats")

# ---------------------------------------------------------------- slide 2: threshold scan
s = new_slide("Threshold scan, all sources",
              "One panel per source, fired pixels per BX per cm2 (layer average, sensitive area) per layer, for no "
              "threshold and 1, 10, 30, 50, 100 keV on the energy summed in the pixel (3.6 eV per electron). Next slide: all sources "
              "after a 50 and a 100 keV threshold. SR core at 100 keV: one raw count "
              "left, in L2 (the sample is 6.5% of one bunch). Fractions left in L3 + L4 at 1 / 10 / 100 keV: SR halo 66% / 48% / "
              "0.5%, SR core 62% / 48% / 0, IPC 70% / 57% / 4.9%, beam losses 85% / 79% / 11%, Z->qq 99.8% / 94% / 3.0%. At 50 keV, L3 + L4: SR halo 9.1%, SR core 1.6% (one raw count per layer), IPC 17%, beam losses 27%, Z->qq 9.2%; L3 alone: 8.7%, 1.6%, 18%, 26%, 8.0% (the numbers on the slide): a 50 keV threshold removes the tracks as much as the SR halo. Whole layer at 50 keV, L3 / L4: SR halo 1,417 / 1,928, SR core 15 / 15, IPC 0.0633 / 0.123, beam losses 2.60e-3 / 2.50e-3, Z->qq 1.59 / 2.38 per event. 20 thresholds: none, 50 to 1000 electrons (0.18 to 3.6 keV, the range of the "
              "sensor) and 5, 7, 10, 15, 20, 30, 40, 50, 70, 100 keV to show where the counts fall. Same scan for all seven "
              "samples; the three beam-loss sources are summed in the table. Table = L3 per cm2 (2,710.5 cm2). Whole-layer numbers without "
              "threshold, L3 / L4: SR halo 16,375 / 20,605, SR core 966 / 966, IPC 0.355 / 0.731, beam losses 9.83e-3 / 9.34e-3, "
              "Z->qq 19.96 / 23.20 per event (x 1.15e-3 events per BX). At 100 keV, L3 / L4: SR halo 74.7 / 123.6, SR core 0, "
              "IPC 0.0197 / 0.0338, beam losses 1.06e-3 / 9.6e-4, Z->qq 0.518 / 0.777 per event. The first step (50 electrons) "
              "removes isolated sub-keV deposits, which exist only because the simulation has no energy cut: in the MAPS "
              "layers a third of the SR pixels, 22% (L3) and 32% (L4) of the IPC pixels, 12% and 16% of the beam-loss pixels, "
              "none of the Z->qq pixels. From there to 3.6 keV the SR halo goes from 68% to 58%, the others change less. Above 10 keV all samples fall, the tracks included (Z->qq 94% left "
              "at 10 keV, 3% at 100 keV). The SR core sample has no count left in L3 and L4 at 70-100 keV (it is 6.5% of one bunch). "
              "Charge sharing between pixels is not simulated.")
picture(s, P / "thresholds_fired_pixels_per_BX_per_cm2.png", 0.30, 0.98, 12.75, "Thresholds per source")
caption(s, 0.35, 4.78, 12.6, "Fired pixels per BX per cm² in each layer, for each source, with thresholds of 0, 1, 10, 30, 50 and 100 keV. "
        "Z→qq is per event.")
bullets(s, 0.35, 5.12, 6.10, 1.9, [
    "Threshold on the total energy in a pixel, scanned up to 100 keV",
    (1, "small change up to 10 keV (the sensor range is below 3.6 keV)"),
    (1, "L3 at 50 keV: 9 % of SR halo left, IPC 18 %, losses 26 %, Z→qq 8 %"),
    "SR halo is the largest background at all thresholds",
    (1, "0.523 px / BX / cm² in L3 at 50 keV, 0.028 at 100 keV"),
    (1, "at 100 keV it is still 200 times IPC without threshold"),
    "A threshold in the sensor range does not remove any of the sources",
], size=13, space=3, name="Scan bullets")
t = table(s, 6.50, 5.22, 6.65, [0.26, 0.17, 0.1425, 0.1425, 0.1425, 0.1425],
          ["L3, px / BX / cm²", "no threshold", "1 keV", "10 keV", "50 keV", "100 keV"],
          [["SR halo, one beam", "6.04", "3.88", "2.83", "0.523", "0.028"],
           ["SR core, one beam", "0.357", "0.221", "0.170", "0.006", "0"],
           ["IPC", "1.31·10⁻⁴", "1.00·10⁻⁴", "8.86·10⁻⁵", "2.33·10⁻⁵", "7.27·10⁻⁶"],
           ["Beam losses", "3.63·10⁻⁶", "3.18·10⁻⁶", "2.99·10⁻⁶", "9.60·10⁻⁷", "3.92·10⁻⁷"],
           ["Z→qq, per event", "7.36·10⁻³", "7.35·10⁻³", "6.95·10⁻³", "5.87·10⁻⁴", "1.91·10⁻⁴"]],
          size=11, row_h=0.265, name="Threshold table")
right_align(t, (1, 2, 3, 4, 5))

# ---------------------------------------------------------------- slide 4: all sources after 50 and 100 keV
s = new_slide("Sources at 50 and 100 keV threshold",
              "Same plot as on slide 2 (fired pixels per BX per cm2 per layer: layer average, 10-90% of the sensors as a band, "
              "hottest sensor as a dot, hollow when it has fewer than 20 raw counts), after a threshold of 50 keV (13,889 electrons, "
              "left) and of 100 keV (27,778 electrons, right) on the energy summed in the pixel. Both plots have the same axis; it is "
              "one decade wider than on slide 2. L3 per cm2 at none / 50 / 100 keV: SR halo 6.04 / 0.523 / 0.028, SR core 0.357 / "
              "0.006 / 0, Z->qq per event 7.36e-3 / 5.87e-4 / 1.91e-4, IPC 1.31e-4 / 2.33e-5 / 7.27e-6, beam losses 3.63e-6 / "
              "9.60e-7 / 3.92e-7. SR halo over one Z->qq event in L3: 820 / 890 / 144: up to 50 keV the threshold removes the "
              "tracks as fast as the SR halo, only between 50 and 100 keV the halo falls faster, and there the tracks have "
              "lost 97%. SR core: 1.6% left in L3 at 50 keV (one raw count in each of L3 and L4), one raw count in L2 and none "
              "elsewhere at 100 keV; the sample is 6.5% of one bunch, so its curve ends for lack of statistics. Beam losses = "
              "bremsstrahlung + Touschek + Coulomb, both beams. The Z->qq BX average is one event per 870 BX.")
picture(s, P / "fired_pixels_per_BX_per_cm2_thr17_50keV.png", 0.30, 0.98, 6.20, "All sources at 50 keV")
picture(s, P / "fired_pixels_per_BX_per_cm2_thr19_100keV.png", 6.85, 0.98, 6.20, "All sources at 100 keV")
caption(s, 0.35, 5.47, 12.6, "Fired pixels per BX per cm² with a 50 keV (left) and a 100 keV (right) threshold. Line: layer average; "
        "band: 10–90 % of the sensors; dot: hottest sensor (hollow if fewer than 20 counts).")
bullets(s, 0.35, 5.78, 12.6, 1.3, [
    "Same ordering of the sources as without threshold",
    (1, "ratio of SR halo to one Z→qq event in L3: 820 without threshold, 890 at 50 keV, 144 at 100 keV"),
    (1, "beam losses are the smallest: 9.60·10⁻⁷ px / BX / cm² in L3 at 50 keV, 3.92·10⁻⁷ at 100 keV"),
    "SR core has one count left at 100 keV (in L2): limited by the sample size, one count is 15 fired pixels per BX",
], size=13, space=4, name="Comparison bullets")

OUT.parent.mkdir(parents=True, exist_ok=True)
prs.save(OUT)
print(f"wrote {OUT} with {len(prs.slides)} slides")
