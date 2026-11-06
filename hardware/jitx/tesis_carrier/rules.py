"""Board rules for the single-sided, home-etched prototype.

Two separate things live here:

* **Net-class tags** -- a small inheritance hierarchy, not a flat row of
  siblings, so a rule written against ``AnalogTag`` automatically covers the
  reference nets too.
* **The rule set itself** -- widths, clearances, thermal relief and the
  jumper-layer penalty, all as ``design_constraint`` objects attached to the
  Design.

Every number is driven by the process, which is toner transfer onto single-sided
copper-clad FR-4 followed by a ferric-chloride etch, with hand drilling and hand
soldering.  That process, not signal integrity, is the binding constraint at the
bandwidth this board works at (tens of Hz).
"""

from jitx.constraints import (
    AnyObject,
    DesignConstraint,
    IsPad,
    IsPour,
    IsTrace,
    OnLayer,
    Tag,
    design_constraint,
)

from .spec import NetClass
from .substrate import JUMPER_LAYER, TesisTonerTransferSubstrate


# Only tags that are actually assigned to an object or named by a rule exist in
# the engine's tag table, so there is deliberately no abstract base class here --
# an unused intermediate tag makes the build fail with "does not exist in table".
# The one inheritance edge below is real: it is used by the analog/digital rule.


class PowerTag(Tag):
    """Supply rails: +5 V from USB, +3V3 from the ESP32, the 2.048 V reference."""


class GroundTag(Tag):
    """The single ground net, which is also the pour."""


class AnalogTag(Tag):
    """Geophone signal chain, terminal to ADC input."""


class AnalogRefTag(AnalogTag):
    """Bias and calibration references.

    Subclasses :class:`AnalogTag` on purpose: everything that keeps the signal
    chain clean must also apply to the references that set its operating point,
    and inheritance says that once instead of duplicating each rule.
    """


class DigitalTag(Tag):
    """I2C, UART, sync, microSD, OLED and the local buttons."""


#: Which tag class carries each net class.  Keyed by the enum member, so adding
#: a NetClass without a tag is an immediate KeyError rather than a silent miss.
TAG_FOR_NET_CLASS: dict[NetClass, type[Tag]] = {
    NetClass.POWER: PowerTag,
    NetClass.GROUND: GroundTag,
    NetClass.ANALOG: AnalogTag,
    NetClass.ANALOG_REF: AnalogRefTag,
    NetClass.DIGITAL: DigitalTag,
}


# --------------------------------------------------------------------------
# Geometry, in mm.  These sit above the fabrication floor in
# TonerTransferRules; the floor is what the process cannot do at all, these are
# what the board should actually use.
# --------------------------------------------------------------------------

#: General signal track.  0.5 mm is the etch floor; this sits well above it so a
#: toner pinhole or an over-etched spot narrows the track instead of opening it.
#: Nothing is lost by going wide: at BASE_CLEARANCE no track fits between two
#: adjacent 2.54 mm header pads anyway.  With the 1.8 mm pads this board uses
#: the gap is 2.54 - 1.8 = 0.74 mm, and even a 0.5 mm track needs 0.5 + 2*0.6 =
#: 1.7 mm, so the router goes around pad rows regardless of track width.
SIGNAL_TRACE_WIDTH = 1.0

#: Supplies and ground.  Feeds two dev kits, and a wide track also survives a
#: pinhole in the toner that would open a thin one.
POWER_TRACE_WIDTH = 2.0

#: Default copper-to-copper gap.  Below ~0.5 mm, leftover toner bridges nets.
BASE_CLEARANCE = 0.6

#: Analog-to-digital separation.  The geophone signal is microvolts before the
#: PGA, so the SPI and I2C edges are kept physically away from it.  1.5 mm is a
#: real separation while still leaving the router a corridor; at 2.5 mm the two
#: groups could not share any channel and routes started coming back
#: unrealizable.
ANALOG_DIGITAL_CLEARANCE = 1.5

#: Jumper-layer penalty.  Nothing on layer 0 is etched -- every segment there is
#: a wire to cut, strip and solder -- so it must be unattractive.  But it is
#: also the escape hatch for a crossing that cannot be resolved on one face, so
#: it has to stay *possible*: at 3 mm the penalty was strong enough to make
#: jumper routes physically unrealizable, which defeats the point.
JUMPER_CLEARANCE = 1.2
JUMPER_TRACE_WIDTH = 1.0

#: Thermal relief for the ground pour.  Without it a through-hole pad sunk in a
#: plane wicks the iron's heat away and simply will not take solder by hand.
THERMAL_RELIEF_GAP = 0.5
THERMAL_RELIEF_SPOKE_WIDTH = 0.8
THERMAL_RELIEF_SPOKES = 4

#: Smallest pour feature to keep.  Anything thinner etches away into loose
#: copper hairs that lift and short neighbouring tracks.
POUR_MIN_FEATURE = 0.6


def board_rules(substrate: TesisTonerTransferSubstrate) -> list[DesignConstraint]:
    """Build the board-wide rule set.

    Ordered from most general to most specific; where two rules match the same
    object, the higher ``priority`` wins.
    """
    return [
        # 1. Baseline track width for anything not otherwise constrained.
        design_constraint(IsTrace, name="base-trace").trace_width(SIGNAL_TRACE_WIDTH),
        # 2. Supplies and ground go wider.  Priority beats rule 1.
        design_constraint(PowerTag() | GroundTag(), priority=1, name="power-trace").trace_width(
            POWER_TRACE_WIDTH
        ),
        # 3. Baseline copper-to-copper gap.
        design_constraint(AnyObject, AnyObject, name="base-clearance").clearance(BASE_CLEARANCE),
        # 4. Keep the digital edges away from the geophone chain.  Applies to
        #    AnalogRefTag as well, by inheritance.
        design_constraint(AnalogTag(), DigitalTag(), priority=1, name="analog-digital").clearance(
            ANALOG_DIGITAL_CLEARANCE
        ),
        # 5. Hand-solderable pads in the pour.  Not optional on this board.
        design_constraint(IsPad, name="thermal-relief").thermal_relief(
            THERMAL_RELIEF_GAP,
            THERMAL_RELIEF_SPOKE_WIDTH,
            THERMAL_RELIEF_SPOKES,
        ),
        # 6. Drop pour slivers the etch would turn into copper hairs.
        design_constraint(IsPour, name="pour-slivers").pour_feature_size(POUR_MIN_FEATURE),
        # 7/8. Make the jumper layer expensive so the router treats it as the
        #      last resort it physically is.
        design_constraint(OnLayer(JUMPER_LAYER), priority=2, name="jumper-width").trace_width(
            JUMPER_TRACE_WIDTH
        ),
        design_constraint(
            OnLayer(JUMPER_LAYER), AnyObject, priority=2, name="jumper-keepaway"
        ).clearance(JUMPER_CLEARANCE),
    ]
