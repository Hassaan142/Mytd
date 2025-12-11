from measuring.importing.argos import (
    ArgosTrackCountingConfig,
    ArgosPortLine,
    ArgosPolygon,
)
from measuring.importing.tests.port_lines import (
    PORT_LINES_UNI_MENSA_1_2_0,
    PORT_LINES_UNI_MENSA_1_2_0_P1,
    PORT_LINES_UNI_MENSA_1_2_0_P2,
    PORT_LINES_UNI_MENSA_1_2_0_P3,
)

PARSED_CONFIG_UNI_MENSA_1_2_0 = ArgosTrackCountingConfig(
    lines=[ArgosPortLine(**pl) for pl in PORT_LINES_UNI_MENSA_1_2_0],
    fps=15,
    polygon_mode=True,
    tracking_version="v0.0.4",
    pitch_angle=23.0,
    pd_polygons=[
        ArgosPolygon(
            name="P1", type="pedestrians", port_lines=PORT_LINES_UNI_MENSA_1_2_0_P1
        ),
        ArgosPolygon(
            name="P2", type="pedestrians", port_lines=PORT_LINES_UNI_MENSA_1_2_0_P2
        ),
        ArgosPolygon(
            name="P3", type="pedestrians", port_lines=PORT_LINES_UNI_MENSA_1_2_0_P3
        ),
    ],
)
