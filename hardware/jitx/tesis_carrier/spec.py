"""Electrical and mechanical source specification for the carrier.

The PSoC pinout comes from the current generated ``cyfitter.h``.  The ESP32
peripheral pins come from the slave ``platformio.ini``.  Keeping them data-only
makes the port auditable independently from the JITX object model.
"""

from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True)
class PartSpec:
    kind: str
    value: str
    footprint: str = ""


PARTS: dict[str, PartSpec] = {
    "A1": PartSpec("psoc-kit", "CY8CKIT-059 PSoC 5LP", "CY8CKIT-059 J1/J2 carrier"),
    "A2": PartSpec("esp32-kit", "ESP32-DevKitC V4 38-pin", "ESP32 DevKitC 2x19 carrier"),
    "A3": PartSpec("oled-spi", "OLED SSD1306 SPI 128x64", "THT module header 1x07 P2.54"),
    "C1": PartSpec("polar-cap-large", "680uF", "Radial D10 P5"),
    "C2": PartSpec("capacitor", "27pF", "Disc P5"),
    "C3": PartSpec("capacitor", "15nF", "Disc P5"),
    "C4": PartSpec("capacitor", "47nF", "Disc P5"),
    "C5": PartSpec("capacitor", "3.3nF", "Disc P5"),
    "C6": PartSpec("polar-cap", "1uF", "Radial D5 P2"),
    "C7": PartSpec("capacitor", "100nF", "Disc P5"),
    "C8": PartSpec("polar-cap", "1uF", "Radial D5 P2"),
    "C9": PartSpec("capacitor", "100nF", "Disc P5"),
    "C10": PartSpec("polar-cap", "1uF", "Radial D5 P2"),
    "C11": PartSpec("capacitor", "100nF", "Disc P5"),
    "C12": PartSpec("polar-cap", "1uF", "Radial D5 P2"),
    "C13": PartSpec("capacitor", "100nF", "Disc P5"),
    "C14": PartSpec("polar-cap", "1uF", "Radial D5 P2"),
    "C15": PartSpec("capacitor", "100nF", "Disc P5"),
    "C16": PartSpec("capacitor", "100nF", "Disc P5"),
    "C17": PartSpec("capacitor", "150pF", "Disc P5"),
    # AMS1117-ADJ reference regulator (datasheet Figure 2: 10uF in, 22uF out).
    "C18": PartSpec("polar-cap", "22uF", "Radial D5 P2"),
    "C19": PartSpec("polar-cap", "10uF", "Radial D5 P2"),
    "J4": PartSpec(
        "geophone-terminal-3",
        "GEOPHONE + / GUARD 2V5 / -",
        "TerminalBlock 1x03 P5",
    ),
    "J5": PartSpec("header-6", "MICROSD_5V", "PinHeader 1x06 P2.54"),
    # A 0.65 mm-pitch hybrid SMT/THT micro-USB cannot be made by toner transfer,
    # and only VBUS and GND were ever connected -- D+/D-/ID went nowhere.  A
    # 2.54 mm header carries the same two nets and is etchable and hand-solderable.
    "J6": PartSpec("header-2", "5V POWER INPUT", "PinHeader 1x02 P2.54"),
    "R1": PartSpec("resistor", "4.7k", "Axial DIN0207 P10.16"),
    "R2": PartSpec("resistor", "50k", "Axial DIN0207 P10.16"),
    "R3": PartSpec("resistor", "50k", "Axial DIN0207 P10.16"),
    "R4": PartSpec("resistor", "43k", "Axial DIN0207 P10.16"),
    "R5": PartSpec("resistor", "47k", "Axial DIN0207 P10.16"),
    "R6": PartSpec("resistor", "6.8k", "Axial DIN0207 P10.16"),
    "R7": PartSpec("resistor", "6.8k", "Axial DIN0207 P10.16"),
    "R8": PartSpec("resistor", "27k", "Axial DIN0207 P10.16"),
    "R9": PartSpec("resistor", "12k", "Axial DIN0207 P10.16"),
    "R10": PartSpec("resistor", "150k", "Axial DIN0207 P10.16"),
    "R11": PartSpec("resistor", "30k", "Axial DIN0207 P10.16"),
    "R12": PartSpec("resistor", "30k", "Axial DIN0207 P10.16"),
    "R13": PartSpec("resistor", "30k", "Axial DIN0207 P10.16"),
    "R14": PartSpec("resistor", "30k", "Axial DIN0207 P10.16"),
    "R15": PartSpec("resistor", "30k", "Axial DIN0207 P10.16"),
    "R17": PartSpec("resistor", "4.7k", "Axial DIN0207 P10.16"),
    "R18": PartSpec("resistor", "10k", "Axial DIN0207 P10.16"),
    "R19": PartSpec("resistor", "10k", "Axial DIN0207 P10.16"),
    "R20": PartSpec("resistor", "10k", "Axial DIN0207 P10.16"),
    "R21": PartSpec("resistor", "10k", "Axial DIN0207 P10.16"),
    # AMS1117-ADJ divider.  R22 is the datasheet's R1 (VOUT->ADJ) and R23 its R2
    # (ADJ->GND):  VOUT = VREF*(1 + R2/R1) + IADJ*R2.
    "R22": PartSpec("resistor", "1.0k", "Axial DIN0207 P10.16"),
    "R23": PartSpec("resistor", "620", "Axial DIN0207 P10.16"),
    "RV1": PartSpec("potentiometer", "2k (31.7% nominal)", "Bourns 3296W"),
    "U1": PartSpec("ldo-adj", "AMS1117-ADJ", "SOT-223-3"),
    "SW2": PartSpec("ui-button", "BUTTON_UP", "SW_PUSH_6mm"),
    "SW3": PartSpec("ui-button", "BUTTON_DOWN", "SW_PUSH_6mm"),
    "SW4": PartSpec("ui-button", "BUTTON_OK", "SW_PUSH_6mm"),
    "SW5": PartSpec("ui-button", "BUTTON_BACK", "SW_PUSH_6mm"),
}


# These ordered names are used identically by the schematic ports and by the
# through-hole footprint pads.  No connector-coordinate aliases are exposed.
PSOC_PIN_NAMES: tuple[str, ...] = (
    "P2_0",
    "P2_1",
    "P2_2",
    "P2_3",
    "P2_4",
    "P2_5",
    "P2_6",
    "P2_7",
    "P12_7",
    "P12_6",
    "P12_5",
    "P12_4",
    "P12_3",
    "P12_2",
    "P12_1",
    "P12_0",
    "P1_0",
    "P1_1",
    "P1_2",
    "P1_3",
    "P1_4",
    "P1_5",
    "P1_6",
    "P1_7",
    "GND_1",
    "VDDIO",
    "VDD",
    "GND_2",
    "RESET",
    "P0_7",
    "P0_6",
    "P0_5",
    "P0_4",
    "P0_3",
    "P0_2",
    "P0_1",
    "P0_0",
    "P15_5",
    "P15_4",
    "P15_3",
    "P15_2",
    "P15_1",
    "P15_0",
    "P3_7",
    "P3_6",
    "P3_5",
    "P3_4",
    "P3_3",
    "P3_2",
    "P3_1",
    "P3_0",
    "GND_3",
)


# One physical A1 footprint, split into independent schematic symbol units.
# This mirrors the functional boundaries visible in the PSoC Creator TopDesign.
PSOC_BIAS_UNIT_PINS: tuple[str, ...] = ("P1_2", "P1_7", "P3_6")
PSOC_CONDITIONING_UNIT_PINS: tuple[str, ...] = (
    "P2_7",  # SEo
    "P3_2",  # BPm
    "P3_7",  # BPo
    "P0_5",  # SUMm
    "P0_0",  # SUMo
    "P2_6",  # PGAo
    "P3_0",  # PGA_ref
    "P3_1",  # BP_ref
    "P0_6",  # SUM_ref
)
PSOC_LOW_PASS_UNIT_PINS: tuple[str, ...] = (
    "P0_3",  # LPm
    "P0_1",  # LPo
    "P0_7",  # LP_ref
)
_PSOC_ANALOG_UNIT_PINS = frozenset(
    PSOC_BIAS_UNIT_PINS + PSOC_CONDITIONING_UNIT_PINS + PSOC_LOW_PASS_UNIT_PINS
)
PSOC_SYSTEM_UNIT_PINS: tuple[str, ...] = tuple(
    pin_name for pin_name in PSOC_PIN_NAMES if pin_name not in _PSOC_ANALOG_UNIT_PINS
)


ESP32_PIN_NAMES: tuple[str, ...] = (
    "V3V3",
    "EN",
    "GPIO36_VP",
    "GPIO39_VN",
    "GPIO34",
    "GPIO35",
    "GPIO32",
    "GPIO33",
    "GPIO25",
    "GPIO26",
    "GPIO27",
    "GPIO14",
    "GPIO12",
    "GND_1",
    "GPIO13",
    "D2",
    "D3",
    "CMD",
    "V5",
    "GND_2",
    "GPIO23",
    "GPIO22",
    "TX0",
    "RX0",
    "GPIO21",
    "GND_3",
    "GPIO19",
    "GPIO18",
    "GPIO5",
    "GPIO17",
    "GPIO16",
    "GPIO4",
    "GPIO0_BOOT",
    "GPIO2",
    "GPIO15",
    "D1",
    "D0",
    "CLK",
)


OLED_PIN_NAMES: tuple[str, ...] = ("GND", "VCC", "SCK", "MOSI", "CS", "DC", "RESET")
UI_BUTTON_PIN_NAMES: tuple[str, ...] = ("SIGNAL", "GND")
GEOPHONE_PIN_NAMES: tuple[str, ...] = ("GEO_P", "GUARD_2V5", "GEO_N")
AMS1117_PIN_NAMES: tuple[str, ...] = ("ADJ", "VOUT", "VIN", "TAB")
NAMED_PART_PINS: dict[str, tuple[str, ...]] = {
    "A3": OLED_PIN_NAMES,
    "U1": AMS1117_PIN_NAMES,
    "J4": GEOPHONE_PIN_NAMES,
    "SW2": UI_BUTTON_PIN_NAMES,
    "SW3": UI_BUTTON_PIN_NAMES,
    "SW4": UI_BUTTON_PIN_NAMES,
    "SW5": UI_BUTTON_PIN_NAMES,
}


# Endpoint syntax uses direct named ports for development kits, OLED and UI
# buttons and geophone connector; ordinary passives and legacy headers retain
# numeric terminals.
NET_ENDPOINTS: dict[str, tuple[str, ...]] = {
    "+3V3_ESP": (
        "A2:V3V3",
        "A3:VCC",
        "R1:1",
        "R17:1",
        "R18:1",
        "R19:1",
        "R20:1",
        "R21:1",
    ),
    "+5V_USB": ("A1:VDD", "A2:V5", "J5:1", "J6:1", "U1:VIN", "C19:1"),
    "AMUX_CAP": ("A1:P15_3", "C16:1"),
    "BP_GAIN_ADJ": ("R7:2", "RV1:1"),
    # SEo -> R4(43k) -> BP_COUPLE -> C1(680uF) -> BPm.  R4 y C1 van en SERIE,
    # no en paralelo; BP_COUPLE es el nodo intermedio de esa serie.
    "BP_COUPLE": ("R4:2", "C1:1"),
    "BPm": ("A1:P3_2", "C1:2", "C2:2", "C17:2", "R5:2"),
    "BPo": ("A1:P3_7", "C2:1", "C17:1", "R5:1", "R7:1"),
    "BTN_BACK": ("A2:GPIO39_VN", "R21:2", "SW5:SIGNAL"),
    "BTN_DOWN": ("A2:GPIO35", "R19:2", "SW3:SIGNAL"),
    "BTN_OK": ("A2:GPIO36_VP", "R20:2", "SW4:SIGNAL"),
    "BTN_UP": ("A2:GPIO34", "R18:2", "SW2:SIGNAL"),
    "ESP_TX_TO_PSOC_RX": ("A1:P15_0", "A2:GPIO26"),
    "IN_N": ("A1:P1_7", "J4:GEO_N", "R3:2"),
    "IN_P": ("A1:P1_2", "J4:GEO_P", "R2:1"),
    "GND": (
        "A1:GND_1",
        "A1:GND_2",
        "A1:GND_3",
        "A2:GND_1",
        "A2:GND_2",
        "A2:GND_3",
        "A3:GND",
        "C6:2",
        "C7:2",
        "C8:2",
        "C9:2",
        "C10:2",
        "C11:2",
        "C12:2",
        "C13:2",
        "C14:2",
        "C15:2",
        "C16:2",
        "C18:2",
        "C19:2",
        "R23:2",
        "J5:2",
        "J6:2",
        "SW2:GND",
        "SW3:GND",
        "SW4:GND",
        "SW5:GND",
    ),
    "OLED_CS": ("A2:GPIO33", "A3:CS"),
    "OLED_DC": ("A2:GPIO16", "A3:DC"),
    "OLED_MOSI": ("A2:GPIO23", "A3:MOSI"),
    "OLED_RESET": ("A2:GPIO17", "A3:RESET"),
    "OLED_SCK": ("A2:GPIO18", "A3:SCK"),
    # Pasabajos MFB: PGAo -> R15(30k) -> LP_A; LP_A -> R9(12k) -> LPm;
    # LP_A -> C4(47nF) -> VREF; LP_A -> R10(150k) -> LPo; LPm -> C5(3.3nF) -> LPo.
    "PGAo": ("A1:P2_6", "R15:1"),
    "LP_A": ("R15:2", "R9:1", "R10:1", "C4:1"),
    "LPm": ("A1:P0_3", "R9:2", "C5:2"),
    "LPo": ("A1:P0_1", "R10:2", "C5:1"),
    # Fitter (Port Configuration report): P2[1]=I2Cp(0)=SDA, P2[3]=I2Cp(1)=SCL.
    # ESP32 (slave/platformio.ini): PSOC_I2C_SDA=21, PSOC_I2C_SCL=22.
    "PSOC_I2C_SCL": ("A1:P2_3", "A2:GPIO22", "R17:2"),
    "PSOC_I2C_SDA": ("A1:P2_1", "A2:GPIO21", "R1:2"),
    "PSOC_SYNC_IN": ("A1:P0_4", "A2:GPIO27"),
    "SD_CS": ("A1:P1_6", "J5:3"),
    "SD_MISO": ("A1:P15_4", "J5:6"),
    "SD_MOSI": ("A1:P2_5", "J5:5"),
    "SD_SCK": ("A1:P15_5", "J5:4"),
    "SEo": ("A1:P2_7", "R4:1", "R6:1"),
    "SUMm": ("A1:P0_5", "C3:2", "R6:2", "R8:2", "RV1:2", "RV1:3"),
    "SUMo": ("A1:P0_0", "C3:1", "R8:1"),
    # Ref2V5: salida del OPAref del PSoC (Vdda/2) en P3_6.  Es el comun analogico
    # -- polarizacion del geofono, guarda de J4 y el 47nF del pasabajos.  NO
    # alimenta las ramas IDAC: esas cuelgan de VREF_2V048 (ver abajo).
    "VREF": (
        "A1:P3_6",
        "J4:GUARD_2V5",
        "C4:2",
        "C6:1",
        "C7:1",
        "R2:2",
        "R3:1",
    ),
    # Referencia de calibracion generada por el AMS1117-ADJ.  El TAB del SOT-223
    # es electricamente VOUT, por eso va en la misma red.
    "VREF_2V048": (
        "U1:VOUT",
        "U1:TAB",
        "C18:1",
        "R22:1",
        "R11:1",
        "R12:1",
        "R13:1",
        "R14:1",
    ),
    "VREF_ADJ": ("U1:ADJ", "R22:2", "R23:1"),
    "SUM_REF": ("A1:P0_6", "C12:1", "C13:1", "R13:2"),
    "BP_REF": ("A1:P3_1", "C10:1", "C11:1", "R12:2"),
    "LP_REF": ("A1:P0_7", "C14:1", "C15:1", "R14:2"),
    "PGA_REF": ("A1:P3_0", "C8:1", "C9:1", "R11:2"),
}


# C6/C7 desacoplan el pin Vref (Ref2V5 = Vdda/2 bufferado por OPAref) del propio
# PSoC, así que viven en la hoja del PSoC y no en una etapa analógica.
TOP_LEVEL_PARTS: tuple[str, ...] = ("C6", "C7")


class NetClass(StrEnum):
    """How a net is treated by the board rules.

    Drives trace width, clearance and analog/digital separation.  Every net in
    ``NET_ENDPOINTS`` must appear in ``NET_CLASSES``; ``validate`` enforces it so
    a new net cannot silently inherit the generic defaults.
    """

    POWER = "power"
    GROUND = "ground"
    ANALOG = "analog"
    #: Calibration/bias references.  Analog, but quiet DC rather than signal --
    #: they get the analog rules plus their own decoupling discipline.
    ANALOG_REF = "analog_ref"
    DIGITAL = "digital"


NET_CLASSES: dict[str, NetClass] = {
    "+3V3_ESP": NetClass.POWER,
    "+5V_USB": NetClass.POWER,
    "GND": NetClass.GROUND,
    # Geophone chain, from the terminal through to the ADC input.
    "IN_P": NetClass.ANALOG,
    "IN_N": NetClass.ANALOG,
    "SEo": NetClass.ANALOG,
    "BP_COUPLE": NetClass.ANALOG,
    "BPm": NetClass.ANALOG,
    "BPo": NetClass.ANALOG,
    "BP_GAIN_ADJ": NetClass.ANALOG,
    "SUMm": NetClass.ANALOG,
    "SUMo": NetClass.ANALOG,
    "PGAo": NetClass.ANALOG,
    "LP_A": NetClass.ANALOG,
    "LPm": NetClass.ANALOG,
    "LPo": NetClass.ANALOG,
    "AMUX_CAP": NetClass.ANALOG,
    # References: the PSoC's own Ref2V5 and the AMS1117 rail with its divider.
    "VREF": NetClass.ANALOG_REF,
    "VREF_2V048": NetClass.ANALOG_REF,
    "VREF_ADJ": NetClass.ANALOG_REF,
    "PGA_REF": NetClass.ANALOG_REF,
    "BP_REF": NetClass.ANALOG_REF,
    "SUM_REF": NetClass.ANALOG_REF,
    "LP_REF": NetClass.ANALOG_REF,
    # PSoC <-> ESP32 link, microSD, OLED and the local buttons.
    "PSOC_I2C_SCL": NetClass.DIGITAL,
    "PSOC_I2C_SDA": NetClass.DIGITAL,
    "ESP_TX_TO_PSOC_RX": NetClass.DIGITAL,
    "PSOC_SYNC_IN": NetClass.DIGITAL,
    "SD_CS": NetClass.DIGITAL,
    "SD_MISO": NetClass.DIGITAL,
    "SD_MOSI": NetClass.DIGITAL,
    "SD_SCK": NetClass.DIGITAL,
    "OLED_CS": NetClass.DIGITAL,
    "OLED_DC": NetClass.DIGITAL,
    "OLED_MOSI": NetClass.DIGITAL,
    "OLED_RESET": NetClass.DIGITAL,
    "OLED_SCK": NetClass.DIGITAL,
    "BTN_UP": NetClass.DIGITAL,
    "BTN_DOWN": NetClass.DIGITAL,
    "BTN_OK": NetClass.DIGITAL,
    "BTN_BACK": NetClass.DIGITAL,
}


SUBSYSTEM_PARTS: dict[str, tuple[str, ...]] = {
    # R11/C8/C9 son la rama PGA_REF (PGAm_ref), que alimenta el Vref de PGAn:
    # pertenecen a la etapa de entrada/bias, no al acondicionamiento.
    "vref_regulator": ("U1", "R22", "R23", "C18", "C19"),
    "rbias": ("J4", "R2", "R3", "R11", "C8", "C9"),
    "signal_conditioning": (
        "C1",
        "C2",
        "C3",
        "C17",
        "C10",
        "C11",
        "C12",
        "C13",
        "R4",
        "R5",
        "R6",
        "R7",
        "R8",
        "R12",
        "R13",
        "RV1",
    ),
    "low_pass_filter": ("C4", "C5", "C14", "C15", "R9", "R10", "R14", "R15"),
    "communication": (
        "C16",
        "J5",
        "J6",
        "R1",
        "R17",
    ),
    "ui": (
        "A3",
        "R18",
        "R19",
        "R20",
        "R21",
        "SW2",
        "SW3",
        "SW4",
        "SW5",
    ),
}

SUBSYSTEM_PORT_NETS: dict[str, dict[str, str]] = {
    # GEO_P/GEO_N and IN_P/IN_N are distinct hierarchy ports joined inside
    # RBIAS.  This makes the geophone source and PSoC inputs explicit on the
    # top-level diagram without changing the flattened PCB connectivity.
    "vref_regulator": {
        "V5_IN": "+5V_USB",
        "VREF_2V048": "VREF_2V048",
        "GND": "GND",
    },
    "rbias": {
        "GEO_P": "IN_P",
        "GEO_N": "IN_N",
        "VREF": "VREF",
        "IN_P": "IN_P",
        "IN_N": "IN_N",
        "PGA_REF": "PGA_REF",
        "VREF_2V048": "VREF_2V048",
        "GND": "GND",
    },
    "signal_conditioning": {
        name: name
        for name in (
            "SEo",
            "BPm",
            "BPo",
            "SUMm",
            "SUMo",
            "PGAo",
            # No VREF port: once C6/C7 moved to the PSoC sheet and R11 to RBIAS,
            # nothing in this block sits on Ref2V5 any more.
            "BP_REF",
            "SUM_REF",
            "VREF_2V048",
            "GND",
        )
    }
    | {"PGAo_PSoC": "PGAo"},
    "low_pass_filter": {
        name: name for name in ("PGAo", "LPm", "LPo", "VREF", "LP_REF", "VREF_2V048", "GND")
    },
    "communication": {
        name: name
        for name in (
            "+3V3_ESP",
            "+5V_USB",
            "GND",
            "AMUX_CAP",
            "PSOC_I2C_SCL",
            "PSOC_I2C_SDA",
            "SD_CS",
            "SD_MISO",
            "SD_MOSI",
            "SD_SCK",
        )
    }
    | {
        "PSOC_RX": "ESP_TX_TO_PSOC_RX",
        "ESP_TX": "ESP_TX_TO_PSOC_RX",
        "PSOC_SYNC": "PSOC_SYNC_IN",
        "ESP_SYNC": "PSOC_SYNC_IN",
    },
    "ui": {
        name: name
        for name in (
            "+3V3_ESP",
            "GND",
            "BTN_UP",
            "BTN_DOWN",
            "BTN_OK",
            "BTN_BACK",
            "OLED_SCK",
            "OLED_MOSI",
            "OLED_CS",
            "OLED_DC",
            "OLED_RESET",
        )
    },
}

SUBSYSTEM_PUBLIC_INTERFACES: dict[str, tuple[str, ...]] = {
    "vref_regulator": ("V5_IN", "VREF_2V048", "GND"),
    "rbias": (
        "GEO_P",
        "GEO_N",
        "VREF",
        "IN_P",
        "IN_N",
        "PGA_REF",
        "VREF_2V048",
        "GND",
    ),
    "signal_conditioning": (
        "SEo",
        "BP_REF",
        "SUM_REF",
        "SUMo",
        "PGAo",
        "VREF_2V048",
    ),
    "low_pass_filter": ("PGAo", "VREF", "LP_REF", "LPo", "VREF_2V048"),
    "communication": (
        "PSOC_I2C_SCL",
        "PSOC_I2C_SDA",
        "PSOC_RX",
        "ESP_TX",
        "PSOC_SYNC",
        "ESP_SYNC",
    ),
    "ui": (
        "BTN_UP",
        "BTN_DOWN",
        "BTN_OK",
        "BTN_BACK",
        "OLED_SCK",
        "OLED_MOSI",
        "OLED_CS",
        "OLED_DC",
        "OLED_RESET",
    ),
}


PSOC_SIGNAL_PINOUT: dict[str, str] = {
    "Rx": "P15_0",
    "I2C_SDA": "P2_1",
    "Button_ONBOARD": "P2_2",
    "I2C_SCL": "P2_3",
    "SPIp_CS": "P1_6",
    "SPIp_SCK": "P15_5",
    "SPIp_MOSI": "P2_5",
    "SPIp_MISO": "P15_4",
    "SEo": "P2_7",
    "PGAo": "P2_6",
    "AMUX_CAP": "P15_3",
    "SYNC_IN": "P0_4",
    "INn": "P1_7",
    "INp": "P1_2",
    "SUM_ref": "P0_6",
    "LP_ref": "P0_7",
    "SUMm": "P0_5",
    "LPm": "P0_3",
    "LPo": "P0_1",
    "SUMo": "P0_0",
    "BPo": "P3_7",
    "Vref": "P3_6",
    "BPm": "P3_2",
    "BP_ref": "P3_1",
    "PGA_ref": "P3_0",
}


# --------------------------------------------------------------------------
# Code-defined placement, in board coordinates.  The board is 200 x 300 mm and
# the area is deliberately unconstrained: this is the home-etched prototype, so
# what matters is that everything is reachable with an iron, probeable with a
# scope, and routable on ONE face.  Compaction is the job of the SMD revision.
#
# Spacing rule that the previous layout got wrong: an axial resistor on a
# 10.16 mm pitch is ~13 mm long including its pads, so rotated 90 degrees it
# needs at least that much room in Y.  Rows are 20 mm apart and columns 16 mm,
# which clears the largest passive on the board (C1, a 10 mm radial) with room
# for a probe tip between neighbours.
# --------------------------------------------------------------------------

BOARD_WIDTH = 200.0
BOARD_HEIGHT = 300.0

PLACEMENTS: dict[str, tuple[float, float, float]] = {
    # --- Modules -----------------------------------------------------------
    # A1 is 110 x 25 mm, so it gets the full width along the bottom.
    "A1": (0.0, -120.0, 0.0),
    # A2 is 28 x 48 mm; kept on the right column, clear of A1's span.
    "A2": (72.0, -40.0, 0.0),
    "A3": (72.0, 30.0, 0.0),
    "J6": (-72.0, -142.0, 0.0),
    # --- Geophone input (guarded zone) -------------------------------------
    "J4": (-78.0, 132.0, 0.0),
    "R2": (-52.0, 132.0, 0.0),
    "R3": (-36.0, 132.0, 0.0),
    # PGA_REF branch: part of RBIAS since it sets PGAn's reference.
    "R11": (-14.0, 132.0, 0.0),
    "C8": (2.0, 132.0, 0.0),
    "C9": (16.0, 132.0, 0.0),
    # --- Band-pass ---------------------------------------------------------
    "R4": (-84.0, 104.0, 90.0),
    "C1": (-66.0, 104.0, 90.0),
    "R5": (-48.0, 104.0, 90.0),
    "C2": (-32.0, 104.0, 90.0),
    "C17": (-16.0, 104.0, 90.0),
    "R12": (2.0, 104.0, 90.0),
    "C10": (18.0, 104.0, 90.0),
    "C11": (32.0, 104.0, 90.0),
    # --- Summing stage -----------------------------------------------------
    "R6": (-84.0, 78.0, 90.0),
    "R7": (-68.0, 78.0, 90.0),
    "RV1": (-50.0, 78.0, 0.0),
    "R8": (-30.0, 78.0, 90.0),
    "C3": (-14.0, 78.0, 90.0),
    "R13": (2.0, 78.0, 90.0),
    "C12": (18.0, 78.0, 90.0),
    "C13": (32.0, 78.0, 90.0),
    # --- Low-pass filter ---------------------------------------------------
    "R15": (-84.0, 48.0, 90.0),
    "R9": (-68.0, 48.0, 90.0),
    "R10": (-52.0, 48.0, 90.0),
    "C4": (-36.0, 48.0, 90.0),
    "C5": (-22.0, 48.0, 90.0),
    "R14": (-6.0, 48.0, 90.0),
    "C14": (10.0, 48.0, 90.0),
    "C15": (24.0, 48.0, 90.0),
    # --- Reference regulator (AMS1117-ADJ) ---------------------------------
    "U1": (-84.0, 16.0, 0.0),
    "R22": (-64.0, 16.0, 90.0),
    "R23": (-48.0, 16.0, 90.0),
    "C18": (-32.0, 16.0, 90.0),
    "C19": (-18.0, 16.0, 90.0),
    # --- PSoC Ref2V5 decoupling (root sheet, next to A1) --------------------
    "C6": (-40.0, -96.0, 90.0),
    "C7": (-26.0, -96.0, 90.0),
    # --- Communication -----------------------------------------------------
    "J5": (20.0, -60.0, 0.0),
    "C16": (20.0, -80.0, 90.0),
    "R1": (40.0, -60.0, 90.0),
    "R17": (40.0, -80.0, 90.0),
    # --- Local UI: buttons on the right edge, pull-ups beside them ---------
    "SW2": (72.0, 122.0, 0.0),
    "SW3": (72.0, 102.0, 0.0),
    "SW4": (72.0, 82.0, 0.0),
    "SW5": (72.0, 62.0, 0.0),
    "R18": (48.0, 122.0, 90.0),
    "R19": (48.0, 102.0, 90.0),
    "R20": (48.0, 82.0, 90.0),
    "R21": (48.0, 62.0, 90.0),
}
