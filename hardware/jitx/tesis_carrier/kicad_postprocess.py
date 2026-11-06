"""Push the JitX board rules down into the exported KiCad project.

JitX writes a KiCad project that carries only the *fabrication floor* from
``substrate.TonerTransferRules`` -- one ``Default`` net class at the floor
values (0.5 mm track, 0.5 mm clearance) with every net assigned to it.  The
design layer from ``rules.py`` -- per-class track widths, the analog/digital
separation, the jumper-layer penalty, thermal relief -- is not exported at all.

Freerouting reads the Specctra DSN that KiCad generates *from* those settings,
so without this step the autorouter routes the whole board at the etch floor and
ignores every rule the design actually declares.

Run it after each JitX export::

    python -m tesis_carrier.kicad_postprocess

It is idempotent: re-running overwrites the generated blocks and leaves
everything else in the project untouched.  Close KiCad first -- KiCad rewrites
``.kicad_pro`` from memory when the project is saved or closed, which would
discard whatever this script wrote.

Constants are read out of ``rules.py`` / ``substrate.py`` / ``spec.py`` with
``ast``, not by importing them, so this runs without the ``jitx`` package
installed.  Those three modules stay the single source of truth: change a width
there, re-run this, and KiCad follows.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path


PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent
KICAD_DIR = (
    PROJECT_DIR
    / "designs"
    / "tesis_carrier.main.TesisCarrier"
    / "kicad"
)

#: How JitX stackup layers land in the exported KiCad board.  ``TonerTransferStackup``
#: declares ``jumpers`` first and ``etched`` second, so JitX layer 0 -> KiCad F.Cu and
#: JitX layer 1 -> KiCad B.Cu.  The ground pour lands on B.Cu in the export, which is
#: the independent confirmation that B.Cu is the face that actually gets etched.
#:
#: Components sit on the top face and the copper is on the bottom, which is the normal
#: arrangement for a through-hole board: leads are soldered on the copper side, and a
#: jumper wire is soldered across the component side where a crossing cannot be
#: resolved in one layer.  Swap these two names if you decide to build it the other way
#: round -- but move the ground pour with them, or the pour ends up on the wire face.
KICAD_ETCHED_LAYER = "B.Cu"
KICAD_JUMPER_LAYER = "F.Cu"

#: KiCad net class name for each ``spec.NetClass`` member.
KICAD_CLASS_FOR_NET_CLASS = {
    "POWER": "Power",
    "GROUND": "Ground",
    "ANALOG": "Analog",
    "ANALOG_REF": "AnalogRef",
    "DIGITAL": "Digital",
}

#: Nets the JitX exporter emits under a generated name instead of the one declared in
#: ``spec.NET_CLASSES``, so they cannot be matched by name.  Resolved by looking at what
#: each one connects to in the exported board:
#:
#: * ``ADJ``                 -- the AMS1117 ADJ pin (pads ADJ/TAB/VIN/VOUT), i.e. VREF_ADJ
#: * ``parts['RV1']_p[1]``   -- the gain trimmer wiper, i.e. BP_GAIN_ADJ
#: * ``parts['C1']_p[1]``    -- the input coupling cap, i.e. BP_COUPLE
#: * ``p[1]``                -- the low-pass series node, i.e. LP_A
GENERATED_NET_CLASS = {
    "ADJ": "ANALOG_REF",
    "parts['RV1']_p[1]": "ANALOG",
    "parts['C1']_p[1]": "ANALOG",
    "p[1]": "ANALOG",
}

#: Via geometry.  There is no plating: a "via" here is a hand-drilled hole with a wire
#: soldered on both faces, which is the same physical thing as a jumper end.  Sized off
#: the drill floor plus a full annular ring on each side, so a wandering hand drill
#: still lands inside copper.
VIA_DRILL = 0.8
VIA_DIAMETER = 1.8


def _literal_assignments(body: list[ast.stmt]) -> dict[str, float | int | str]:
    """Plain ``NAME = <literal>`` statements in a module or class body, by name.

    Anything that needs evaluation is skipped rather than executed, which is what
    keeps this free of the ``jitx`` import.
    """
    out: dict[str, float | int | str] = {}
    for node in body:
        targets = (
            [node.target] if isinstance(node, ast.AnnAssign) else
            node.targets if isinstance(node, ast.Assign) else
            []
        )
        value = getattr(node, "value", None)
        if value is None:
            continue
        try:
            literal = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            continue
        if not isinstance(literal, (int, float, str)):
            continue
        for target in targets:
            if isinstance(target, ast.Name):
                out[target.id] = literal
    return out


def _module_constants(path: Path) -> dict[str, float | int | str]:
    """Literal constants in ``path``, flattening class bodies into the module scope.

    ``rules.py`` keeps its geometry at module level while ``substrate.py`` keeps the
    fabrication floor inside ``TonerTransferRules``.  Both are wanted by name and the
    names do not collide, so one flat namespace is enough.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = _literal_assignments(tree.body)
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            out.update(_literal_assignments(node.body))
    return out


def _net_classes(spec_path: Path) -> dict[str, str]:
    """``spec.NET_CLASSES`` as ``{net name: NetClass member name}``."""
    tree = ast.parse(spec_path.read_text(encoding="utf-8"))
    for node in tree.body:
        targets = (
            [node.target] if isinstance(node, ast.AnnAssign) else
            node.targets if isinstance(node, ast.Assign) else
            []
        )
        if not any(isinstance(t, ast.Name) and t.id == "NET_CLASSES" for t in targets):
            continue
        mapping: dict[str, str] = {}
        for key, value in zip(node.value.keys, node.value.values):
            # Every value is a NetClass.MEMBER attribute access.
            mapping[ast.literal_eval(key)] = value.attr
        return mapping
    raise SystemExit(f"NET_CLASSES not found in {spec_path}")


def strip_degenerate_edge_cuts(board_path: Path) -> int:
    """Delete zero-length ``fp_line`` segments and report how many went.

    JitX emits the micro-USB slot outline with four lines whose start and end are
    the same point.  KiCad counts them as part of the board outline, so it reports
    "Board outline is malformed" and Freerouting inherits a broken boundary from
    the DSN.  Each slot is already closed by its own two real lines and four arcs,
    so removing the degenerate ones changes no geometry.

    Only exactly-zero-length segments are touched; anything with real extent is
    left alone, which keeps this safe to run over a hand-edited board.
    """
    text = board_path.read_text(encoding="utf-8")

    # An fp_line block nests parens several levels deep -- (stroke (width ..) (type ..))
    # alone is two -- so the extent is found by counting, not by a regex tail.
    coords = re.compile(
        r"\(fp_line\s*\(start ([-\d.]+) ([-\d.]+)\)\s*\(end ([-\d.]+) ([-\d.]+)\)"
    )

    cuts: list[tuple[int, int]] = []
    for match in coords.finditer(text):
        x1, y1, x2, y2 = match.group(1, 2, 3, 4)
        if (x1, y1) != (x2, y2):
            continue
        depth, index = 0, match.start()
        while True:
            if text[index] == "(":
                depth += 1
            elif text[index] == ")":
                depth -= 1
                if depth == 0:
                    break
            index += 1
        # Swallow the surrounding indentation and newline so no blank line is left.
        start = text.rfind("\n", 0, match.start()) + 1
        end = index + 1
        if text[end:end + 1] == "\n":
            end += 1
        cuts.append((start, end))

    if not cuts:
        return 0

    cleaned = text
    for start, end in reversed(cuts):
        cleaned = cleaned[:start] + cleaned[end:]
    board_path.write_text(cleaned, encoding="utf-8")
    return len(cuts)


def _footprint_spans(text: str) -> list[tuple[int, int]]:
    """Character ranges covered by each top-level ``(footprint ...)`` block."""
    spans: list[tuple[int, int]] = []
    for match in re.finditer(r"\(footprint ", text):
        start = match.start()
        if spans and start < spans[-1][1]:
            continue  # already inside a block found earlier
        depth, index = 0, start
        while True:
            if text[index] == "(":
                depth += 1
            elif text[index] == ")":
                depth -= 1
                if depth == 0:
                    break
            index += 1
        spans.append((start, index + 1))
    return spans


def strip_stale_board_copper(board_path: Path) -> int:
    """Delete board-level filled polygons on the etched layer, and count them.

    ``main.py`` states plainly that this revision carries no ground pour and no
    guard copper: on a single-sided board every piece of fixed copper is space the
    router cannot use on the one face it has, and it has to close 41 nets there.
    An export made before that decision still carries a 2 mm VREF guard ring around
    the geophone input, so the board on disk contradicts its own source.

    Only *board-level* polygons are considered.  Custom pad shapes are also stored
    as ``gr_poly`` but live inside footprint blocks, and removing those would
    silently delete copper the pads need.
    """
    text = board_path.read_text(encoding="utf-8")
    spans = _footprint_spans(text)

    cuts: list[tuple[int, int]] = []
    for match in re.finditer(r"\(gr_poly\b", text):
        start = match.start()
        if any(a <= start < b for a, b in spans):
            continue
        depth, index = 0, start
        while True:
            if text[index] == "(":
                depth += 1
            elif text[index] == ")":
                depth -= 1
                if depth == 0:
                    break
            index += 1
        block = text[start:index + 1]
        if f'(layer "{KICAD_ETCHED_LAYER}")' not in block:
            continue
        line_start = text.rfind("\n", 0, start) + 1
        end = index + 1
        if text[end:end + 1] == "\n":
            end += 1
        cuts.append((line_start, end))

    if not cuts:
        return 0

    cleaned = text
    for start, end in reversed(cuts):
        cleaned = cleaned[:start] + cleaned[end:]
    board_path.write_text(cleaned, encoding="utf-8")
    return len(cuts)


def _base_class(name: str, track_width: float, clearance: float) -> dict:
    """One KiCad net class.  Diff-pair fields are required by the schema but unused."""
    return {
        "bus_width": 12,
        "clearance": clearance,
        "diff_pair_gap": clearance,
        "diff_pair_via_gap": clearance,
        "diff_pair_width": track_width,
        "line_style": 0,
        "microvia_diameter": 0.01,
        "microvia_drill": 0.0,
        "name": name,
        "pcb_color": "rgba(0, 0, 0, 0.000)",
        "priority": -1,
        "schematic_color": "rgba(0, 0, 0, 0.000)",
        "track_width": track_width,
        "tuning_profile": "",
        "via_diameter": VIA_DIAMETER,
        "via_drill": VIA_DRILL,
        "wire_width": 6,
    }


def build_net_settings(rules: dict, net_classes: dict[str, str], patterns: list[str]) -> dict:
    """Net classes plus the pattern -> class assignment for every net in the board.

    ``patterns`` is the list of net names already present in the project, taken
    verbatim so the generated-name nets keep matching.
    """
    signal = float(rules["SIGNAL_TRACE_WIDTH"])
    power = float(rules["POWER_TRACE_WIDTH"])
    clearance = float(rules["BASE_CLEARANCE"])

    width_for_class = {
        "Default": signal,
        "Power": power,
        "Ground": power,
        "Analog": signal,
        "AnalogRef": signal,
        "Digital": signal,
    }
    classes = [_base_class(n, w, clearance) for n, w in width_for_class.items()]

    assignments = []
    unresolved = []
    for pattern in patterns:
        member = net_classes.get(pattern) or GENERATED_NET_CLASS.get(pattern)
        if member is None:
            unresolved.append(pattern)
            kicad_class = "Default"
        else:
            kicad_class = KICAD_CLASS_FOR_NET_CLASS[member]
        assignments.append({"netclass": kicad_class, "pattern": pattern})

    return {
        "classes": classes,
        "meta": {"version": 5},
        "net_colors": None,
        "netclass_assignments": None,
        "netclass_patterns": assignments,
    }, unresolved


def build_dru(rules: dict) -> str:
    """The rules KiCad net classes cannot express, as a ``.kicad_dru`` file.

    A KiCad net class carries one clearance that applies against everything, so the
    analog-to-digital separation and the jumper-layer penalty -- both of which are
    relationships, not properties of a single net -- have to be custom rules.
    """
    analog_digital = float(rules["ANALOG_DIGITAL_CLEARANCE"])
    base = float(rules["BASE_CLEARANCE"])
    jumper_clearance = float(rules["JUMPER_CLEARANCE"])
    jumper_width = float(rules["JUMPER_TRACE_WIDTH"])
    signal = float(rules["SIGNAL_TRACE_WIDTH"])

    analog = "(A.NetClass == 'Analog' || A.NetClass == 'AnalogRef')"
    analog_b = "(B.NetClass == 'Analog' || B.NetClass == 'AnalogRef')"

    return f"""(version 1)

# Generated by tesis_carrier/kicad_postprocess.py -- do not hand-edit.
# Values come from tesis_carrier/rules.py; change them there and re-run.
#
# Process: toner transfer onto single-sided copper-clad FR-4, ferric-chloride
# etch, hand drilling, hand soldering.  {KICAD_ETCHED_LAYER} is the face that is
# actually etched.  {KICAD_JUMPER_LAYER} is not manufactured as copper: every
# segment there is a wire to cut, strip and solder by hand.

# Baseline copper-to-copper gap.  Below roughly this, leftover toner bridges two
# nets during transfer and the etch cannot open the gap again.
(rule "base-clearance"
    (constraint clearance (min {base}mm)))

# The geophone signal is microvolts before the PGA, so the SPI/I2C edges are kept
# physically away from it.  Both orderings are spelled out rather than relying on
# KiCad testing the swapped pair.
(rule "analog-digital-separation"
    (constraint clearance (min {analog_digital}mm))
    (condition "({analog} && B.NetClass == 'Digital') ||
                (A.NetClass == 'Digital' && {analog_b})"))

# Etched face: nothing narrower than the design track.  A thinner track is a
# toner pinhole away from being an open circuit.
(rule "etched-min-track"
    (layer "{KICAD_ETCHED_LAYER}")
    (constraint track_width (min {signal}mm)))

# Jumper face: made of wire, so it is deliberately expensive.  The wider gap is
# what keeps the router treating it as the last resort it physically is, and it
# also leaves room to actually get a soldering iron in between two wires.
(rule "jumper-min-track"
    (layer "{KICAD_JUMPER_LAYER}")
    (constraint track_width (min {jumper_width}mm)))

(rule "jumper-keepaway"
    (layer "{KICAD_JUMPER_LAYER}")
    (constraint clearance (min {jumper_clearance}mm)))

# There is no plating, so a via is a hand-drilled hole with a wire through it.
# It stays legal because it is how a net crosses faces, but it must be big enough
# for a wandering hand drill to land inside its own annular ring.  Scoped to vias
# on purpose -- the through-hole pads are on a 2.54 mm grid and cannot reach this
# ring without closing the gap to their neighbour (see substrate.min_annular_ring).
(rule "hand-drilled-via"
    (condition "A.Type == 'Via'")
    (constraint via_diameter (min {VIA_DIAMETER}mm))
    (constraint annular_width (min 0.5mm)))
"""


def main() -> int:
    rules = _module_constants(PACKAGE_DIR / "rules.py")
    substrate = _module_constants(PACKAGE_DIR / "substrate.py")
    net_classes = _net_classes(PACKAGE_DIR / "spec.py")

    pro_path = next(KICAD_DIR.glob("*.kicad_pro"))
    project = json.loads(pro_path.read_text(encoding="utf-8"))

    existing = project["net_settings"].get("netclass_patterns") or []
    patterns = [entry["pattern"] for entry in existing]
    if not patterns:
        raise SystemExit(
            f"{pro_path.name} has no netclass_patterns -- re-export from JitX first."
        )

    net_settings, unresolved = build_net_settings(rules, net_classes, patterns)
    project["net_settings"] = net_settings

    design = project["board"]["design_settings"]

    # Most of the fabrication floor JitX exports is already right; pin the values
    # that must track the substrate class, including the two that JitX exports at a
    # level its own generated footprints cannot meet (annular ring and silk text).
    design["rules"]["min_track_width"] = float(substrate.get("min_copper_width", 0.5))
    design["rules"]["min_via_diameter"] = VIA_DIAMETER
    design["rules"]["min_via_annular_width"] = float(substrate["min_annular_ring"])
    design["rules"]["min_text_height"] = float(substrate["min_silkscreen_text_height"])
    design["rules"]["min_text_thickness"] = float(substrate["min_silkscreen_width"]) / 4

    # Widths offered in the track-width dropdown, for the hand-routing that follows
    # the autorouter.
    signal = float(rules["SIGNAL_TRACE_WIDTH"])
    power = float(rules["POWER_TRACE_WIDTH"])
    design["track_widths"] = sorted({signal, power, power + 0.5, power + 1.0})
    design["via_dimensions"] = [{"diameter": VIA_DIAMETER, "drill": VIA_DRILL}]

    # Neither silkscreen nor soldermask is manufactured -- the silk layer is printed
    # on paper as a placement guide and nothing is ever applied over the copper.  The
    # checks that police how silk interacts with copper and mask are therefore not
    # findings about this board, and left at "warning" they bury the ones that are:
    # they accounted for 297 of 338 violations.
    for check in ("silk_over_copper", "silk_overlap", "silk_edge_clearance",
                  "solder_mask_bridge"):
        design["rule_severities"][check] = "ignore"

    # Pour settings.  Thermal relief is not optional here: a through-hole pad sunk
    # straight into a plane wicks the iron's heat away and will not take solder.
    zones = design["defaults"]["zones"]
    zones["thermal_relief_gap"] = float(rules["THERMAL_RELIEF_GAP"])
    zones["thermal_relief_spoke_width"] = float(rules["THERMAL_RELIEF_SPOKE_WIDTH"])
    zones["min_thickness"] = float(rules["POUR_MIN_FEATURE"])
    zones["min_clearance"] = float(rules["BASE_CLEARANCE"])
    zones["pad_connection"] = 1  # thermal reliefs, not solid fill

    pro_path.write_text(json.dumps(project, indent=2) + "\n", encoding="utf-8")

    dru_path = pro_path.with_suffix(".kicad_dru")
    dru_path.write_text(build_dru(rules), encoding="utf-8")

    board_path = next(KICAD_DIR.glob("*.kicad_pcb"))
    degenerate = strip_degenerate_edge_cuts(board_path)
    stale_copper = strip_stale_board_copper(board_path)

    print(f"{board_path.name}: {degenerate} zero-length Edge.Cuts segments, "
          f"{stale_copper} stale board polygons removed")
    print(f"{pro_path.name}: {len(net_settings['classes'])} net classes, "
          f"{len(net_settings['netclass_patterns'])} nets assigned")
    print(f"{dru_path.name}: written")
    print(f"  signal {signal} mm / power {power} mm / clearance "
          f"{rules['BASE_CLEARANCE']} mm")
    print(f"  etched face {KICAD_ETCHED_LAYER}, jumper face {KICAD_JUMPER_LAYER}")
    if unresolved:
        print(f"  WARNING: no class for {unresolved}, left on Default")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
