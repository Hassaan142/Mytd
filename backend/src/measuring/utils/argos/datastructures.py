from pydantic.dataclasses import dataclass
from typing import List, Tuple

from measuring.importing.argos import ArgosDrawnLine, ArgosPolygon


@dataclass(frozen=True)
class ArgosODFilter:
    from_port_line: ArgosDrawnLine = None
    to_port_line: ArgosDrawnLine = None
    from_polygon: ArgosPolygon = None
    to_polygon: ArgosPolygon = None

    def __post_init__(self):
        # Validates that either both port lines or both polygons are provided
        assert (self.from_port_line is not None and self.to_port_line is not None) or \
               (self.from_polygon is not None and self.to_polygon is not None), \
               "Either from_port_line and to_port_line or from_polygon and to_polygon must be provided."

        # Ensures that both cannot be set simultaneously
        assert not ((self.from_port_line is not None and self.to_port_line is not None) and \
                    (self.from_polygon is not None and self.to_polygon is not None)), \
               "You cannot set both port lines and polygons at the same time."

def argos_od_filter_to_tuple(argos_od_filter) -> Tuple:
    from_port_line = argos_od_filter.from_port_line
    to_port_line = argos_od_filter.to_port_line
    
    from_polygon = None
    if argos_od_filter.from_polygon:
        from_polygon = (
            argos_od_filter.from_polygon.name,
            argos_od_filter.from_polygon.type,
            tuple(
                (
                    port_line.x1,
                    port_line.y1,
                    port_line.x2,
                    port_line.y2,
                    port_line.name,
                    port_line.disabled
                )
                for port_line in argos_od_filter.from_polygon.port_lines
            )
        )
    
    to_polygon = None
    if argos_od_filter.to_polygon:
        to_polygon = (
            argos_od_filter.to_polygon.name,
            argos_od_filter.to_polygon.type,
            tuple(
                (
                    port_line.x1,
                    port_line.y1,
                    port_line.x2,
                    port_line.y2,
                    port_line.name,
                    port_line.disabled
                )
                for port_line in argos_od_filter.to_polygon.port_lines
            )
        )
    
    return from_port_line, to_port_line, from_polygon, to_polygon

def od_filter_array_to_tuples(argos_od_filters) -> List[Tuple]:
    return [argos_od_filter_to_tuple(od_filter) for od_filter in argos_od_filters]