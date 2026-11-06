"""Buildable JITX 4.2 design for the Tesis PSoC/ESP32 carrier."""

from jitx.anchor import Anchor
from jitx.board import Board
from jitx.circuit import Circuit, SchematicGroup
from jitx.component import Component
from jitx.design import Design
from jitx.feature import Cutout, Silkscreen
from jitx.net import Net, Port
from jitx.paper import Paper
from jitx.schematic import AuthorRow, AuthorTable, DataCell, SchematicTemplate
from jitx.shapes.composites import rectangle
from jitx.shapes.primitive import Circle, Polyline, Text
from jitx.symbol import Symbol, SymbolOrientation

from .components import (
    AMS1117ADJ,
    GeophoneTerminalTH,
    HeaderTH,
    OLEDSSD1306SPI,
    PotentiometerTH,
    TwoTerminalTH,
    UIButtonTH,
    VREFNetSymbol,
    make_esp32_kit,
    make_psoc_kit,
)
from .rules import TAG_FOR_NET_CLASS, board_rules
from .spec import (
    BOARD_HEIGHT,
    BOARD_WIDTH,
    ESP32_PIN_NAMES,
    NAMED_PART_PINS,
    NET_CLASSES,
    NET_ENDPOINTS,
    PARTS,
    PLACEMENTS,
    PSOC_PIN_NAMES,
    SUBSYSTEM_PARTS,
    SUBSYSTEM_PORT_NETS,
    SUBSYSTEM_PUBLIC_INTERFACES,
    TOP_LEVEL_PARTS,
)
from .substrate import TesisTonerTransferSubstrate


# Deliberately NO length-matching constraint on IN_P/IN_N.
#
# The geophone input is differential, so the instinct is to match the two runs.
# It buys nothing here: the signal band is tens of Hz, where a wavelength is
# kilometres, so a few mm of difference between two ~250 mm tracks is not a
# measurable effect.  What does matter for a differential input is symmetry of
# impedance and of coupling to noise, and that comes from placement -- R2 and R3
# sit symmetrically.
#
# It also cannot be expressed cleanly: the real path branches at the bias
# divider, so it is a T rather than an ordered line, and a TopologyNet over just
# the endpoints reports "incomplete topology segments".

# No VREF guard ring on this revision.  It was fixed copper the router could not
# move around, and it cost more in routing space and export trouble than the
# leakage it was meant to catch.  The geophone guard that actually matters is
# still there: J4's centre terminal is driven at VREF, which guards the cable.
# Revisit on the SMD board, where the input stage is compact enough for a ring
# to be small and local.


def _zone_silkscreen(
    label: str, x0: float, y0: float, x1: float, y1: float
) -> tuple[Silkscreen, ...]:
    """Outline plus caption marking one functional area on the board."""
    return (
        Silkscreen(Polyline(0.25, [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])),
        Silkscreen(Text(label, 1.2, Anchor.C).at((x0 + x1) / 2.0, y1 - 3.0)),
    )


class CarrierBoard(Board):
    """200 x 300 mm prototype outline with four M3 mounting holes.

    Deliberately the full sheet the user is willing to etch: area costs nothing
    here, and the space is what keeps every joint reachable with an iron and
    every node reachable with a probe.  The SMD revision is where this shrinks.
    """

    shape = rectangle(BOARD_WIDTH, BOARD_HEIGHT, radius=3.0)
    signal_area = rectangle(BOARD_WIDTH - 4.0, BOARD_HEIGHT - 4.0, radius=2.0)
    mounting_holes = [
        Cutout(Circle(diameter=3.2).at(x, y))
        for x, y in (
            (-BOARD_WIDTH / 2 + 8.0, -BOARD_HEIGHT / 2 + 8.0),
            (BOARD_WIDTH / 2 - 8.0, -BOARD_HEIGHT / 2 + 8.0),
            (-BOARD_WIDTH / 2 + 8.0, BOARD_HEIGHT / 2 - 8.0),
            (BOARD_WIDTH / 2 - 8.0, BOARD_HEIGHT / 2 - 8.0),
        )
    ]


class CarrierSchematicTemplate(SchematicTemplate):
    """Compact sheet so each documented functional block gets one page."""

    name = "Tesis Carrier Functional Sheets"
    width = 145
    height = 125
    table = AuthorTable(rows=[AuthorRow(cells=[DataCell(value=">TITLE")])])


class SubsystemInterfaceSymbol(Symbol):
    """Useful page-size guide documenting the public hierarchy contract."""

    orientation = SymbolOrientation(0)

    def __init__(self, title: str, public_ports: tuple[str, ...]):
        width = 80.0
        height = 65.0
        x = width / 2.0
        y = height / 2.0
        self.outline = Polyline(
            0.15,
            [(-x, -y), (x, -y), (x, y), (-x, y), (-x, -y)],
        )
        self.title = Text(title.upper(), 1.2, Anchor.C).at(0.0, y - 4.0)
        self.subtitle = Text("HIERARCHY PORTS", 0.75, Anchor.C).at(0.0, y - 8.0)
        self.port_labels = [
            Text(port_name, 0.75, Anchor.W).at(-x + 5.0, y - 13.0 - index * 3.0)
            for index, port_name in enumerate(public_ports)
        ]


class SubsystemInterfaceComponent(Component):
    """Schematic-only documentation block; excluded from PCB and BOM."""

    in_bom = False
    soldered = False
    reference_designator_prefix = "DOC"

    def __init__(self, title: str, public_ports: tuple[str, ...]):
        self.value = title
        self.symbol = SubsystemInterfaceSymbol(title, public_ports)

    section_silkscreen = [
        # Functional divisions are board silkscreen only; they do not belong
        # to any component footprint and have no electrical meaning.  Kept in
        # step with PLACEMENTS -- a box drawn around the wrong parts is worse
        # than no box at all.
        *_zone_silkscreen("RBIAS / GEOPHONE INPUT", -92.0, 118.0, -24.0, 146.0),
        *_zone_silkscreen("SIGNAL CONDITIONING", -94.0, 64.0, 42.0, 116.0),
        *_zone_silkscreen("LOW-PASS FILTER", -94.0, 34.0, 36.0, 62.0),
        *_zone_silkscreen("VREF 2.048V REGULATOR", -94.0, 2.0, -8.0, 30.0),
    ]


def _make_part(reference: str):
    spec = PARTS[reference]
    match spec.kind:
        case "psoc-kit":
            return make_psoc_kit()
        case "esp32-kit":
            return make_esp32_kit()
        case "oled-spi":
            return OLEDSSD1306SPI()
        case "ldo-adj":
            return AMS1117ADJ(reference, spec.value)
        case "resistor":
            return TwoTerminalTH(
                reference,
                spec.value,
                family="Axial_DIN0207_P10.16",
                pitch=10.16,
                body_width=7.0,
                body_height=2.8,
            )
        case "capacitor":
            return TwoTerminalTH(
                reference,
                spec.value,
                family="Disc_Capacitor_P5",
                pitch=5.0,
                body_width=5.5,
                body_height=2.5,
            )
        case "polar-cap":
            # The part's leads are on a 2.0 mm pitch, but the land pattern is not:
            # a 1.8 mm pad at 2.0 mm pitch leaves 0.2 mm of gap, which is a
            # guaranteed toner bridge and shorted every one of these caps to GND
            # in DRC.  Bending D5 radial leads out to the 2.54 mm grid is the
            # standard fix and restores the 0.74 mm gap the header pads get.
            return TwoTerminalTH(
                reference,
                spec.value,
                family="Radial_Capacitor_D5_P2.54",
                pitch=2.54,
                body_width=5.0,
                body_height=5.0,
                polarized=True,
            )
        case "polar-cap-large":
            return TwoTerminalTH(
                reference,
                spec.value,
                family="Radial_Capacitor_D10_P5",
                pitch=5.0,
                body_width=10.0,
                body_height=10.0,
                polarized=True,
            )
        case "potentiometer":
            return PotentiometerTH(reference, spec.value)
        case "ui-button":
            return UIButtonTH(reference, spec.value)
        case "geophone-terminal-3":
            return GeophoneTerminalTH(reference, spec.value)
        case "terminal-2":
            return HeaderTH(reference, spec.value, 2, pitch=5.0, horizontal=True)
        case "header-2":
            return HeaderTH(reference, spec.value, 2)
        case "header-6":
            return HeaderTH(reference, spec.value, 6)
        case _:
            raise ValueError(f"Unsupported part kind for {reference}: {spec.kind}")


def _part_port(part, reference: str, raw_pin: str) -> Port:
    if reference in ("A1", "A2") or reference in NAMED_PART_PINS:
        port = getattr(part, raw_pin)
    else:
        port = part.p[int(raw_pin)]
    assert isinstance(port, Port)
    return port


class FunctionalSubsystem(Circuit):
    """Hierarchical block with real, named ports and its own sheet.

    Subclasses declare every hierarchy port as an ordinary class attribute so
    the block renders in the hierarchical diagram as a box with named pins
    (``VREF``, ``SEo``, ...).  ``port_map`` returns those Port objects keyed by
    object -- never by a reconstructed name -- so neither this class nor the
    parent ever has to look a port up by string.
    """

    TITLE: str = ""
    KEY: str = ""

    def port_map(self) -> dict[Port, str]:
        """Map each declared hierarchy Port to the net name it carries."""
        raise NotImplementedError

    def root_source_ports(self) -> tuple[Port, ...]:
        """Ports the parent wires to its own root ports instead of to a net."""
        return ()

    def __init__(self):
        title = self.TITLE
        references = SUBSYSTEM_PARTS[self.KEY]
        public_ports = SUBSYSTEM_PUBLIC_INTERFACES[self.KEY]
        port_nets = SUBSYSTEM_PORT_NETS[self.KEY]

        self.parts = {reference: _make_part(reference) for reference in references}
        # Schematic-only block, but the exporter still demands a pose for every
        # instance.  It has no landpattern, so the position is never drawn --
        # it exists purely to satisfy that requirement.
        self.interface_guide = SubsystemInterfaceComponent(title, public_ports).at(0.0, 0.0)

        # Guard against the declared ports drifting from the audited spec.
        declared = self.port_map()
        if sorted(declared.values()) != sorted(port_nets.values()):
            raise ValueError(
                f"{self.KEY}: declared hierarchy ports do not match SUBSYSTEM_PORT_NETS"
            )

        for reference, part in self.parts.items():
            x, y, rotation = PLACEMENTS[reference]
            part.at(x, y, rotate=rotation)

        local_endpoints: dict[str, list[Port]] = {}
        connected_endpoints: set[str] = set()
        for net_name, endpoints in NET_ENDPOINTS.items():
            for endpoint in endpoints:
                reference, raw_pin = endpoint.split(":", maxsplit=1)
                if reference not in self.parts:
                    continue
                local_endpoints.setdefault(net_name, []).append(
                    _part_port(self.parts[reference], reference, raw_pin)
                )
                connected_endpoints.add(endpoint)

        internal_net_names = set(local_endpoints) | set(declared.values())
        self.nets = []
        for net_name in sorted(internal_net_names):
            port_endpoints = [
                port for port, internal_name in declared.items() if internal_name == net_name
            ]
            endpoints = list(local_endpoints.get(net_name, ())) + port_endpoints
            if len(endpoints) < 2:
                continue
            # No net inside a block claims a public name.  Where a hierarchy
            # port exists it already publishes the name, and the rest are
            # anonymous nodes between two passives (the series tap between R4
            # and C1, the MFB summing node, the pot wiper): naming them only
            # adds labels to the sheet.  The names stay in ``spec.py``, which is
            # where the topology is audited.
            self.nets.append(
                Net(
                    endpoints,
                    symbol=VREFNetSymbol() if net_name == "VREF" else None,
                )
            )

        for reference, pin_names in NAMED_PART_PINS.items():
            if reference not in self.parts:
                continue
            for pin_name in pin_names:
                if f"{reference}:{pin_name}" not in connected_endpoints:
                    getattr(self.parts[reference], pin_name).no_connect()

        # An explicit group inside the child circuit keeps the documentation
        # panel and all real components on the same functional sheet.
        self.page = SchematicGroup((*self.parts.values(), self.interface_guide))


class VRefRegulatorCircuit(FunctionalSubsystem):
    """AMS1117-ADJ generating the IDAC calibration reference.

    Datasheet Figure 2: ``VOUT = VREF * (1 + R2/R1) + IADJ * R2`` with R22 as R1
    (VOUT to ADJ) and R23 as R2 (ADJ to GND).  With 1.0k / 620R and the
    datasheet's 1.250 V / 60 uA that is 2.062 V -- the value ``psoc_hw.h``
    derives from the same two resistors.
    """

    TITLE = "VREF Regulator (AMS1117-ADJ)"
    KEY = "vref_regulator"

    V5_IN = Port()
    VREF_2V048 = Port()
    GND = Port()

    def port_map(self) -> dict[Port, str]:
        return {
            self.V5_IN: "+5V_USB",
            self.VREF_2V048: "VREF_2V048",
            self.GND: "GND",
        }


class RBiasCircuit(FunctionalSubsystem):
    """Geophone terminal and the two 50k bias resistors to VREF."""

    TITLE = "RBIAS / Geophone Input"
    KEY = "rbias"

    GEO_P = Port()
    GEO_N = Port()
    IN_P = Port()
    IN_N = Port()
    VREF = Port()
    PGA_REF = Port()
    VREF_2V048 = Port()
    GND = Port()

    def port_map(self) -> dict[Port, str]:
        return {
            self.GEO_P: "IN_P",
            self.GEO_N: "IN_N",
            self.IN_P: "IN_P",
            self.IN_N: "IN_N",
            self.VREF: "VREF",
            self.PGA_REF: "PGA_REF",
            self.VREF_2V048: "VREF_2V048",
            self.GND: "GND",
        }

    def root_source_ports(self) -> tuple[Port, ...]:
        # The parent drives these from its own GEO_P/GEO_N root ports.
        return (self.GEO_P, self.GEO_N)


class SignalConditioningCircuit(FunctionalSubsystem):
    """Band-pass, summing and PGAout stages between SEo and PGAo."""

    TITLE = "Signal Conditioning"
    KEY = "signal_conditioning"

    SEo = Port()
    BPm = Port()
    BPo = Port()
    SUMm = Port()
    SUMo = Port()
    PGAo = Port()
    PGAo_PSoC = Port()
    BP_REF = Port()
    SUM_REF = Port()
    VREF_2V048 = Port()
    GND = Port()

    def port_map(self) -> dict[Port, str]:
        return {
            self.SEo: "SEo",
            self.BPm: "BPm",
            self.BPo: "BPo",
            self.SUMm: "SUMm",
            self.SUMo: "SUMo",
            self.PGAo: "PGAo",
            self.PGAo_PSoC: "PGAo",
            self.BP_REF: "BP_REF",
            self.SUM_REF: "SUM_REF",
            self.VREF_2V048: "VREF_2V048",
            self.GND: "GND",
        }


class LowPassFilterCircuit(FunctionalSubsystem):
    """Multiple-feedback low-pass between PGAo and LPo."""

    TITLE = "Low-Pass Filter"
    KEY = "low_pass_filter"

    PGAo = Port()
    LPm = Port()
    LPo = Port()
    VREF = Port()
    LP_REF = Port()
    VREF_2V048 = Port()
    GND = Port()

    def port_map(self) -> dict[Port, str]:
        return {
            self.PGAo: "PGAo",
            self.LPm: "LPm",
            self.LPo: "LPo",
            self.VREF: "VREF",
            self.LP_REF: "LP_REF",
            self.VREF_2V048: "VREF_2V048",
            self.GND: "GND",
        }


class CommunicationCircuit(FunctionalSubsystem):
    """PSoC/ESP32 link: I2C, UART, sync, microSD and USB power."""

    TITLE = "Communication"
    KEY = "communication"

    PSOC_I2C_SCL = Port()
    PSOC_I2C_SDA = Port()
    PSOC_RX = Port()
    ESP_TX = Port()
    PSOC_SYNC = Port()
    ESP_SYNC = Port()
    SD_CS = Port()
    SD_MISO = Port()
    SD_MOSI = Port()
    SD_SCK = Port()
    AMUX_CAP = Port()
    V3V3_ESP = Port()
    V5_USB = Port()
    GND = Port()

    def port_map(self) -> dict[Port, str]:
        return {
            self.PSOC_I2C_SCL: "PSOC_I2C_SCL",
            self.PSOC_I2C_SDA: "PSOC_I2C_SDA",
            self.PSOC_RX: "ESP_TX_TO_PSOC_RX",
            self.ESP_TX: "ESP_TX_TO_PSOC_RX",
            self.PSOC_SYNC: "PSOC_SYNC_IN",
            self.ESP_SYNC: "PSOC_SYNC_IN",
            self.SD_CS: "SD_CS",
            self.SD_MISO: "SD_MISO",
            self.SD_MOSI: "SD_MOSI",
            self.SD_SCK: "SD_SCK",
            self.AMUX_CAP: "AMUX_CAP",
            self.V3V3_ESP: "+3V3_ESP",
            self.V5_USB: "+5V_USB",
            self.GND: "GND",
        }


class UICircuit(FunctionalSubsystem):
    """OLED SPI, four local buttons and their pull-ups."""

    TITLE = "User Interface / OLED"
    KEY = "ui"

    BTN_UP = Port()
    BTN_DOWN = Port()
    BTN_OK = Port()
    BTN_BACK = Port()
    OLED_SCK = Port()
    OLED_MOSI = Port()
    OLED_CS = Port()
    OLED_DC = Port()
    OLED_RESET = Port()
    V3V3_ESP = Port()
    GND = Port()

    def port_map(self) -> dict[Port, str]:
        return {
            self.BTN_UP: "BTN_UP",
            self.BTN_DOWN: "BTN_DOWN",
            self.BTN_OK: "BTN_OK",
            self.BTN_BACK: "BTN_BACK",
            self.OLED_SCK: "OLED_SCK",
            self.OLED_MOSI: "OLED_MOSI",
            self.OLED_CS: "OLED_CS",
            self.OLED_DC: "OLED_DC",
            self.OLED_RESET: "OLED_RESET",
            self.V3V3_ESP: "+3V3_ESP",
            self.GND: "GND",
        }


class CarrierCircuit(Circuit):
    """Top sheet: PSoC, ESP32 and five connected functional blocks."""

    def __init__(self):
        self.psoc = _make_part("A1")
        self.esp32 = _make_part("A2")
        for reference, part in (("A1", self.psoc), ("A2", self.esp32)):
            x, y, rotation = PLACEMENTS[reference]
            part.at(x, y, rotate=rotation)

        # Root-sheet passives: they decouple the PSoC's own Vref (Ref2V5) pin,
        # so they belong on the PSoC page rather than in an analog subsystem.
        # Declared as plain attributes so they keep their reference designator
        # as the public name instead of an indexed one.
        self.C6 = _make_part("C6")
        self.C7 = _make_part("C7")
        root_parts: tuple[tuple[str, Component], ...] = (("C6", self.C6), ("C7", self.C7))
        if tuple(reference for reference, _ in root_parts) != TOP_LEVEL_PARTS:
            raise ValueError("root-sheet parts drifted from TOP_LEVEL_PARTS")
        for reference, part in root_parts:
            x, y, rotation = PLACEMENTS[reference]
            part.at(x, y, rotate=rotation)

        self.vref_regulator = VRefRegulatorCircuit()
        self.rbias = RBiasCircuit()
        self.signal_conditioning = SignalConditioningCircuit()
        self.low_pass_filter = LowPassFilterCircuit()
        self.communication = CommunicationCircuit()
        self.ui = UICircuit()

        subsystems: tuple[FunctionalSubsystem, ...] = (
            self.vref_regulator,
            self.rbias,
            self.signal_conditioning,
            self.low_pass_filter,
            self.communication,
            self.ui,
        )

        # Root-level source ports make the geophone input direction explicit
        # in the hierarchical diagram.  RBIAS joins them internally to IN_P/N.
        self.GEO_P = Port()
        self.GEO_N = Port()
        self.external_nets = [
            Net([self.GEO_P, self.rbias.GEO_P], name="GEO_P_SOURCE"),
            Net([self.GEO_N, self.rbias.GEO_N], name="GEO_N_SOURCE"),
        ]

        # No ground pour and no guard copper on this revision.  On a single-sided
        # board every piece of fixed copper is space the router cannot use on the
        # one face it has, and it has to close 41 nets there.  Routing room wins
        # until the routing is settled.

        root_by_reference = dict(root_parts)
        parent_nets: list[Net] = []
        for net_name, endpoints in NET_ENDPOINTS.items():
            parent_ports: list[Port] = []
            for endpoint in endpoints:
                reference, raw_pin = endpoint.split(":", maxsplit=1)
                if reference == "A1":
                    parent_ports.append(_part_port(self.psoc, reference, raw_pin))
                elif reference == "A2":
                    parent_ports.append(_part_port(self.esp32, reference, raw_pin))
                elif reference in root_by_reference:
                    parent_ports.append(
                        _part_port(root_by_reference[reference], reference, raw_pin)
                    )

            for subsystem in subsystems:
                root_sourced = subsystem.root_source_ports()
                for port, internal_name in subsystem.port_map().items():
                    if internal_name != net_name or port in root_sourced:
                        continue
                    parent_ports.append(port)

            if len(parent_ports) >= 2:
                net = Net(
                    parent_ports,
                    name=net_name,
                    symbol=VREFNetSymbol() if net_name == "VREF" else None,
                )
                # The net class decides trace width, clearance and how far this
                # net is kept from the digital side.  Tagging happens here, at
                # the one place every net object is created.
                TAG_FOR_NET_CLASS[NET_CLASSES[net_name]]().assign(net)
                parent_nets.append(net)
        self.nets = parent_nets

        connected = {
            endpoint
            for endpoints in NET_ENDPOINTS.values()
            for endpoint in endpoints
            if endpoint.startswith(("A1:", "A2:"))
        }
        for reference, part, port_names in (
            ("A1", self.psoc, PSOC_PIN_NAMES),
            ("A2", self.esp32, ESP32_PIN_NAMES),
        ):
            for port_name in port_names:
                if f"{reference}:{port_name}" not in connected:
                    getattr(part, port_name).no_connect()

        psoc_signals = tuple(
            sorted(
                net_name
                for net_name, endpoints in NET_ENDPOINTS.items()
                if any(endpoint.startswith("A1:") for endpoint in endpoints)
            )
        )
        esp32_signals = tuple(
            sorted(
                net_name
                for net_name, endpoints in NET_ENDPOINTS.items()
                if any(endpoint.startswith("A2:") for endpoint in endpoints)
            )
        )
        # Same as the per-block guides: no landpattern, but the exporter still
        # wants a pose on every instance.
        self.psoc_interface_guide = SubsystemInterfaceComponent(
            "PSoC 5LP Controller", psoc_signals
        ).at(0.0, 0.0)
        self.esp32_interface_guide = SubsystemInterfaceComponent(
            "ESP32 Slave Controller", esp32_signals
        ).at(0.0, 0.0)
        self.psoc_page = SchematicGroup(self.psoc, self.psoc_interface_guide, self.C6, self.C7)
        self.esp32_page = SchematicGroup(self.esp32, self.esp32_interface_guide)
        # Dedicated sheet for the hierarchical diagram: the five blocks and the
        # nets running between them, with no discrete parts competing for space.
        self.hierarchy_page = SchematicGroup(subsystems)


class TesisCarrier(Design):
    """Main design discovered by ``python -m jitx find``."""

    board = CarrierBoard()
    substrate = TesisTonerTransferSubstrate()
    paper = Paper.ISO_A5
    schematic_template = CarrierSchematicTemplate()
    circuit = CarrierCircuit()
    rules = board_rules(substrate)
