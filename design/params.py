"""Single source of truth for every BirdSync dimension (millimetres).

Used by the Blender model, the wooden plans, the energy model and the PDF guide.
Axes: X = width, Y = depth (front is -Y), Z = up.

`verified` in COMPONENTS says whether a size was confirmed against a source while
this repository was written. Measure every real part before printing.
"""

# --- Printer ---------------------------------------------------------------
BED = (220.0, 220.0, 250.0)

# --- Printed body ----------------------------------------------------------
OUTER = 150.0            # square footprint of every printed module
WALL = 3.2               # 8 perimeters of 0.4 mm
LINER = 4.0              # untreated plywood liner inside the nest chamber
INNER = OUTER - 2 * WALL                 # 143.6
INNER_LINED = INNER - 2 * LINER          # 135.6
FIT = 0.3                # sliding clearance per side
LIP_H = 6.0              # spigot that locks one module into the next
LIP_T = 2.4
SCREW_CLEAR = 3.4        # M3 clearance
SCREW_PILOT = 2.6        # M3 self-tapping pilot

# --- Module heights --------------------------------------------------------
BASE_LID_H = 3.2
BAY_H = 78.0             # electronics bay
THERMAL_H = 20.0         # air gap between electronics and birds
NEST_H = 232.0           # nest chamber

# --- Scale and nest tray ---------------------------------------------------
LOADCELL = (80.0, 12.7, 12.7)
LOADCELL_HOLE_PITCH = 15.0   # distance between the two holes at each end
LOADCELL_HOLE_END = 5.0      # first hole to the end of the bar
SPACER_H = 3.0
TRAY_T = 3.0
TRAY_RIM = 8.0
TRAY_W = INNER_LINED - 3.0
# Top surface of the tray, measured from the bottom of the nest module.
NEST_FLOOR_Z = SPACER_H + LOADCELL[2] + SPACER_H + TRAY_T

# --- Entrance --------------------------------------------------------------
HOLE_ABOVE_FLOOR = 128.0     # tray surface to hole centre (guides: >= 125)
HOLE_Z = NEST_FLOOR_Z + HOLE_ABOVE_FLOOR
HOLE_SIZES = (28, 32, 35)
RING_OD = 44.0
RING_SEAT_D = RING_OD + 2 * FIT
RING_FLANGE_D = 56.0
RING_DEPTH = 14.0
RING_SCREW_R = 24.5
BEAM_D = 3.2                 # 3 mm IR emitter / receiver
BEAM_Y = (4.0, 10.0)         # two beams, depth from the outer face

# --- Door ------------------------------------------------------------------
DOOR_W = INNER - 2 * 0.8
DOOR_TOP_Z = NEST_H - 40.0   # fixed band above the door holds the outdoor camera
DOOR_BOTTOM_Z = 2.0
PIVOT_Z = DOOR_TOP_Z - 8.0
PIVOT_FROM_FRONT = 5.5       # pivot axis depth behind the front face
LOCK_Z = 44.0                # side locking screw, from the nest module bottom
DOOR_OPEN_DEG = 70           # larger angles would hit the outdoor camera hood

# --- Head (attic + solar roof) --------------------------------------------
ATTIC_LOW = 22.0             # front wall height
ROOF_ANGLE = 25.0            # degrees, falls towards the front of the head
ROOF_W = 232.0
ROOF_D = 196.0               # measured along the slope
ROOF_T = 4.0

# --- Electronics -----------------------------------------------------------
CELL_D = 32.6                # LiFePO4 32700
CELL_L = 71.0

# name: (x, y, z, hole spacing x, hole spacing y, verified, note)
COMPONENTS = {
    "pi_zero_2w": (65.0, 30.0, 5.0, 58.0, 23.0, True,
                   "65x30 confirmed; 58x23 hole pattern from the standard Zero drawing, check"),
    "camera_module_3_wide": (25.0, 23.9, 12.4, 21.0, 12.5, True,
                             "size confirmed; 21x12.5 hole pattern, check"),
    "esp32_firebeetle2": (60.0, 25.4, 8.0, None, None, False, "DFRobot DFR0654, measure"),
    "charger_bq25185": (40.0, 30.0, 8.0, None, None, False, "x2, measure"),
    "ina228": (26.0, 23.0, 5.0, None, None, False, "x2, measure"),
    "hx711": (34.0, 21.0, 5.0, None, None, False, "measure"),
    "boost_5v": (25.0, 18.0, 8.0, None, None, False, "measure"),
    "usb_camera_board": (32.0, 32.0, 20.0, 27.0, 27.0, False, "32x32 UVC board, measure"),
    "load_cell_1kg": (80.0, 12.7, 12.7, None, None, False, "bar cell, hole pattern varies"),
    "solar_panel_6w": (220.0, 175.0, 5.0, None, None, True,
                       "SparkFun 6 W listing; ETFE panels differ, measure"),
}

PANEL = COMPONENTS["solar_panel_6w"][:3]

# --- Wooden version --------------------------------------------------------
WOOD_T = 15.0
WOOD_INNER = INNER_LINED     # same inside size, so trays and printed parts fit
WOOD_OUTER = WOOD_INNER + 2 * WOOD_T
PLY_T = 4.0

# Roof height difference over the head footprint
import math

ATTIC_HIGH = ATTIC_LOW + OUTER * math.tan(math.radians(ROOF_ANGLE))
TOTAL_H = BASE_LID_H + BAY_H + THERMAL_H + NEST_H + ATTIC_HIGH + ROOF_T + PANEL[2]


def check():
    """Design rules that must hold; raises AssertionError otherwise."""
    assert INNER_LINED ** 2 >= 130 * 100, "floor area below 130 cm2"
    assert HOLE_ABOVE_FLOOR >= 125, "hole too low above the nest floor"
    assert HOLE_Z + RING_FLANGE_D / 2 < DOOR_TOP_Z, "entrance ring does not fit in door"
    assert max(BAY_H, THERMAL_H, NEST_H, ATTIC_HIGH) <= BED[2]
    assert ROOF_W / 2 <= BED[0] and ROOF_D <= BED[1]
    assert PANEL[0] <= ROOF_W and PANEL[1] <= ROOF_D
    assert 2 * (CELL_D + 4) < INNER and CELL_L + 8 < INNER


check()
