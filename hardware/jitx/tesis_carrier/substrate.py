"""Single-sided substrate for home fabrication by toner transfer.

The carrier is etched at home ("planchado"), which drives every value here:

* **Only one face is etched.**  ``layer 1`` (bottom) is the copper that gets
  transferred and etched.  ``layer 0`` (top) is *not* a copper layer that will
  be manufactured -- it is where the router is allowed to put a connection that
  cannot be made on the etched side, and every segment left there becomes a
  **wire jumper** soldered on the component face.  Modelling it as a real
  conductor is what lets the router close a net at all; the rules in
  ``rules.py`` then make that layer expensive so it stays a last resort.
* **No soldermask.**  Nothing is applied over the copper, so the mask-related
  fab numbers are zeroed rather than left at fab-house defaults.
* **No plated-through holes.**  Every hole is hand-drilled and every joint is
  hand-soldered, hence the generous drill and annular-ring minimums.  A net that
  changes layer does so through a component lead or a jumper wire, not a via.
* **Thick tracks and wide gaps.**  Toner transfer plus ferric-chloride etching
  loses fine features and bridges narrow gaps, so the floor is set far above
  what a commercial fab would allow.
"""

from jitx.si import RoutingStructure
from jitx.stackup import Conductor, Dielectric, Stackup
from jitx.substrate import FabricationConstraints, Substrate
from jitx.units import ohm
from jitxlib.physics import phase_velocity


# 1.6 mm single-sided copper-clad FR-4, the usual hobby board.
FR4_DK = 4.5


class FR4(Dielectric):
    dielectric_coefficient = FR4_DK
    loss_tangent = 0.02


class Copper35um(Conductor):
    """35 um (1 oz) foil -- what single-sided copper-clad laminate ships with."""

    thickness = 0.035
    roughness = 0.01


class TonerTransferStackup(Stackup):
    """Declared top-to-bottom, so ``jumpers`` is layer 0 and ``etched`` layer 1.

    Only ``etched`` is really manufactured.  ``jumpers`` exists so the router has
    somewhere to put a crossing it cannot resolve on one face; those segments are
    built as wire links by hand.
    """

    jumpers = Copper35um(name="L0-Jumper wires (not etched)")
    core = FR4(thickness=1.6)
    etched = Copper35um(name="L1-Etched copper (toner transfer)")


class TonerTransferRules(FabricationConstraints):
    """Hand-etching floor, not a fab-house spec.

    These are deliberately coarse: the limiting step is how much detail survives
    the toner transfer and the etch bath, not a photoplotter.
    """

    # A 0.5 mm track survives transfer reliably; below that toner pinholes let
    # the etchant through and open the trace.
    min_copper_width = 0.5
    # Narrow gaps are where leftover toner bridges two nets.
    min_copper_copper_space = 0.5
    min_copper_hole_space = 0.5
    min_copper_edge_space = 1.0

    # Hand drilling wanders, so the ring has to absorb the error; there is no
    # plating to rescue a broken one.
    #
    # 0.4 mm rather than 0.5 because 0.5 is not reachable on a 2.54 mm grid: the
    # generated through-hole pad is 1.8 mm over a 1.0 mm drill, and the two ways
    # to widen the ring both break something else.  A 2.0 mm pad leaves only
    # 0.54 mm between adjacent header pads, under BASE_CLEARANCE; an 0.8 mm drill
    # is too tight for the thicker leads (terminal blocks, regulator tabs).  With
    # 0.4 mm the drill can wander 0.2 mm off centre and still land inside copper,
    # which is what a centre punch buys you.
    min_annular_ring = 0.4
    min_drill_diameter = 0.8
    min_hole_to_hole = 0.6

    # Everything on this board is through-hole on a 2.54 mm grid or wider.
    min_pitch_leaded = 2.54
    min_pitch_bga = 2.54

    # Bounded by the printer and the laminate sheet, not by a panel size.
    max_board_width = 200.0
    max_board_height = 300.0

    # Silkscreen is drawn for documentation only; nothing is printed on copper.
    # 0.8 mm is what the generated footprints actually use, and since this layer
    # is only ever printed on paper as a placement guide -- never transferred --
    # legibility at 1:1 is the whole requirement.  Holding it at 1.5 mm just
    # produced a hundred DRC errors against JitX's own footprints.
    min_silkscreen_width = 0.3
    min_silk_solder_mask_space = 0.0
    min_silkscreen_text_height = 0.8

    # No soldermask is applied at all.
    solder_mask_registration = 0.0
    min_soldermask_opening = 0.0
    min_soldermask_bridge = 0.0

    min_th_pad_expand_outer = 0.5
    min_pth_pin_solder_clearance = 0.0


# Microstrip over the FR-4 core; impedance is irrelevant at seismic bandwidth
# and is recorded only because RoutingStructure requires a target.
_VELOCITY = phase_velocity((FR4_DK + 1) / 2)

#: The etched face.  Both routing structures are declared on this layer only, so
#: a constrained net has no structure available on the jumper layer.
ETCHED_LAYER = 1
JUMPER_LAYER = 0


def length_to_delay(millimetres: float) -> float:
    """Propagation delay, in seconds, of a microstrip run of the given length.

    Used to express a length-matching budget (which is what the geophone inputs
    actually need) in the time units the SI constraints take.
    """
    return millimetres / _VELOCITY


class TesisTonerTransferSubstrate(Substrate):
    """Substrate for the single-sided, home-etched carrier."""

    stackup = TonerTransferStackup()
    constraints = TonerTransferRules()

    # Default signal track. Wide enough to etch and to hand-solder without
    # lifting. Keep in step with rules.SIGNAL_TRACE_WIDTH.
    RS_SIGNAL = RoutingStructure(
        name="Toner-transfer signal track",
        impedance=50 * ohm,
        layers={
            ETCHED_LAYER: RoutingStructure.Layer(
                trace_width=1.0,
                clearance=0.6,
                velocity=_VELOCITY,
                insertion_loss=0.02,
            )
        },
    )

    # Power and ground. Carries the 5 V rail for both dev kits, and a fat track
    # is also far more tolerant of an over-etched spot.
    # Keep in step with rules.POWER_TRACE_WIDTH.
    RS_POWER = RoutingStructure(
        name="Toner-transfer power track",
        impedance=50 * ohm,
        layers={
            ETCHED_LAYER: RoutingStructure.Layer(
                trace_width=2.0,
                clearance=0.6,
                velocity=_VELOCITY,
                insertion_loss=0.02,
            )
        },
    )
