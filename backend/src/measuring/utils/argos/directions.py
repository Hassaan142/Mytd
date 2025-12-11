import typing

from measuring.utils.datastructures import MeasuringObjectMultiDirection


def resolve_direction_conflicts(
        directions: typing.List[MeasuringObjectMultiDirection],
) -> typing.List[MeasuringObjectMultiDirection]:
    # TODO: more precise resolving algorithm

    clockwise_sorted_directions = [
        MeasuringObjectMultiDirection.N,
        MeasuringObjectMultiDirection.NE,
        MeasuringObjectMultiDirection.E,
        MeasuringObjectMultiDirection.SE,
        MeasuringObjectMultiDirection.S,
        MeasuringObjectMultiDirection.SW,
        MeasuringObjectMultiDirection.W,
        MeasuringObjectMultiDirection.NW,
    ]
    resolved_directions = []

    max_directions = len(clockwise_sorted_directions)
    for direction in directions:
        if direction not in resolved_directions:
            resolved_directions.append(direction)
        else:
            sorted_ind = clockwise_sorted_directions.index(direction)
            for i in range(0, max_directions):
                resolved_direction = clockwise_sorted_directions[
                    (i + sorted_ind + 1) % max_directions
                    ]
                if resolved_direction not in resolved_directions:
                    resolved_directions.append(resolved_direction)
                    break

    return resolved_directions
