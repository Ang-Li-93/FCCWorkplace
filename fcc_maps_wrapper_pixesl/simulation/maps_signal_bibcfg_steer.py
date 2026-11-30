"""
maps_signal_bibcfg_steer.py - ddsim steering for PHYSICS events (e.g. Z -> qq from
WHIZARD .stdhep) simulated with the settings of the beam-background productions, so
that signal and background hits can be compared like for like
(use with MAPS_o1_v01_BIB_v2.xml, the mdi_v2 CAD beam pipe).

= maps_bib_steer.py (FTFP_BERT_EMZ, range cut 0.05 mm, low-energy EM commands, tracker
  filter edep0, same sensitive-detector actions)
+ the luminous-region smearing and the zero-time particle list of maps_steer.py,
  because a generator event has its vertex at the origin
- the GuineaPig reader setting and the BIB_SEED mechanism (not needed for stdhep input).

Keep the physics and filter blocks identical to maps_bib_steer.py when that file changes.

Usage (one self-contained condor job = WHIZARD + ddsim, see submit_ddsim_condor.sh):
  COMPACT=.../MAPS_o1_v01_BIB_v2.xml STEERING=.../maps_signal_bibcfg_steer.py \\
  OUTDIR=$STORE/BIB_derived/sim/SIGNAL_qq_ecm91p2_BIBcfg NEVENTS=2000 NPER=20 \\
  bash fcc_maps_wrapper_pixesl/simulation/submit_ddsim_condor.sh --submit
"""
from DDSim.DD4hepSimulation import DD4hepSimulation
from g4units import mm, GeV, MeV, keV, eV

SIM = DD4hepSimulation()

SIM.runType = "batch"

# --- physics: as the BIB productions ----------------------------------------
SIM.physics.list = "FTFP_BERT_EMZ"
SIM.physics.rangecut = 0.05 * mm

# --- generator frame -> detector frame, luminous region (as maps_steer.py) ---
SIM.crossingAngleBoost = 0.015   # rad
SIM.vertexSigma = [5.96e-3, 23.8e-6, 0.397, 0.0363]   # mm, mm, mm, ns
SIM.vertexOffset = [0.0, 0.0, 0.0, 0.0]

SIM.physics.rejectPDGs = {
    1, 2, 3, 4, 5, 6, 21, 23, 24, 25,
    1103, 2101, 2103, 2203, 3101, 3103, 3201, 3203, 3303,
    4101, 4103, 4201, 4203, 4301, 4303, 4403,
    5101, 5103, 5201, 5203, 5301, 5303, 5401, 5403, 5503,
}
SIM.physics.zeroTimePDGs = {11, 13, 15, 17}

# --- sensitive-detector actions (same as the BIB and physics steerings) ------
SIM.action.tracker = (
    "Geant4TrackerWeightedAction",
    {"HitPositionCombination": 2, "CollectSingleDeposits": False},
)
SIM.action.trackerSDTypes = ["tracker"]
SIM.action.calo = "Geant4CalorimeterAction"
SIM.action.calorimeterSDTypes = ["calorimeter"]

# --- filters: no energy threshold on tracker hits (BIB recipe) ---------------
SIM.filter.tracker = "edep0"
SIM.filter.calo = ""

# --- particle handler: as the BIB productions --------------------------------
SIM.part.keepAllParticles = True

# --- low-energy EM treatment (bib-studies recipe) ---------------------------
SIM.ui.commandsConfigure = [
    "/cuts/setLowEdge 50 eV",
    "/process/em/lowestElectronEnergy 1 eV",
    "/process/em/auger true",
    "/process/em/deexcitationIgnoreCut true",
]

SIM.random.enableEventSeed = True
SIM.random.seed = 42

SIM.outputConfig.forceEDM4HEP = True
