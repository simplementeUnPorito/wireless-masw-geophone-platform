"""Custom through-hole components used by the JITX carrier design."""

from jitx.anchor import Anchor
from jitx.component import Component
from jitx.feature import (
    Courtyard,
    Cutout,
    Paste,
    Silkscreen,
    Soldermask,
)
from jitx.landpattern import Landpattern, Pad, PadMapping
from jitx.layerindex import Side
from jitx.net import Port
from jitx.shapes.composites import rectangle
from jitx.shapes.primitive import Circle, Polyline, Text
from jitx.symbol import Direction, Pin, Symbol, SymbolMapping, SymbolOrientation
from jitxlib.symbols.box import BoxSymbol, Column, PinGroup, Row, SymbolBox
from jitxlib.symbols.capacitor import CapacitorSymbol, PolarizedCapacitorSymbol
from jitxlib.symbols.diode import LEDSymbol
from jitxlib.symbols.resistor import PotentiometerSymbol, ResistorSymbol

from .spec import (
    ESP32_PIN_NAMES,
    GEOPHONE_PIN_NAMES,
    OLED_PIN_NAMES,
    PSOC_PIN_NAMES,
    USB_POWER_PIN_NAMES,
)


def _outline(width: float, height: float, line_width: float = 0.2) -> Polyline:
    x = width / 2.0
    y = height / 2.0
    return Polyline(line_width, [(-x, -y), (x, -y), (x, y), (-x, y), (-x, -y)])


def _button_leg(side: int, y: float) -> Polyline:
    """Silkscreen tab for one of the four legs of a 6x6 mm tactile switch."""

    inner_x = 3.0 * side
    outer_x = 4.5 * side
    return Polyline(
        0.2,
        [
            (inner_x, y - 0.55),
            (outer_x, y - 0.55),
            (outer_x, y + 0.55),
            (inner_x, y + 0.55),
        ],
    )


def _usb_word_art(x: float, y: float, line_width: float = 0.12) -> tuple[Polyline, ...]:
    """Draw the letters USB as schematic-safe polyline artwork."""

    return (
        Polyline(
            line_width,
            [
                (x - 1.8, y + 0.6),
                (x - 1.8, y - 0.35),
                (x - 1.65, y - 0.6),
                (x - 1.2, y - 0.6),
                (x - 1.05, y - 0.35),
                (x - 1.05, y + 0.6),
            ],
        ),
        Polyline(
            line_width,
            [
                (x + 0.25, y + 0.6),
                (x - 0.55, y + 0.6),
                (x - 0.55, y),
                (x + 0.25, y),
                (x + 0.25, y - 0.6),
                (x - 0.55, y - 0.6),
            ],
        ),
        Polyline(
            line_width,
            [
                (x + 0.85, y - 0.6),
                (x + 0.85, y + 0.6),
                (x + 1.5, y + 0.6),
                (x + 1.65, y + 0.45),
                (x + 1.65, y + 0.15),
                (x + 1.5, y),
                (x + 0.85, y),
                (x + 1.5, y),
                (x + 1.65, y - 0.15),
                (x + 1.65, y - 0.45),
                (x + 1.5, y - 0.6),
                (x + 0.85, y - 0.6),
            ],
        ),
    )


class PSoCUSBAnnotatedSymbol(SymbolBox):
    # P2_0 and VDD are the first pins in their respective columns.
    # The body reaches y=27; place the USB tab just outside it so the filled
    # symbol body cannot hide the artwork.
    usb_outline = _outline(7.0, 3.0, line_width=0.15).at(0.0, 28.5)
    usb_label = _usb_word_art(0.0, 28.5)


class ESP32USBAnnotatedSymbol(SymbolBox):
    # V5 and CLK are the last pins in their respective columns.
    # The body reaches y=-20; place the USB tab just outside it so the filled
    # symbol body cannot hide the artwork.
    usb_outline = _outline(7.0, 3.0, line_width=0.15).at(0.0, -21.5)
    usb_label = _usb_word_art(0.0, -21.5)


class USBAnnotatedBoxSymbol(BoxSymbol):
    """BoxSymbol variant whose central body contains a USB orientation mark."""

    def __init__(self, *args, symbol_type: type[SymbolBox], **kwargs):
        self._symbol_type = symbol_type
        super().__init__(*args, **kwargs)

    def _build(self, rows, columns, component, debug):
        self._rows = tuple(rows or [Row()])
        self._columns = tuple(columns or [Column()])
        self._calculate_row_and_column_spaces(component)
        self._calculate_box_dimensions()
        self.symbol = self._symbol_type(self.config)
        self._build_box_shape()
        self._build_pins()
        self.symbol._build_labels(ref=Direction.Up, value=Direction.Down, margin=1)
        if debug:
            self._debug_grid()


class FunctionalBoxSymbol(BoxSymbol):
    """Independent symbol unit with a visible functional title."""

    def __init__(self, title: str, *args, **kwargs):
        self._functional_title = title
        super().__init__(*args, **kwargs)

    def _build(self, rows, columns, component, debug):
        super()._build(rows, columns, component, debug)
        self.symbol.functional_title = Text(
            self._functional_title,
            0.75,
            Anchor.C,
        )


class ThroughHolePad(Pad):
    def __init__(self, pad_diameter: float = 1.8, drill: float = 1.0, square: bool = False):
        self.shape = (
            rectangle(pad_diameter, pad_diameter) if square else Circle(diameter=pad_diameter)
        )
        self.cutout = Cutout(Circle(diameter=drill))
        mask_diameter = pad_diameter + 0.2
        self.soldermask = (
            Soldermask(Circle(diameter=mask_diameter), side=Side.Top),
            Soldermask(Circle(diameter=mask_diameter), side=Side.Bottom),
        )


class SurfaceMountPad(Pad):
    """Rectangular top-side SMT pad with mask and paste apertures."""

    def __init__(self, width: float, height: float):
        self.shape = rectangle(width, height)
        self.soldermask = Soldermask(rectangle(width + 0.1, height + 0.1))
        self.paste = Paste(rectangle(width, height))


class SlottedThroughHolePad(Pad):
    """Rounded rectangular plated pad around an oblong mechanical slot."""

    def __init__(
        self,
        pad_width: float,
        pad_height: float,
        slot_width: float,
        slot_height: float,
    ):
        self.shape = rectangle(pad_width, pad_height, radius=pad_width / 2.0)
        self.cutout = Cutout(rectangle(slot_width, slot_height, radius=slot_width / 2.0))
        mask_shape = rectangle(
            pad_width + 0.2,
            pad_height + 0.2,
            radius=(pad_width + 0.2) / 2.0,
        )
        self.soldermask = (
            Soldermask(mask_shape, side=Side.Top),
            Soldermask(mask_shape, side=Side.Bottom),
        )


class VREFNetSymbol(Symbol):
    """Local schematic node used everywhere the common 2.5 V VREF net appears."""

    connection = Pin.down((0, 0), length=1)
    orientation = SymbolOrientation(0)
    marker = Polyline(0.12, [(-0.7, 1.0), (0.0, 1.7), (0.7, 1.0), (-0.7, 1.0)])
    label = Text("VREF", 0.7, Anchor.S).at(0.0, 2.0)


class TwoPinLandpattern(Landpattern):
    def __init__(
        self,
        name: str,
        pitch: float,
        body_width: float,
        body_height: float,
        drill: float = 0.9,
    ):
        self.name = name
        self.p = {
            1: ThroughHolePad(drill=drill, square=True).at(-pitch / 2.0, 0.0),
            2: ThroughHolePad(drill=drill).at(pitch / 2.0, 0.0),
        }
        self.silkscreen = Silkscreen(_outline(body_width, body_height))
        self.reference = Silkscreen(Text(">REF", 0.8, Anchor.C).at(0.0, body_height / 2.0 + 1.0))
        self.courtyard = Courtyard(rectangle(body_width + 1.0, body_height + 1.0))


class TwoTerminalTH(Component):
    p = {1: Port(), 2: Port()}

    def __init__(
        self,
        reference: str,
        value: str,
        *,
        family: str,
        pitch: float,
        body_width: float,
        body_height: float,
        polarized: bool = False,
    ):
        self.reference_designator_prefix = reference.rstrip("0123456789")
        self.reference_designator = reference
        self.value = value
        self.mpn = value
        self.manufacturer = "Generic / select before fabrication"
        self.landpattern = TwoPinLandpattern(
            family, pitch, body_width, body_height, drill=1.0 if polarized else 0.9
        )
        if family.startswith("Axial"):
            self.symbol = ResistorSymbol()
            symbol_map = {self.p[1]: self.symbol.p[1], self.p[2]: self.symbol.p[2]}
        elif polarized:
            self.symbol = PolarizedCapacitorSymbol()
            symbol_map = {self.p[1]: self.symbol.a, self.p[2]: self.symbol.c}
        else:
            self.symbol = CapacitorSymbol()
            symbol_map = {self.p[1]: self.symbol.p[1], self.p[2]: self.symbol.p[2]}
        self.mappings = [
            PadMapping({self.p[1]: self.landpattern.p[1], self.p[2]: self.landpattern.p[2]}),
            SymbolMapping(symbol_map),
        ]


class LEDTH(Component):
    # KiCad convention used by the source: pad 1 = K, pad 2 = A.
    p = {1: Port(), 2: Port()}

    def __init__(self, reference: str, value: str):
        self.reference_designator_prefix = "D"
        self.reference_designator = reference
        self.value = value
        self.mpn = value
        self.landpattern = TwoPinLandpattern("LED_D3_P2.54", 2.54, 4.0, 4.0, drill=0.9)
        self.symbol = LEDSymbol()
        self.mappings = [
            PadMapping({self.p[1]: self.landpattern.p[1], self.p[2]: self.landpattern.p[2]}),
            SymbolMapping({self.p[1]: self.symbol.c, self.p[2]: self.symbol.a}),
        ]


class PotentiometerLandpattern(Landpattern):
    p = {
        1: ThroughHolePad(square=True).at(-2.54, 0.0),
        2: ThroughHolePad().at(0.0, 0.0),
        3: ThroughHolePad().at(2.54, 0.0),
    }
    silkscreen = Silkscreen(_outline(10.0, 10.0))
    reference = Silkscreen(Text(">REF", 0.8, Anchor.C).at(0.0, 6.0))
    courtyard = Courtyard(rectangle(11.0, 11.0))


class PotentiometerTH(Component):
    p = {1: Port(), 2: Port(), 3: Port()}
    landpattern = PotentiometerLandpattern()
    symbol = PotentiometerSymbol()
    mappings = [
        PadMapping({p[1]: landpattern.p[1], p[2]: landpattern.p[2], p[3]: landpattern.p[3]}),
        SymbolMapping({p[1]: symbol.p[1], p[2]: symbol.wiper, p[3]: symbol.p[2]}),
    ]

    def __init__(self, reference: str, value: str):
        self.reference_designator_prefix = "RV"
        self.reference_designator = reference
        self.value = value
        self.mpn = "Bourns 3296W or equivalent"


class UIButtonLandpattern(Landpattern):
    SIGNAL_1 = ThroughHolePad(square=True).at(-3.25, -2.25)
    SIGNAL_2 = ThroughHolePad().at(-3.25, 2.25)
    GND_1 = ThroughHolePad().at(3.25, -2.25)
    GND_2 = ThroughHolePad().at(3.25, 2.25)
    # The body plus four external tabs make the physical four-leg construction
    # visible in Board View. Soldermask clipping still keeps silk off the pads.
    silkscreen = [
        Silkscreen(_outline(6.0, 6.0)),
        Silkscreen(_button_leg(-1, -2.25)),
        Silkscreen(_button_leg(-1, 2.25)),
        Silkscreen(_button_leg(1, -2.25)),
        Silkscreen(_button_leg(1, 2.25)),
    ]
    reference = Silkscreen(Text(">REF", 0.8, Anchor.C).at(0.0, 4.5))
    courtyard = Courtyard(rectangle(10.0, 8.0))


class UIButtonTH(Component):
    SIGNAL = Port()
    GND = Port()

    def __init__(self, reference: str, value: str):
        self.reference_designator_prefix = "SW"
        self.reference_designator = reference
        self.value = value
        self.mpn = "6x6 mm momentary pushbutton"
        self.landpattern = UIButtonLandpattern()
        self.symbol = BoxSymbol(rows=Row(left=PinGroup(self.SIGNAL), right=PinGroup(self.GND)))
        self.pad_mapping = PadMapping(
            {
                self.SIGNAL: [self.landpattern.SIGNAL_1, self.landpattern.SIGNAL_2],
                self.GND: [self.landpattern.GND_1, self.landpattern.GND_2],
            }
        )


class HeaderLandpattern(Landpattern):
    def __init__(self, count: int, pitch: float, name: str, horizontal: bool = False):
        self.name = name
        offset = pitch * (count - 1) / 2.0
        self.p = {}
        for index in range(1, count + 1):
            position = pitch * (index - 1) - offset
            at = (position, 0.0) if horizontal else (0.0, position)
            self.p[index] = ThroughHolePad(square=index == 1).at(at)
        width = pitch * count if horizontal else 3.0
        height = 3.0 if horizontal else pitch * count
        self.silkscreen = Silkscreen(_outline(width, height))
        self.reference = Silkscreen(Text(">REF", 0.8, Anchor.C).at(0.0, height / 2 + 1.0))
        self.courtyard = Courtyard(rectangle(width + 1.0, height + 1.0))


class HeaderTH(Component):
    def __init__(
        self,
        reference: str,
        value: str,
        count: int,
        *,
        pitch: float = 2.54,
        horizontal: bool = False,
    ):
        self.reference_designator_prefix = "J"
        self.reference_designator = reference
        self.value = value
        self.mpn = value
        self.p = {index: Port() for index in range(1, count + 1)}
        self.landpattern = HeaderLandpattern(count, pitch, value, horizontal=horizontal)
        split = (count + 1) // 2
        self.symbol = BoxSymbol(
            rows=Row(
                left=PinGroup([self.p[i] for i in range(1, split + 1)]),
                right=PinGroup([self.p[i] for i in range(split + 1, count + 1)]),
            )
        )
        self.pad_mapping = PadMapping(
            {self.p[index]: self.landpattern.p[index] for index in range(1, count + 1)}
        )


class GeophoneTerminalLandpattern(Landpattern):
    """Three-position 5 mm terminal: GEO+, driven guard, GEO-."""

    GEO_P = ThroughHolePad(square=True).at(-5.0, 0.0)
    GUARD_2V5 = ThroughHolePad().at(0.0, 0.0)
    GEO_N = ThroughHolePad().at(5.0, 0.0)
    silkscreen = [
        Silkscreen(_outline(16.0, 8.0)),
        Silkscreen(Text("+", 1.0, Anchor.C).at(-5.0, 2.7)),
        Silkscreen(Text("G", 1.0, Anchor.C).at(0.0, 2.7)),
        Silkscreen(Text("-", 1.0, Anchor.C).at(5.0, 2.7)),
        Silkscreen(Text("G=2V5", 0.7, Anchor.C).at(0.0, -2.8)),
    ]
    reference = Silkscreen(Text(">REF", 0.8, Anchor.C).at(0.0, 5.2))
    courtyard = Courtyard(rectangle(17.0, 9.0))


class GeophoneTerminalTH(Component):
    GEO_P = Port()
    GUARD_2V5 = Port()
    GEO_N = Port()

    def __init__(self, reference: str, value: str):
        self.reference_designator_prefix = "J"
        self.reference_designator = reference
        self.value = value
        self.mpn = "3-position 5.00 mm THT terminal block"
        self.manufacturer = "Generic / select before fabrication"
        self.landpattern = GeophoneTerminalLandpattern()
        ports = {name: getattr(self, name) for name in GEOPHONE_PIN_NAMES}
        pads = {name: getattr(self.landpattern, name) for name in GEOPHONE_PIN_NAMES}
        self.symbol = BoxSymbol(
            rows=Row(
                left=PinGroup([self.GEO_P, self.GEO_N]),
                right=PinGroup(self.GUARD_2V5),
            )
        )
        self.pad_mapping = PadMapping({ports[name]: pads[name] for name in GEOPHONE_PIN_NAMES})


class AMS1117Landpattern(Landpattern):
    """SOT-223-3 land pattern for the AMS1117-ADJ.

    Pin numbering follows the datasheet (UMW AMS1117, PIN CONFIGURATION):
    1 = ADJ/GND, 2 = VOUT, 3 = VIN.  The heat tab is electrically VOUT, so it
    is exposed as its own pad and tied to the same net in the spec rather than
    silently merged here.
    """

    _LEAD_PITCH = 2.3
    _LEAD_ROW_Y = -3.15
    _TAB_Y = 3.15

    ADJ = SurfaceMountPad(1.0, 2.2).at(-_LEAD_PITCH, _LEAD_ROW_Y)
    VOUT = SurfaceMountPad(1.0, 2.2).at(0.0, _LEAD_ROW_Y)
    VIN = SurfaceMountPad(1.0, 2.2).at(_LEAD_PITCH, _LEAD_ROW_Y)
    TAB = SurfaceMountPad(3.6, 2.2).at(0.0, _TAB_Y)

    silkscreen = [
        Silkscreen(_outline(6.7, 3.6)),
        Silkscreen(Text("1", 0.7, Anchor.C).at(-_LEAD_PITCH, -4.9)),
    ]
    reference = Silkscreen(Text(">REF", 0.8, Anchor.C).at(0.0, 5.4))
    courtyard = Courtyard(rectangle(7.5, 9.5))


class AMS1117ADJ(Component):
    """Adjustable LDO generating the IDAC calibration reference.

    Surface mount on an otherwise through-hole board: on a single-sided,
    home-etched carrier the copper is the bottom face, so this part is soldered
    on that side while every through-hole part is stuffed from the top.
    """

    ADJ = Port()
    VOUT = Port()
    VIN = Port()
    TAB = Port()

    def __init__(self, reference: str, value: str):
        self.reference_designator_prefix = "U"
        self.reference_designator = reference
        self.value = value
        self.mpn = "AMS1117-ADJ"
        self.manufacturer = "UMW / generic second source"
        self.landpattern = AMS1117Landpattern()
        self.symbol = BoxSymbol(
            rows=[
                Row(left=PinGroup(self.VIN), right=PinGroup([self.VOUT, self.TAB])),
                # ADJ is the feedback input, so it sits on the input side under
                # VIN rather than getting a row of its own on the right.
                Row(left=PinGroup(self.ADJ)),
            ]
        )
        self.pad_mapping = PadMapping(
            {
                self.ADJ: self.landpattern.ADJ,
                self.VOUT: self.landpattern.VOUT,
                self.VIN: self.landpattern.VIN,
                self.TAB: self.landpattern.TAB,
            }
        )


class NamedModuleLandpattern(Landpattern):
    """Module footprint whose pads are direct, human-readable fields."""

    def _configure_outline(
        self,
        *,
        name: str,
        width: float,
        height: float,
        break_line_x: float | None = None,
    ) -> None:
        self.name = name
        self.silkscreen = [Silkscreen(_outline(width, height))]
        if break_line_x is not None:
            self.silkscreen.append(
                Silkscreen(Polyline(0.2, [(break_line_x, -height / 2), (break_line_x, height / 2)]))
            )
        self.reference = Silkscreen(Text(">REF", 0.9, Anchor.C).at(0.0, height / 2 + 1.2))
        self.courtyard = Courtyard(rectangle(width + 1.0, height + 1.0))


class OLEDSSD1306SPILandpattern(NamedModuleLandpattern):
    """Named 1x7 THT header and screen outline for an SSD1306 SPI module."""

    for _index, _pin_name in enumerate(OLED_PIN_NAMES):
        locals()[_pin_name] = ThroughHolePad(square=_index == 0).at(
            -12.0,
            2.54 * _index - 7.62,
        )
    del _index, _pin_name

    screen_outline = Silkscreen(_outline(18.0, 10.0).at(3.0, 0.0))
    screen_label = Silkscreen(Text("OLED", 1.0, Anchor.C).at(3.0, 0.0))
    pin_one_label = Silkscreen(Text("GND", 0.7, Anchor.C).at(-8.5, -7.62))

    def __init__(self):
        self._configure_outline(
            name="OLED_SSD1306_SPI_128x64_7Pin",
            width=28.0,
            height=22.0,
        )


class OLEDSSD1306SPI(Component):
    """SSD1306 SPI module with direct signal names on symbol and pads."""

    GND = Port()
    VCC = Port()
    SCK = Port()
    MOSI = Port()
    CS = Port()
    DC = Port()
    RESET = Port()

    def __init__(self):
        self.reference_designator_prefix = "A"
        self.reference_designator = "A3"
        self.value = "OLED_SSD1306_SPI_128x64"
        self.mpn = "SSD1306 SPI module, 7-pin THT header"
        self.manufacturer = "Generic / verify module pin order"
        self.landpattern = OLEDSSD1306SPILandpattern()
        named_ports = {name: getattr(self, name) for name in OLED_PIN_NAMES}
        named_pads = {name: getattr(self.landpattern, name) for name in OLED_PIN_NAMES}
        self.symbol = BoxSymbol(
            rows=Row(
                left=PinGroup([self.GND, self.VCC]),
                right=PinGroup([self.SCK, self.MOSI, self.CS, self.DC, self.RESET]),
            )
        )
        self.pad_mapping = PadMapping(
            {named_ports[name]: named_pads[name] for name in OLED_PIN_NAMES}
        )


class MicroUSBPowerLandpattern(Landpattern):
    """Molex 105017-0001 Micro-USB B footprint from the official drawing."""

    VBUS = SurfaceMountPad(0.4, 1.35).at(-1.3, -1.4625)
    D_MINUS = SurfaceMountPad(0.4, 1.35).at(-0.65, -1.4625)
    D_PLUS = SurfaceMountPad(0.4, 1.35).at(0.0, -1.4625)
    ID = SurfaceMountPad(0.4, 1.35).at(0.65, -1.4625)
    GND = SurfaceMountPad(0.4, 1.35).at(1.3, -1.4625)
    SHIELD = (
        SlottedThroughHolePad(1.2, 1.9, 0.6, 1.3).at(-3.5, 1.2375),
        SurfaceMountPad(1.2, 1.9).at(-2.9, 1.2375),
        ThroughHolePad(pad_diameter=1.45, drill=0.85).at(-2.5, -1.4625),
        SurfaceMountPad(1.5, 1.9).at(-1.0, 1.2375),
        SurfaceMountPad(1.5, 1.9).at(1.0, 1.2375),
        ThroughHolePad(pad_diameter=1.45, drill=0.85).at(2.5, -1.4625),
        SurfaceMountPad(1.2, 1.9).at(2.9, 1.2375),
        SlottedThroughHolePad(1.2, 1.9, 0.6, 1.3).at(3.5, 1.2375),
    )
    silkscreen = [
        Silkscreen(Polyline(0.12, [(-3.9, -1.7625), (-3.45, -1.7625)])),
        Silkscreen(Polyline(0.12, [(-3.9, 0.0875), (-3.9, -1.7625)])),
        Silkscreen(Polyline(0.12, [(-3.9, 2.3875), (-3.9, 2.6375)])),
        Silkscreen(Polyline(0.12, [(3.9, -1.7625), (3.45, -1.7625)])),
        Silkscreen(Polyline(0.12, [(3.9, 0.0875), (3.9, -1.7625)])),
        Silkscreen(Polyline(0.12, [(3.9, 2.3875), (3.9, 2.6375)])),
        Silkscreen(Polyline(0.12, [(-1.7, -2.3125), (-1.7, -1.8625)])),
        Silkscreen(Polyline(0.12, [(-1.7, -2.3125), (-1.25, -2.3125)])),
        Silkscreen(Text("MICRO USB", 0.55, Anchor.C).at(0.0, 3.0)),
    ]
    reference = Silkscreen(Text(">REF", 0.7, Anchor.C).at(0.0, -3.1))
    courtyard = Courtyard(rectangle(8.8, 6.1).at(0.0, 0.59))

    def __init__(self):
        self.name = "USB_Micro-B_Molex_105017-0001"


class MicroUSBPowerInput(Component):
    VBUS = Port()
    D_MINUS = Port()
    D_PLUS = Port()
    ID = Port()
    GND = Port()
    SHIELD = Port()

    def __init__(self):
        self.reference_designator_prefix = "J"
        self.reference_designator = "J6"
        self.value = "MICRO_USB_B_5V_INPUT"
        self.mpn = "105017-0001"
        self.manufacturer = "Molex"
        self.landpattern = MicroUSBPowerLandpattern()
        ports = {name: getattr(self, name) for name in USB_POWER_PIN_NAMES}
        pads = {name: getattr(self.landpattern, name) for name in USB_POWER_PIN_NAMES}
        self.symbol = BoxSymbol(
            rows=Row(
                left=PinGroup([self.VBUS, self.D_MINUS, self.D_PLUS, self.ID]),
                right=PinGroup([self.GND, self.SHIELD]),
            )
        )
        self.pad_mapping = PadMapping({ports[name]: pads[name] for name in USB_POWER_PIN_NAMES})


class PSoC5LPLandpattern(NamedModuleLandpattern):
    """52 named THT pads for the complete CY8CKIT-059 assembly."""

    usb_outline = Silkscreen(_outline(9.0, 7.0).at(51.905, 0.0))
    usb_label = Silkscreen(Text("USB", 1.2, Anchor.C).at(51.905, 0.0))
    usb_side = Silkscreen(Text("P2_0 / VDD", 0.7, Anchor.C).at(42.0, 0.0))

    for _index, _pin_name in enumerate(PSOC_PIN_NAMES):
        _row = _index // 26
        _column = _index % 26
        locals()[_pin_name] = ThroughHolePad(square=_column == 0).at(
            -2.54 * _column + 51.905,
            -10.16 if _row == 0 else 10.16,
        )
    del _index, _pin_name, _row, _column

    def __init__(self):
        self._configure_outline(
            name="CY8CKIT-059_PSoC_5LP",
            width=109.89,
            height=25.13,
            break_line_x=-14.135,
        )


class ESP32DevKitCLandpattern(NamedModuleLandpattern):
    """38 named THT pads for the ESP32-DevKitC V4."""

    usb_outline = Silkscreen(_outline(9.0, 5.0).at(0.0, 22.86))
    usb_label = Silkscreen(Text("USB", 1.2, Anchor.C).at(0.0, 22.86))

    for _index, _pin_name in enumerate(ESP32_PIN_NAMES):
        _row = _index // 19
        _column = _index % 19
        locals()[_pin_name] = ThroughHolePad(square=_column == 0).at(
            -12.7 if _row == 0 else 12.7,
            2.54 * _column - 22.86,
        )
    del _index, _pin_name, _row, _column

    def __init__(self):
        self._configure_outline(
            name="ESP32-DevKitC_V4_WROOM_38Pin",
            width=27.94,
            height=48.26,
        )


class DevelopmentKit(Component):
    """Shared construction for named-port, through-hole development kits."""

    def _configure(
        self,
        *,
        reference: str,
        value: str,
        landpattern: NamedModuleLandpattern,
        pin_names: tuple[str, ...],
        left_count: int,
        datasheet: str,
    ) -> None:
        self.reference_designator_prefix = "A"
        self.reference_designator = reference
        self.value = value
        self.mpn = value
        self.manufacturer = "Infineon" if reference == "A1" else "Espressif"
        self.datasheet = datasheet
        self.landpattern = landpattern
        named_ports = {name: getattr(self, name) for name in pin_names}
        named_pads = {name: getattr(self.landpattern, name) for name in pin_names}
        left_names = pin_names[:left_count]
        right_names = pin_names[left_count:]
        self.symbol = USBAnnotatedBoxSymbol(
            rows=Row(
                left=PinGroup([named_ports[name] for name in left_names]),
                right=PinGroup([named_ports[name] for name in right_names]),
            ),
            symbol_type=(PSoCUSBAnnotatedSymbol if reference == "A1" else ESP32USBAnnotatedSymbol),
        )
        self.pad_mapping = PadMapping({named_ports[name]: named_pads[name] for name in pin_names})


class PSoC5LPKit(DevelopmentKit):
    """CY8CKIT-059 named only by its physical PSoC 5LP pins."""

    P2_0 = Port()
    P2_1 = Port()
    P2_2 = Port()
    P2_3 = Port()
    P2_4 = Port()
    P2_5 = Port()
    P2_6 = Port()
    P2_7 = Port()
    P12_7 = Port()
    P12_6 = Port()
    P12_5 = Port()
    P12_4 = Port()
    P12_3 = Port()
    P12_2 = Port()
    P12_1 = Port()
    P12_0 = Port()
    P1_0 = Port()
    P1_1 = Port()
    P1_2 = Port()
    P1_3 = Port()
    P1_4 = Port()
    P1_5 = Port()
    P1_6 = Port()
    P1_7 = Port()
    GND_1 = Port()
    VDDIO = Port()
    VDD = Port()
    GND_2 = Port()
    RESET = Port()
    P0_7 = Port()
    P0_6 = Port()
    P0_5 = Port()
    P0_4 = Port()
    P0_3 = Port()
    P0_2 = Port()
    P0_1 = Port()
    P0_0 = Port()
    P15_5 = Port()
    P15_4 = Port()
    P15_3 = Port()
    P15_2 = Port()
    P15_1 = Port()
    P15_0 = Port()
    P3_7 = Port()
    P3_6 = Port()
    P3_5 = Port()
    P3_4 = Port()
    P3_3 = Port()
    P3_2 = Port()
    P3_1 = Port()
    P3_0 = Port()
    GND_3 = Port()

    def __init__(self):
        self._configure(
            reference="A1",
            value="CY8CKIT-059_PSoC_5LP",
            landpattern=PSoC5LPLandpattern(),
            pin_names=PSOC_PIN_NAMES,
            left_count=26,
            datasheet=(
                "https://www.infineon.com/assets/row/public/documents/30/44/"
                "infineon-cy8ckit-059-psoc-5lp-prototyping-kit-guide-usermanual-en.pdf"
            ),
        )


class ESP32DevKitC(DevelopmentKit):
    """ESP32-DevKitC V4 with every header pin named by its real function."""

    V3V3 = Port()
    EN = Port()
    GPIO36_VP = Port()
    GPIO39_VN = Port()
    GPIO34 = Port()
    GPIO35 = Port()
    GPIO32 = Port()
    GPIO33 = Port()
    GPIO25 = Port()
    GPIO26 = Port()
    GPIO27 = Port()
    GPIO14 = Port()
    GPIO12 = Port()
    GND_1 = Port()
    GPIO13 = Port()
    D2 = Port()
    D3 = Port()
    CMD = Port()
    V5 = Port()
    GND_2 = Port()
    GPIO23 = Port()
    GPIO22 = Port()
    TX0 = Port()
    RX0 = Port()
    GPIO21 = Port()
    GND_3 = Port()
    GPIO19 = Port()
    GPIO18 = Port()
    GPIO5 = Port()
    GPIO17 = Port()
    GPIO16 = Port()
    GPIO4 = Port()
    GPIO0_BOOT = Port()
    GPIO2 = Port()
    GPIO15 = Port()
    D1 = Port()
    D0 = Port()
    CLK = Port()

    def __init__(self):
        self._configure(
            reference="A2",
            value="ESP32-DevKitC_V4_WROOM_38Pin",
            landpattern=ESP32DevKitCLandpattern(),
            pin_names=ESP32_PIN_NAMES,
            left_count=19,
            datasheet=(
                "https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/"
            ),
        )


def make_psoc_kit() -> PSoC5LPKit:
    return PSoC5LPKit()


def make_esp32_kit() -> ESP32DevKitC:
    return ESP32DevKitC()
