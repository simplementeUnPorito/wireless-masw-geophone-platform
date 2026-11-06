from jitx.circuit import Circuit
from jitx.common import Power
from jitx.component import Component
from jitx.container import inline
from jitx.landpattern import PadMapping
from jitx.net import Port, provide
from jitx.sample import SampleDesign
from jitx.toleranced import Toleranced
from jitxlib.landpatterns.generators.soic import SOIC
from jitxlib.landpatterns.ipc import DensityLevel
from jitxlib.symbols.box import BoxSymbol, Column, PinGroup, Row


class Mycomponent(Component):
    """PART, DESCRIPTION"""

    mpn = "MANUFACTURER PART NUMBER"
    manufacturer = "MANUFACTURER NAME"
    reference_prefix = "LETTER"

    VCC = Port()
    GND = Port()
    PINNAME1 = Port()
    PINNAME2 = Port()
    PINNAME3 = Port()
    PINNAME5 = Port()
    PINNAME6 = Port()
    PINNAME7 = Port()

    def __init__(self):
        self.landpattern = (
            SOIC(num_leads=8)
            .narrow(
                span=Toleranced.min_max(5.8, 6.2),
                package_length=Toleranced.min_max(4.8, 5.0),
            )
            .density_level(density_level=DensityLevel.A)
        )
        self.mappings = [
            PadMapping(
                {
                    self.VCC: self.landpattern.p[8],
                    self.GND: self.landpattern.p[4],
                    self.PINNAME1: self.landpattern.p[1],
                    self.PINNAME2: self.landpattern.p[2],
                    self.PINNAME3: self.landpattern.p[3],
                    self.PINNAME5: self.landpattern.p[5],
                    self.PINNAME6: self.landpattern.p[6],
                    self.PINNAME7: self.landpattern.p[7],
                }
            )
        ]

        self.symbol = BoxSymbol(
            rows=[
                Row(
                    left=[PinGroup([self.PINNAME1, self.PINNAME3])],
                    right=[PinGroup([self.PINNAME2, self.PINNAME5, self.PINNAME6, self.PINNAME7])],
                )
            ],
            columns=[
                Column(
                    up=[PinGroup([self.VCC])],
                    down=[PinGroup([self.GND])],
                )
            ],
        )

        @provide(Power)
        def power(self, p: Power):
            return [{p.Vp: self.VCC, p.Vn: self.GND}]


# Makes a design with default rules, stackup, substrate and just the component. Making it appear in the design dropdown to be runnable.
class MycomponentDesign(SampleDesign):
    @inline
    class circuit(Circuit):
        comp = Mycomponent()
