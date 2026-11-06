"""Static validation for the source specification, independent of the backend."""

from collections import Counter

from .spec import (
    ESP32_PIN_NAMES,
    GEOPHONE_PIN_NAMES,
    NAMED_PART_PINS,
    NET_CLASSES,
    NET_ENDPOINTS,
    OLED_PIN_NAMES,
    PARTS,
    PLACEMENTS,
    PSOC_PIN_NAMES,
    PSOC_SIGNAL_PINOUT,
    SUBSYSTEM_PARTS,
    SUBSYSTEM_PORT_NETS,
    SUBSYSTEM_PUBLIC_INTERFACES,
    TOP_LEVEL_PARTS,
)


EXPECTED_NETS = 41
EXPECTED_PARTS = 53
EXPECTED_PSOC_SIGNALS = 25
EXPECTED_PSOC_PINS = 52
EXPECTED_ESP32_PINS = 38
SUPPORTED_PART_KINDS = {
    "psoc-kit",
    "esp32-kit",
    "oled-spi",
    "resistor",
    "capacitor",
    "polar-cap",
    "polar-cap-large",
    "potentiometer",
    "ui-button",
    "geophone-terminal-3",
    "header-2",
    "terminal-2",
    "header-6",
    "ldo-adj",
}


def validate() -> None:
    errors: list[str] = []
    if len(PARTS) != EXPECTED_PARTS:
        errors.append(f"expected {EXPECTED_PARTS} parts, found {len(PARTS)}")
    if len(NET_ENDPOINTS) != EXPECTED_NETS:
        errors.append(f"expected {EXPECTED_NETS} nets, found {len(NET_ENDPOINTS)}")
    if len(PSOC_SIGNAL_PINOUT) != EXPECTED_PSOC_SIGNALS:
        errors.append(
            f"expected {EXPECTED_PSOC_SIGNALS} PSoC signals, found {len(PSOC_SIGNAL_PINOUT)}"
        )
    if len(PSOC_PIN_NAMES) != EXPECTED_PSOC_PINS:
        errors.append(f"expected {EXPECTED_PSOC_PINS} named PSoC pins, found {len(PSOC_PIN_NAMES)}")
    if len(ESP32_PIN_NAMES) != EXPECTED_ESP32_PINS:
        errors.append(
            f"expected {EXPECTED_ESP32_PINS} named ESP32 pins, found {len(ESP32_PIN_NAMES)}"
        )

    subsystem_parts = tuple(
        reference for references in SUBSYSTEM_PARTS.values() for reference in references
    )
    # A1/A2 and the PSoC-sheet decoupling (TOP_LEVEL_PARTS) live on the root
    # sheet; every other component belongs to exactly one subsystem.
    if Counter(subsystem_parts) != Counter(set(PARTS) - {"A1", "A2"} - set(TOP_LEVEL_PARTS)):
        errors.append(
            "hierarchical subsystems must contain every component except "
            "A1/A2 and the root-sheet parts exactly once"
        )
    if set(TOP_LEVEL_PARTS) - set(PARTS):
        errors.append("TOP_LEVEL_PARTS references components that do not exist")

    # Every net must carry a class, or it silently falls back to the generic
    # trace/clearance defaults instead of the analog or power rules.
    unclassified = sorted(set(NET_ENDPOINTS) - set(NET_CLASSES))
    if unclassified:
        errors.append(f"nets without a NetClass: {unclassified}")
    stale_classes = sorted(set(NET_CLASSES) - set(NET_ENDPOINTS))
    if stale_classes:
        errors.append(f"NET_CLASSES names nets that no longer exist: {stale_classes}")

    required_group_interfaces = {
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
    if SUBSYSTEM_PUBLIC_INTERFACES != required_group_interfaces:
        errors.append("hierarchical subsystem interfaces do not match the required design")

    for subsystem_name, public_ports in SUBSYSTEM_PUBLIC_INTERFACES.items():
        missing_ports = set(public_ports) - set(SUBSYSTEM_PORT_NETS[subsystem_name])
        if missing_ports:
            errors.append(f"{subsystem_name} is missing hierarchy ports: {sorted(missing_ports)}")

    part_to_subsystem = {
        reference: subsystem_name
        for subsystem_name, references in SUBSYSTEM_PARTS.items()
        for reference in references
    }
    for net_name, nodes in NET_ENDPOINTS.items():
        endpoint_owners = {
            part_to_subsystem.get(node.split(":", maxsplit=1)[0], "top") for node in nodes
        }
        if len(endpoint_owners) < 2:
            continue
        for owner in endpoint_owners - {"top"}:
            if net_name not in SUBSYSTEM_PORT_NETS[owner].values():
                errors.append(f"cross-hierarchy net {net_name} is not exposed by {owner}")

    for module, pin_names in (
        ("PSoC", PSOC_PIN_NAMES),
        ("ESP32", ESP32_PIN_NAMES),
        ("OLED", OLED_PIN_NAMES),
        ("Geophone", GEOPHONE_PIN_NAMES),
    ):
        if len(set(pin_names)) != len(pin_names):
            errors.append(f"{module} repeats a physical pin name")

    unknown_kinds = sorted({spec.kind for spec in PARTS.values()} - SUPPORTED_PART_KINDS)
    if unknown_kinds:
        errors.append(f"parts use unsupported kinds: {unknown_kinds}")

    endpoints = [endpoint for nodes in NET_ENDPOINTS.values() for endpoint in nodes]
    endpoint_counts = Counter(endpoints)
    duplicates = sorted(endpoint for endpoint, count in endpoint_counts.items() if count > 1)
    if duplicates:
        errors.append(f"physical pins assigned to multiple nets: {duplicates}")

    for net_name, nodes in NET_ENDPOINTS.items():
        if len(nodes) < 2:
            errors.append(f"net {net_name} has fewer than two endpoints")
        for endpoint in nodes:
            reference, pin = endpoint.split(":", maxsplit=1)
            if reference not in PARTS:
                errors.append(f"net {net_name} references unknown part {reference}")
            elif reference == "A1" and pin not in PSOC_PIN_NAMES:
                errors.append(f"net {net_name} uses unknown PSoC port name: {pin}")
            elif reference == "A2" and pin not in ESP32_PIN_NAMES:
                errors.append(f"net {net_name} uses unknown ESP32 port name: {pin}")
            elif reference in NAMED_PART_PINS and pin not in NAMED_PART_PINS[reference]:
                errors.append(f"net {net_name} uses unknown named port: {endpoint}")
            elif reference not in ("A1", "A2") and not pin.isdigit():
                if reference not in NAMED_PART_PINS:
                    errors.append(f"non-module endpoint is not numeric: {endpoint}")

    for signal, port_name in PSOC_SIGNAL_PINOUT.items():
        if port_name not in PSOC_PIN_NAMES:
            errors.append(f"PSoC signal {signal} uses unknown named port {port_name}")

    critical_analog_topology = {
        "IN_P": ("A1:P1_2", "J4:GEO_P", "R2:1"),
        "IN_N": ("A1:P1_7", "J4:GEO_N", "R3:2"),
        "SEo": ("A1:P2_7", "R4:1", "R6:1"),
        "BP_COUPLE": ("R4:2", "C1:1"),
        "BPm": ("A1:P3_2", "C1:2", "C2:2", "C17:2", "R5:2"),
        "BPo": ("A1:P3_7", "C2:1", "C17:1", "R5:1", "R7:1"),
        "SUMm": ("A1:P0_5", "C3:2", "R6:2", "R8:2", "RV1:2", "RV1:3"),
        "SUMo": ("A1:P0_0", "C3:1", "R8:1"),
        "PGAo": ("A1:P2_6", "R15:1"),
        "LP_A": ("R15:2", "R9:1", "R10:1", "C4:1"),
        "LPm": ("A1:P0_3", "R9:2", "C5:2"),
        "LPo": ("A1:P0_1", "R10:2", "C5:1"),
        "BP_REF": ("A1:P3_1", "C10:1", "C11:1", "R12:2"),
        "SUM_REF": ("A1:P0_6", "C12:1", "C13:1", "R13:2"),
        "LP_REF": ("A1:P0_7", "C14:1", "C15:1", "R14:2"),
        "PGA_REF": ("A1:P3_0", "C8:1", "C9:1", "R11:2"),
    }
    for net_name, expected_nodes in critical_analog_topology.items():
        if NET_ENDPOINTS.get(net_name) != expected_nodes:
            errors.append(f"{net_name} no longer matches the audited PSoC analog topology")

    # The four 30k IDAC branches hang off the AMS1117 output, NOT off the
    # PSoC's own Ref2V5 pin.  Keeping these two checks apart is the whole point:
    # merging the nets is exactly the bug this guards against.
    if not {
        "U1:VOUT",
        "U1:TAB",
        "R22:1",
        "C18:1",
        "R11:1",
        "R12:1",
        "R13:1",
        "R14:1",
    }.issubset(NET_ENDPOINTS.get("VREF_2V048", ())):
        errors.append("VREF_2V048 must feed the four 30k IDAC reference branches")
    if {"R11:1", "R12:1", "R13:1", "R14:1"} & set(NET_ENDPOINTS.get("VREF", ())):
        errors.append("IDAC reference branches must not hang off the 2.5 V VREF net")
    if NET_ENDPOINTS.get("VREF_ADJ") != ("U1:ADJ", "R22:2", "R23:1"):
        errors.append("AMS1117 feedback divider is not wired as R22/R23 into ADJ")

    if NET_ENDPOINTS.get("VREF") is None or not {
        "A1:P3_6",
        "J4:GUARD_2V5",
        "R2:2",
        "R3:1",
    }.issubset(NET_ENDPOINTS["VREF"]):
        errors.append("VREF no longer joins the PSoC Ref2V5 pin, the guard and Rbias")

    missing_placements = sorted(set(PARTS) - set(PLACEMENTS))
    if missing_placements:
        errors.append(f"parts without initial placement: {missing_placements}")

    required_interface = {
        "ESP_TX_TO_PSOC_RX",
        "PSOC_I2C_SDA",
        "PSOC_I2C_SCL",
        "PSOC_SYNC_IN",
        "SD_CS",
        "SD_SCK",
        "SD_MOSI",
        "SD_MISO",
    }
    missing_interface = sorted(required_interface - set(NET_ENDPOINTS))
    if missing_interface:
        errors.append(f"missing digital interface nets: {missing_interface}")

    forbidden_parts = sorted({"J3", "SW1", "D1"} & set(PARTS))
    if forbidden_parts:
        errors.append(f"obsolete external parts still present: {forbidden_parts}")

    forbidden_nets = sorted(
        {"SYNC_EXT_IN", "BUTTON_IN", "PSOC_UART_TX_OD", "LED_OUT"} & set(NET_ENDPOINTS)
    )
    if forbidden_nets:
        errors.append(f"obsolete nets still present: {forbidden_nets}")

    if "A1:P2_2" in endpoints:
        errors.append("on-board PSoC button P2_2 must not be wired externally")

    guard_endpoint = "J4:GUARD_2V5"
    if guard_endpoint not in NET_ENDPOINTS.get("VREF", ()):
        errors.append("geophone guard must be connected to the 2.5 V VREF net")

    for reference in ("SW2", "SW3", "SW4", "SW5"):
        if NAMED_PART_PINS.get(reference) != ("SIGNAL", "GND"):
            errors.append(f"{reference} must expose two nets mapped to four physical pads")

    required_usb_power = {"A1:VDD", "A2:V5", "J5:1", "J6:1"}
    if not required_usb_power.issubset(NET_ENDPOINTS.get("+5V_USB", ())):
        errors.append("USB VBUS must power the PSoC, ESP32 and microSD 5 V inputs")

    if "J6:2" not in NET_ENDPOINTS.get("GND", ()):
        errors.append("the 5 V input header return pin must connect to GND")

    if errors:
        raise SystemExit("JITX port validation failed:\n- " + "\n- ".join(errors))

    print(
        "JITX port specification OK: "
        f"{len(PARTS)} parts, {len(NET_ENDPOINTS)} active nets, "
        f"{len(endpoints)} connected physical endpoints, "
        f"{len(PSOC_SIGNAL_PINOUT)} locked PSoC signals, "
        f"{len(PSOC_PIN_NAMES) + len(ESP32_PIN_NAMES) + len(OLED_PIN_NAMES) + len(GEOPHONE_PIN_NAMES)} "
        "named module pins, "
        "supported THT and hybrid component families."
    )


if __name__ == "__main__":
    validate()
