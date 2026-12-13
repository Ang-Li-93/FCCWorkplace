#!/usr/bin/env python3
"""Add the SR-background slides (10 Nov 2026 MAPS meeting) to the user's deck.

  v/bin/python documents/build_sr_slides.py [IN.pptx] [OUT.pptx]
    IN  default Presentations/MAPS/2026_11_10/2026_11_10_MAPS_Ang.pptx (kept untouched)
    OUT default Presentations/MAPS/2026_11_10/2026_11_10_MAPS_Ang_SR.pptx

Five "Title Only" slides (chain + normalisation, hits vs pixels, then plot + short bullets, BNL template style of the existing slides) are inserted before the
"Backup" section slide; of the IPC event-display slides only the first KEEP_DISPLAYS stay in the main part, the others
move behind "Backup". Plots come from outputs/BIB/hits_per_layer/ (analysis/hits_per_layer.py); numbers from
documents/BIB_STUDIES.md §12. Needs python-pptx (python3.12 venv, see pptx-tooling notes).
"""
import copy
import sys
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

WS = Path("/gpfs/mnt/gpfs01/usfcc/ali3/FCCWorkplace")
_orig = WS / "Presentations/MAPS/2026_11_10/2026_11_10_MAPS_Ang.pptx"
_work = WS / "Presentations/MAPS/2026_11_10/2026_11_10_MAPS_Ang_SR.pptx"
IN = Path(sys.argv[1]) if len(sys.argv) > 1 else (_orig if _orig.exists() else _work)
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else _work
GEN_TITLES = {"Simulation chain and normalisation", "Hits versus fired pixels", "SR vs IPC: fired pixels per BX",
              "Per cm² and per sensor", "Thresholds and origin of the hits"}          # slides this script owns: replaced on every run
H = WS / "outputs/BIB/hits_per_layer"
DARK, GREY = RGBColor(0x26, 0x26, 0x26), RGBColor(0x59, 0x59, 0x59)
A_NS = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'


def set_bullet(p, level=0):
    """Template bullets: Wingdings diamond (level 0), arrow (level 1); en dash at level 2."""
    pPr = p._p.get_or_add_pPr()
    marL, indent = [(342900, 342900), (742950, 285750), (1085850, 228600)][level]
    pPr.set("marL", str(marL)); pPr.set("indent", str(-indent))
    if level:
        pPr.set("lvl", str(level))
    if level < 2:
        pPr.append(parse_xml(f'<a:buFont {A_NS} typeface="Wingdings" pitchFamily="2" charset="2"/>'))
        pPr.append(parse_xml(f'<a:buChar {A_NS} char="{"v" if level == 0 else "Ø"}"/>'))
    else:
        pPr.append(parse_xml(f'<a:buFont {A_NS} typeface="Arial"/>'))
        pPr.append(parse_xml(f'<a:buChar {A_NS} char="–"/>'))


def add_runs(p, runs, size, color=DARK):
    for item in ([(runs, {})] if isinstance(runs, str) else runs):
        text, st = (item, {}) if isinstance(item, str) else item
        r = p.add_run(); r.text = text
        r.font.size = Pt(st.get("sz", size)); r.font.bold = st.get("b", False)
        r.font.color.rgb = st.get("c", color)


def textbox(slide, x, y, w, h, name):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)); tb.name = name
    tf = tb.text_frame; tf.word_wrap = True; tf.auto_size = MSO_AUTO_SIZE.NONE; tf.vertical_anchor = MSO_ANCHOR.TOP
    for m in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, m, Inches(0.05))
    return tb


def bullets(slide, x, y, w, h, items, size=15, space=8, name="Bullets"):
    tf = textbox(slide, x, y, w, h, name).text_frame
    for i, it in enumerate(items):
        level, runs = it if isinstance(it, tuple) and isinstance(it[0], int) else (0, it)
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_before = Pt(space if level == 0 else 2); p.line_spacing = 1.0
        set_bullet(p, level); add_runs(p, runs, size - level)


def caption(slide, x, y, w, text, size=10):
    tf = textbox(slide, x, y, w, 0.3, "Caption").text_frame
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.LEFT
    pPr = p._p.get_or_add_pPr(); pPr.set("marL", "0"); pPr.set("indent", "0"); pPr.append(parse_xml(f'<a:buNone {A_NS}/>'))
    add_runs(p, text, size, color=GREY)


def table(slide, x, y, w, col_w, header, rows, size=11, row_h=0.46, name="Table"):
    """header/rows: lists of str; col_w: fractions of w. Header row in the theme teal, body in dark text."""
    shp = slide.shapes.add_table(len(rows) + 1, len(header), Inches(x), Inches(y), Inches(w), Inches(row_h * (len(rows) + 1)))
    shp.name = name; tbl = shp.table
    for i, f in enumerate(col_w):
        tbl.columns[i].width = Inches(w * f)
    for r in range(len(rows) + 1):
        tbl.rows[r].height = Inches(row_h)
    for c, txt in enumerate(header):
        cell = tbl.cell(0, c); cell.fill.solid(); cell.fill.fore_color.rgb = RGBColor(0x10, 0x5C, 0x78)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        add_runs(cell.text_frame.paragraphs[0], [(txt, {"b": True})], size, color=RGBColor(0xFF, 0xFF, 0xFF))
    for r, row in enumerate(rows, start=1):
        for c, txt in enumerate(row):
            cell = tbl.cell(r, c); cell.vertical_anchor = MSO_ANCHOR.MIDDLE; cell.text_frame.word_wrap = True
            add_runs(cell.text_frame.paragraphs[0], [(txt, {"b": c == 0})], size)
            cell.margin_left = cell.margin_right = Inches(0.06); cell.margin_top = cell.margin_bottom = Inches(0.03)
    return shp


INDICO = "https://indico.cern.ch/event/1726483/contributions/7347293/attachments/3373404/6055455/Det%20Concepts%202%20nov%202026.pdf"
SITE = "https://angli-share.web.cern.ch/FCC/MAPS/BIB_LCC/"


def link_line(tf, text, url, level=1, size=12, space=1):
    """One paragraph with a hyperlinked run."""
    q = tf.add_paragraph(); set_bullet(q, level); q.space_before = Pt(space)
    r = q.add_run(); r.text = text; r.font.size = Pt(size); r.hyperlink.address = url
    return q


def picture(slide, path, x, y, w, name):
    """PNG picture with the SVG of the same plot attached as vector content (PowerPoint 2016+ renders the SVG,
    older viewers the PNG)."""
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.opc.package import Part
    path = Path(path)
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y), width=Inches(w)); pic.name = name
    svg = path.with_suffix(".svg")
    if svg.exists():
        pkg = slide.part.package
        part = Part(pkg.next_partname("/ppt/media/image%d.svg"), "image/svg+xml", pkg, svg.read_bytes())
        rid = slide.part.relate_to(part, RT.IMAGE)
        blip = pic._element.blipFill.blip
        blip.append(parse_xml(
            '<a:extLst xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<a:ext uri="{96DAC541-7B7A-43D3-8B79-37D633B846F1}">'
            '<asvg:svgBlip xmlns:asvg="http://schemas.microsoft.com/office/drawing/2016/SVG/main" '
            f'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:embed="{rid}"/>'
            '</a:ext></a:extLst>'))
    return pic


SK = Path("/usatlas/u/ali3/.claude/skills/synced/a5743858-3248-4cdb-bcd4-165ff72b2f35_52a760a4-483f-44be-abb9-cb959d129d3b/pptx")


def strip_generated(src: Path) -> Path:
    """Copy of src without the slides this script generated earlier (removed from the slide list at the XML level,
    orphaned parts dropped with the pptx skill's clean.py) so that a rerun never duplicates them."""
    import subprocess, tempfile, zipfile
    from defusedxml import minidom
    probe = Presentation(src)
    rid_gone = {sldId.rId for sldId, sl in zip(probe.slides._sldIdLst, probe.slides)
                if sl.shapes.title is not None and sl.shapes.title.text.strip() in GEN_TITLES}
    if not rid_gone:
        return src
    work = Path(tempfile.mkdtemp(prefix="deck_")); unp = work / "unpacked"
    with zipfile.ZipFile(src) as z:
        z.extractall(unp)
    pres = minidom.parse(str(unp / "ppt/presentation.xml"))
    for el in list(pres.getElementsByTagName("p:sldId")):
        if el.getAttribute("r:id") in rid_gone:
            el.parentNode.removeChild(el)
    (unp / "ppt/presentation.xml").write_text(pres.toxml(), encoding="utf-8")
    subprocess.run([sys.executable, str(SK / "scripts/clean.py"), str(unp)], check=True, capture_output=True)
    base = work / "base.pptx"
    with zipfile.ZipFile(base, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(unp.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(unp).as_posix())
    return base


prs = Presentation(strip_generated(IN))
layout = next(l for l in prs.slide_layouts if l.name == "Title Only")
# footer and slide-number placeholders of an existing content slide (add_slide does not clone them)
ref = prs.slides[1]
extra = [copy.deepcopy(sh._element) for sh in ref.shapes if sh.is_placeholder
         and sh.placeholder_format.type.__str__().split()[0].split(".")[-1] in ("FOOTER", "SLIDE_NUMBER")]
assert len(extra) == 2, "footer / slide number placeholders not found on slide 2"
assert any(sl.shapes.title is not None and sl.shapes.title.text.strip() == "Backup" for sl in prs.slides), "no Backup slide"


def new_slide(title, notes):
    s = prs.slides.add_slide(layout)
    s.shapes.title.text = title
    for i, el in enumerate(extra):
        e = copy.deepcopy(el); e.find(qn("p:nvSpPr")).find(qn("p:cNvPr")).set("id", str(900 + i)); s.shapes._spTree.append(e)
    s.notes_slide.notes_text_frame.text = notes
    return s


# ---------------------------------------------------------------- slide 0: chain and normalisation
s = new_slide("Simulation chain and normalisation",
              "Same detector simulation for all sources: ddsim (DD4hep/Geant4) on BNL_MAPS = ALLEGRO_o1_v03 with 20 um MAPS on the "
              "outer two vertex layers, mdi_v2 CAD beam pipe and tungsten SR masks, FTFP_BERT_EMZ, 50 um range cut, low-energy EM "
              "options, no tracker energy threshold, 15 mrad crossing-angle boost. Output: one SimTrackerHit per particle per sensor "
              "passage; the analysis counts hits and distinct pixels per layer, sensor and threshold (3.6 eV per electron). "
              "SR weight = real electrons per simulated electron for the SUM over all files (2.02e11 electrons per bunch; core 99%, "
              "halo 1% with an exponential 5-minute-lifetime model); one beam only. Core photons: last soft dipoles, critical energy "
              "~8 keV, horizontal fan absorbed on the two-jaw mask at z = -2.3 m (98%). Halo photons: electrons far off axis in QC1/QC2 "
              "(2.4-9.2 m, 14-38 T/m), hard spectrum, vertical stripe through the mask gap to the central pipe; 83% leave the model "
              "because the pipe is modelled only to 6 m. Physics factor: L = 1.4e36 cm-2 s-1 (baseline, to confirm for LCC) x "
              "30.44 nb (WHIZARD, with ISR) / 37.04 MHz.")
bullets(s, 0.40, 1.00, 6.35, 6.1, [
    "Inputs (central MDI samples)",
    (1, "IPC: GuineaPig e⁺e⁻ pairs from beamstrahlung at the IP"),
    (2, "1 file = 1 bunch crossing, ≈ 1,125 e± ; 19,641 of 20,501 BX simulated"),
    (1, "SR: BDSIM photons recorded at z = −2.4 m, one beam"),
    (2, "1 file = 200 k electrons; E > 2 keV, r < 18 mm at −2.4 m"),
    (2, "core: bunch core (99 %), last soft dipoles, E_c ≈ 8 keV, median 3 keV"),
    (2, "horizontal fan → 98 % absorbed on the W two-jaw mask at −2.3 m"),
    (2, "halo: beam tails (1 %, exponential), QC1 / QC2 far off axis"),
    (2, "hard (median 20 keV, 14 % > 100 keV), vertical stripe through the mask gap"),
    (1, "Z→qq: WHIZARD 3, e⁺e⁻ → qq̄ at 91.2 GeV with ISR, 10,000 events"),
    "Detector simulation, identical for all",
    (1, "ddsim; BNL_MAPS = ALLEGRO + 20 µm MAPS on L3–L4; mdi_v2 CAD beam pipe + masks"),
    (1, "FTFP_BERT_EMZ, 50 µm range cut, no tracker energy cut, 15 mrad boost"),
], size=14, space=6, name="Chain left")
bullets(s, 6.95, 1.00, 6.1, 6.1, [
    "Normalisation to one bunch crossing",
    (1, "IPC: total ÷ N_BX"),
    (1, "SR: Σ over all files × W, one beam"),
    (2, "W = real e⁻ per simulated e⁻, bunch = 2.02·10¹¹ e⁻"),
    (2, "core W = 15.34 (all files = 6.5 % of a bunch)"),
    (2, "halo W = 0.47 (all files = 2.1 bunches)"),
    (2, "never a per-file average"),
    (1, "Z→qq: per event × 1.15·10⁻³ = 1 event per 870 BX"),
    (2, "L = 1.4·10³⁶ cm⁻²s⁻¹ (baseline, to confirm) × 30.4 nb / 37.04 MHz"),
    "Counting",
    (1, "hit = SimTrackerHit (one per particle and sensor passage)"),
    (1, "fired pixel = distinct cellID per event; 25 µm (L0–2), 20 µm (L3–4)"),
    (1, "threshold on the energy summed in the pixel, 3.6 eV per e⁻"),
    (1, "SR photons per BX: core 2.5·10⁹, halo 5.8·10⁸; IPC ≈ 1,125 e±"),
    "PixESL tables (BX, COL, ROW, h_time, qin; 20 µm grid) for all four samples",
], size=14, space=6, name="Chain right")
tf = next(sh for sh in s.shapes if sh.name == "Chain right").text_frame
link_line(tf, "angli-share.web.cern.ch/FCC/MAPS/BIB_LCC/  → SR_Halo, SR_Core, IPC, qq, compare", SITE, size=12)
link_line(tf, "official detector-concept plots: Det Concepts meeting, 2 Nov 2026 (indico)", INDICO, size=12)

# ---------------------------------------------------------------- slide 0b: hits versus fired pixels
s = new_slide("Hits versus fired pixels",
              "Left: SimTrackerHits per BX per layer; right: distinct fired pixels per BX per layer, both without threshold. "
              "A SimTrackerHit is one Geant4 particle passing one sensor. A photon absorbed in the silicon releases a photo-electron "
              "and two to five Auger electrons (1.6 keV K-shell, 30-100 eV L-shell), each a separate particle, so one absorption "
              "gives 3-6 hits in one pixel: SR halo L3 45,115 hits but 16,375 fired pixels, L4 57,971 vs 20,605. Charged tracks give "
              "one hit per pixel: IPC L0 27.86 hits vs 26.82 pixels, Z->qq 25.7 vs 25.4 per event. The official bib-studies / "
              "A. Ilg plots count hits; occupancy and data rate are about pixels. Charge sharing between pixels is not simulated: a "
              "real cluster would be 2-4 pixels per crossing track.")
picture(s, H / "compare/hits_per_layer.png", 0.30, 0.98, 5.95, "Hits per BX")
picture(s, H / "compare/fired_pixels_per_layer.png", 6.55, 0.98, 5.95, "Fired pixels per BX")
caption(s, 0.35, 5.25, 12.3, "Left: SimTrackerHits per BX per layer.  Right: distinct fired pixels per BX per layer.  Same samples, no threshold.")
bullets(s, 0.45, 5.55, 6.2, 1.6, [
    "Hit = one Geant4 SimTrackerHit: one particle through one sensor",
    (1, "photon absorbed in Si → photo-electron + 2–5 Auger e⁻ = 3–6 hits, one pixel"),
    (1, "SR halo L3: 45,115 hits → 16,375 pixels (× 2.8); L4: 57,971 → 20,605"),
], size=13, space=3)
bullets(s, 6.85, 5.55, 6.2, 1.6, [
    "Fired pixel = distinct pixel with energy in the event: what the readout sees",
    (1, "charged tracks: ≈ 1 hit per pixel (IPC L0 27.9 → 26.8; Z→qq 25.7 → 25.4)"),
    (1, "hits: compare with official \"SIM hits\" plots; pixels: occupancy, data rate"),
], size=13, space=3)
tf = s.shapes[-1].text_frame
link_line(tf, "official plots: Det Concepts meeting, 2 Nov 2026 (indico)", INDICO, size=12)

# ---------------------------------------------------------------- slide 1: rates per layer
s = new_slide("SR vs IPC: fired pixels per BX",
              "Own ddsim productions on the BNL_MAPS detector (MAPS_o1_v01_BIB_v2.xml, FTFP_BERT_EMZ, no tracker energy cut), "
              "LCC V106.2 at the Z. Inputs are the central MDI samples: SR core 65,184 files (weight 15.34 per file), SR halo "
              "21,644 files (0.47), IPC 20,501 crossings (19,641 simulated, 4.2% hung in the CAD geometry). SR files describe one "
              "beam; a crossing has two. The halo model puts 1% of the bunch charge in the halo (5-minute lifetime), which sets "
              "the absolute halo scale. Z->qq: 10,000 WHIZARD events with the same settings; 1.15e-3 events per crossing for "
              "L = 1.4e36, sigma = 30.4 nb, 37.04 MHz (luminosity of the LCC lattice to be confirmed). "
              "All numbers: angli-share.web.cern.ch/FCC/MAPS/BIB_LCC/")
picture(s, H / "compare/fired_pixels_per_layer.png", 0.30, 1.00, 6.95, "Fired pixels per BX per layer")
caption(s, 0.35, 6.05, 6.9, "Fired pixels per BX per layer, no threshold. SR: one bunch passage of one beam. Z→qq: solid = one event, dashed = average per BX.")
bullets(s, 7.45, 1.05, 5.55, 5.9, [
    "Setup",
    (1, "own ddsim, LCC V106.2 @ Z, mdi_v2 CAD beam pipe, no energy cut"),
    (1, "inputs: central MDI samples; SR for one beam"),
    "SR halo",
    (1, [("16,375 (L3), 20,605 (L4)", {"b": True}), (" fired px / BX", {})]),
    (1, "≈ 5·10⁴ × IPC on L3; flat across the layers (photons)"),
    "SR core: 5 % of the halo",
    (1, "fan absorbed on the W mask"),
    "Z→qq",
    (1, "20–28 px per event and layer"),
    (1, "1 event per 870 BX → × 1.15·10⁻³"),
    "Caveats",
    (1, "one beam; halo = 1 % of the bunch charge; pipe model ends at 6 m"),
], size=14, space=5)

# ---------------------------------------------------------------- slide 2: per cm2 and per sensor
s = new_slide("Per cm² and per sensor",
              "Per cm2 per BX, no threshold: halo 126 / 49.3 / 27.5 / 6.04 / 1.71 fired pixels (L0-L4); with a 1 keV threshold "
              "L3 = 3.88 per BX per cm2 = 144 MHz/cm2 at 37.04 MHz, L4 43 MHz/cm2; IPC L3 1.3e-4 = 4.9 kHz/cm2. Hottest sensor "
              "halo L0 350, L3 11.1, L4 4.6 per BX per cm2 (2-3x the average); the 10-90% range of the sensors spans a factor "
              "2-4.5. Map: layer 0 sensors at phi = +-90 deg see 2.6x the sensors at phi = 0/180; L1-L4 are hotter on the "
              "upstream side of this beam. The core sample is 6.5% of one bunch (436 raw fired pixels in total): no per-sensor "
              "statement possible; we stay with the central samples.")
picture(s, H / "compare/fired_pixels_per_BX_per_cm2.png", 0.30, 1.00, 6.50, "Fired pixels per BX per cm2")
caption(s, 0.35, 5.75, 6.4, "Layer average, 10–90 % of the sensors (band), hottest sensor (dot; hollow = < 20 raw counts).")
picture(s, H / "sr_halo/map_fired_pixels_per_BX_per_cm2.png", 6.95, 1.00, 6.15, "Halo sensor map")
caption(s, 7.0, 3.32, 6.1, "SR halo: each sensor relative to its layer average (z vs φ).")
bullets(s, 6.95, 3.75, 6.15, 3.4, [
    "Halo density per BX per cm²",
    (1, [("126 / 49 / 28 / 6.0 / 1.7", {"b": True}), (" (L0–L4)", {})]),
    (1, "L3 ≈ 220 MHz/cm², 144 at 1 keV; IPC 3.7 kHz/cm²"),
    "Across the sensors",
    (1, "hottest sensor 2–3 × the layer average"),
    (1, "10–90 % of sensors within × 2–4"),
    (1, "φ = ±90° bands: vertical quad-SR stripe through the mask gap"),
    "Core: too sparse for sensor numbers (6.5 % of a bunch)",
], size=13, space=4)

# ---------------------------------------------------------------- slide 3: thresholds and origin
s = new_slide("Thresholds and origin of the hits",
              "Thresholds on the energy summed in the pixel (3.6 eV per electron). Halo fired pixels, all layers: 114,944 (none), "
              "77,020 (50 e), 76,490 (100 e), 74,766 (278 e = 1 keV), 71,651 (500 e), 66,881 (1000 e). The step at 50-100 e removes "
              "isolated sub-keV deposits that exist only without a simulation threshold. Hit tracing: every SR hit comes from the "
              "primary photon by photo-absorption; P(hit) 1.7e-7 below 10 keV, 9e-5 at 10-30, 2.4e-4 at 30-100, 3e-4 above 100 keV, "
              "the same for core and halo. Core: 2.47e9 photons per bunch, 98.3% below 10 keV. Halo: 5.75e8, 66% above 10 keV. "
              "IPC: 1,125 e+- per crossing, 4% leave a hit. Own IPC vs central at 1 keV: 0.272/0.484 vs 0.259/0.445 px per BX (L3/L4).")
picture(s, H / "compare/scan_fired_pixels_per_layer_absolute.png", 0.30, 0.95, 12.70, "Thresholds compared")
caption(s, 0.35, 4.90, 12.6, "Fired pixels per BX against threshold, 0 to 1000 electrons; one panel per layer (Z→qq: solid per event, dashed per BX).")
bullets(s, 0.40, 5.20, 4.05, 1.9, [
    "Threshold",
    (1, "halo pixels: −33 % by 100 e⁻, flat to 1000 e⁻"),
    (1, "IPC, Z→qq: unchanged"),
    (1, "own IPC = central × 1.05 (L3), × 1.09 (L4) at 1 keV"),
], size=13, space=4)
bullets(s, 4.55, 5.20, 4.3, 1.9, [
    "Hit probability per photon",
    (1, [("0 below 10 keV, 2–4 × 10⁻⁴ above 30 keV", {"b": True})]),
    (1, "core: 98 % of 2.5·10⁹ γ below 10 keV → 21 k hits"),
    (1, "halo: 66 % of 5.8·10⁸ γ above 10 keV → 325 k hits"),
], size=13, space=4)
bullets(s, 8.95, 5.20, 4.15, 1.9, [
    "To settle with MDI (Nigrelli, Eysermans)",
    (1, "both beams? halo population? pipe beyond 6 m?"),
    [("Next: ", {"b": True}), ("beam-gas and Touschek backgrounds", {})],
    (1, "central LCC V106.2 samples, same chain"),
    "Common samples for all sub-detector studies",
], size=13, space=4)
tf = s.shapes[-1].text_frame
link_line(tf, "Vincent's proposal, FCC Concepts meeting, 2 Nov 2026 (indico)",
          "https://indico.cern.ch/event/1726483/contributions/7347292/attachments/3373418/6055426/2026-11-02@FCC-Concepts_Common-Tools-Samples.pdf", size=12)

# why the two kept event displays are special, and where the rest are (idempotent: the note is replaced on rerun)
KEEP_DISPLAYS = 2
DISPLAY_NOTES = {
    "103040": [("Why this one: ", {"b": True}), ("the median crossing (34 barrel hits); the MAPS layers are almost empty", {})],
    "617028": [("Why this one: ", {"b": True}), ("the mechanism behind most MAPS hits: soft photons from the forward material make "
                                                 "photo-electrons in the silicon; no charged track reaches L3 / L4", {})],
}
DISPLAY_LINK = "https://angli-share.web.cern.ch/FCC/MAPS/BIB_IPC_LCC/displays3d/"
shown = 0
for sl in prs.slides:
    t = sl.shapes.title.text.strip() if sl.shapes.title is not None else ""
    if not t.startswith("IPC event display"):
        continue
    for sh in [sh for sh in sl.shapes if sh.name == "Added note"]:
        sh._element.getparent().remove(sh._element)
    if shown >= KEEP_DISPLAYS:
        continue
    shown += 1
    bx = t.split("BX")[-1].strip()
    tf = textbox(sl, 0.42, 5.05, 6.1, 1.95, "Added note").text_frame
    p0 = tf.paragraphs[0]; set_bullet(p0, 0); p0.space_before = Pt(2)
    add_runs(p0, DISPLAY_NOTES.get(bx, [("Why this one: ", {"b": True}), ("representative crossing", {})]), 16)
    p1 = tf.add_paragraph(); set_bullet(p1, 0); p1.space_before = Pt(6)
    add_runs(p1, "More plots on the web (14 annotated crossings, SR results):", 14)
    for url in (DISPLAY_LINK, "https://angli-share.web.cern.ch/FCC/MAPS/BIB_LCC/"):
        q = tf.add_paragraph(); set_bullet(q, 1); q.space_before = Pt(1)
        r = q.add_run(); r.text = url.replace("https://", ""); r.font.size = Pt(12); r.hyperlink.address = url

# order: title, KEEP_DISPLAYS event-display examples, the four new slides, Backup, the remaining event displays
lst = prs.slides._sldIdLst; ids = list(lst)
titles = [(sl.shapes.title.text.strip() if sl.shapes.title is not None else "") for sl in prs.slides]
disp = [el for el, t in zip(ids, titles) if t.startswith("IPC event display")]
back = ids[titles.index("Backup")]
new = ids[-5:]
order = [ids[0]] + disp[:KEEP_DISPLAYS] + new + [back] + disp[KEEP_DISPLAYS:]
order += [el for el in ids if el not in order]                  # anything else keeps its relative place at the end
for el in ids:
    lst.remove(el)
for el in order:
    lst.append(el)
prs.save(OUT)
print(f"wrote {OUT} with {len(prs.slides)} slides")
