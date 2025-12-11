import math
import cv2
import numpy as np
import typing
import sympy
from sympy import Point, Line
from track_counting.settings import DEFAULT_CAMERA_PITCH_ANGLE, DEFAULT_CAMERA_ROLL, DEFAULT_CAMERA_ELEVATION, \
    DEFAULT_CAMERA_VERTICAL_FOV

from measuring.importing.argos import ArgosDistanceLine, ArgosPortLine
from measuring.utils.argos.camera import (
    CameraParams,
)


def calculate_orthogonal_lines(
    line: ArgosDistanceLine,
    img_shape: typing.Tuple[int, int],
    names: typing.Optional[typing.Tuple[str, str]] = ("A", "B"),
    pitch_angle: float = None,
) -> typing.Tuple[ArgosPortLine, ArgosPortLine]:
    camera_params = CameraParams()
    camera_params.fov = DEFAULT_CAMERA_VERTICAL_FOV
    camera_params.elevation = DEFAULT_CAMERA_ELEVATION
    camera_params.roll = DEFAULT_CAMERA_ROLL
    camera_params.width = img_shape[0]
    camera_params.height = img_shape[1]

    camera_params.tilt = pitch_angle or DEFAULT_CAMERA_PITCH_ANGLE

    cam2world = generate_projection_matrix(camera_params, False)
    world2cam = generate_projection_matrix(camera_params, True)

    first_point = Point(line.x1 * camera_params.width, line.y1 * camera_params.height)
    second_point = Point(line.x2 * camera_params.width, line.y2 * camera_params.height)

    first_point_projected = perspective_transform_point(first_point, cam2world)
    second_point_projected = perspective_transform_point(second_point, cam2world)

    perpendicular_lines_projected = get_perpendicular_lines(
        first_point_projected, second_point_projected
    )

    perpendicular_lines = perspective_transform_lines(
        perpendicular_lines_projected, world2cam
    )

    extended_lines = extend_perpendicular_lines(perpendicular_lines, img_shape)

    line_1, line_2 = extended_lines
    new_line1 = create_counting_line(line_1[0], line_1[1], names[0], img_shape)

    new_line2 = create_counting_line(line_2[0], line_2[1], names[1], img_shape)

    return new_line1, new_line2


def extend_perpendicular_lines(
    lines: typing.Tuple[sympy.Line, ...], img_shape: typing.Tuple[int, int]
):
    view_port_lines = get_view_port_lines(img_shape)

    result = []
    for line in lines:
        line_intersects_indexes = get_intersection_indexes(
            line, view_port_lines, img_shape
        )
        extended_line = find_intersection_points(
            line, view_port_lines, line_intersects_indexes
        )
        result.append(extended_line)

    return result


def get_perpendicular_lines(
    point_1: sympy.Point, point_2: sympy.Point
) -> typing.Tuple[sympy.Line, sympy.Line]:
    sympy_line = Line(point_1, point_2)

    line_1 = sympy_line.perpendicular_line(point_1)
    line_2 = sympy_line.perpendicular_line(point_2)

    return line_1, line_2


def create_counting_line(
    point_1: sympy.Point,
    point_2: sympy.Point,
    line_name: str,
    img_shape: typing.Tuple[int, int],
) -> ArgosPortLine:
    img_width, img_height = img_shape

    return ArgosPortLine(
        x1=float(point_1.x / img_width),
        y1=float(point_1.y / img_height),
        x2=float(point_2.x / img_width),
        y2=float(point_2.y / img_height),
        name=line_name,
        disabled=False,
    )


def get_view_port_lines(
    img_shape: typing.Tuple[int, int]
) -> typing.Tuple[sympy.Line, sympy.Line, sympy.Line, sympy.Line]:
    img_width, img_height = img_shape
    view_port_tl = Point(0, 0)
    view_port_tr = Point(img_width, 0)
    view_port_bl = Point(0, img_height)
    view_port_br = Point(img_width, img_height)

    return (
        Line(view_port_tl, view_port_tr),
        Line(view_port_tr, view_port_br),
        Line(view_port_br, view_port_bl),
        Line(view_port_bl, view_port_tl),
    )


def find_intersection_points(
    line: sympy.Line,
    view_port_lines: typing.Tuple[sympy.Line, ...],
    line_indexes: typing.Tuple[int, ...],
) -> typing.Tuple[sympy.Point, ...]:
    l2_intersection_points = []
    for index, vp_line in enumerate(view_port_lines):
        if index not in line_indexes:
            continue

        intersection_points = vp_line.intersection(line)
        if len(intersection_points) == 0:
            continue

        intersection_point = intersection_points[0]
        l2_intersection_points.append(intersection_point)

    return tuple(l2_intersection_points)


def get_intersection_indexes(
    line: sympy.Line,
    view_port_lines: typing.Tuple[sympy.Line, ...],
    img_shape: typing.Tuple[int, int],
) -> typing.Tuple[int, ...]:
    img_width, img_height = img_shape
    view_port_intersection_indexes = []
    for index, vp_line in enumerate(view_port_lines):
        intersection_points = vp_line.intersection(line)
        if len(intersection_points) == 0:
            continue

        intersection_point = intersection_points[0]
        if intersection_point.x < 0 or intersection_point.x > img_width:
            continue

        if intersection_point.y < 0 or intersection_point.y > img_height:
            continue

        view_port_intersection_indexes.append(index)

    return tuple(view_port_intersection_indexes)


def generate_projection_matrix(camera_params: CameraParams, reverse: bool) -> np.array:
    width = camera_params.width
    height = camera_params.height
    fov = camera_params.fov
    elevation = camera_params.elevation
    tilt = camera_params.tilt
    roll = camera_params.roll

    if tilt < 0.1 or tilt > 89.9:
        raise ValueError("error.invalid_tilt_range_error")

    fov = fov * math.pi / 180.0
    roll = roll * math.pi / 180.0
    tilt = tilt * math.pi / 180.0

    ang = fov / 2

    mid_adv = elevation / math.tan(tilt)
    mid_len = elevation / math.sin(tilt)
    mid_side_adv = mid_len * math.tan(ang)

    bot_adv = elevation / math.tan(tilt + ang)
    bot_len = elevation / math.sin(tilt + ang)
    bot_side_adv = bot_len * math.tan(ang)

    cr = math.cos(roll)
    sr = math.sin(roll)

    rotcam = np.array(
        [
            [width / 2 - height / 2, height / 2],
            [width / 2 + height / 2, height / 2],
            [width / 2 - height / 2, height],
            [width / 2 + height / 2, height],
        ],
        dtype="float32",
    )

    cam = np.array(
        [
            [
                cr * rotcam[0][0] - sr * rotcam[0][1],
                sr * rotcam[0][0] + cr * rotcam[0][1],
            ],
            [
                cr * rotcam[1][0] - sr * rotcam[1][1],
                sr * rotcam[1][0] + cr * rotcam[1][1],
            ],
            [
                cr * rotcam[2][0] - sr * rotcam[2][1],
                sr * rotcam[2][0] + cr * rotcam[2][1],
            ],
            [
                cr * rotcam[3][0] - sr * rotcam[3][1],
                sr * rotcam[3][0] + cr * rotcam[3][1],
            ],
        ],
        dtype="float32",
    )

    world = np.array(
        [
            [-mid_side_adv, mid_adv],
            [mid_side_adv, mid_adv],
            [-bot_side_adv, bot_adv],
            [bot_side_adv, bot_adv],
        ],
        dtype="float32",
    )

    if reverse:
        return cv2.getPerspectiveTransform(world, cam)
    else:
        return cv2.getPerspectiveTransform(cam, world)


def perspective_transform_point(
    pt: typing.Tuple[float, float], mat: np.array
) -> sympy.Point:
    src = np.array([[pt]], dtype="float32")
    dst = cv2.perspectiveTransform(src, mat)

    return Point(dst[0][0])


def perspective_transform_line(line: sympy.Line, mat: np.array) -> sympy.Line:
    p1 = perspective_transform_point((line.p1.x, line.p1.y), mat)
    p2 = perspective_transform_point((line.p2.x, line.p2.y), mat)

    return Line(p1, p2)


def perspective_transform_lines(
    lines: typing.Tuple[sympy.Line, ...], mat: np.array
) -> typing.Tuple[sympy.Line, ...]:
    transformed_lines = []
    for line in lines:
        new_line = perspective_transform_line(line, mat)
        transformed_lines.append(new_line)

    return tuple(transformed_lines)
