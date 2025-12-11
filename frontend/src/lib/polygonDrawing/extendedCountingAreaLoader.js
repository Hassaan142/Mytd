/*
 * DO NOT CHANGE ANYTHING IN THIS FILE.
 * It is extracted from argos-ui repository.
 * */
const logger = console;
const COLLINEAR_VALUE = 0;
const COUNTER_CLOCKWISE_VALUE = 1;
const CLOCKWISE_VALUE = 2;

class CustomPolygon {
  constructor(points) {
    this.points = points;
  }

  centroid() {
    // Calculate centroid by averaging all points
    const sumX = this.points.reduce((acc, point) => acc + point[0], 0);
    const sumY = this.points.reduce((acc, point) => acc + point[1], 0);
    const centerX = sumX / this.points.length;
    const centerY = sumY / this.points.length;
    return [centerX, centerY];
  }
}

// DCA-1032 Improve half-angle (bisector) calculation.
// There is a similar class in track-counting module with similar code
// the only difference is usage of 'Shapely' library. The code is
// implemented in both places for BC for old measurements. At the
// beginning, areas behind counting lines were calculated on the server.
// The algorithm was so slow that we had to move it to JS.
export default class CountingAreaLoader {
  /**
   * Gets the imaginary outer polygon based on the width and height of the image/canvas.
   *
   * @param {number} width - Width of the image.
   * @param {number} height - Height of the image.
   *
   * @returns {Object} - Object representing the outer polygon.
   */
  getOuterPolygon(width, height) {
    return {
      A1: {
        points: [
          [0, 0],
          [width, 0],
        ],
        neighbors: ['B1', 'D1'],
        vertices: {
          B1: [width, 0],
          D1: [0, 0],
        },
      },
      B1: {
        points: [
          [width, 0],
          [width, height],
        ],
        neighbors: ['A1', 'C1'],
        vertices: {
          A1: [width, 0],
          C1: [width, height],
        },
      },
      C1: {
        points: [
          [width, height],
          [0, height],
        ],
        neighbors: ['B1', 'D1'],
        vertices: {
          B1: [width, height],
          D1: [0, height],
        },
      },
      D1: {
        points: [
          [0, height],
          [0, 0],
        ],
        neighbors: ['A1', 'C1'],
        vertices: {
          C1: [0, height],
          A1: [0, 0],
        },
      },
    };
  }

  /**
   * Generates a polygon from counting lines based on the provided image shape.
   *
   * @param {Array} countingLines - Array of counting lines.
   * @param {Array} imgShape - Shape of the image [width, height].
   *
   * @returns {CustomPolygon} - Generated polygon.
   */
  getPolygonFromCountingLines(countingLines, imgShape) {
    const [imgWidth, imgHeight] = imgShape;
    const polygonPoints = [];
    if (countingLines.length === 0) {
      throw TypeError(
        'Could not generate polygon: No counting lines provided.' +
          'Ensure at least one counting line is passed as an argument.'
      );
    }

    // Iterate through each counting line
    for (const line of countingLines) {
      // Convert relative coordinates to absolute image coordinates and add to polygonPoints
      polygonPoints.push([line.rx * imgWidth, line.ry * imgHeight]);
      polygonPoints.push([line.rx1 * imgWidth, line.ry1 * imgHeight]);
    }

    return new CustomPolygon(polygonPoints);
  }

  /**
   * Calculates the orientation of three points (p1, p2, p3).
   *
   * @param {Array} p1 - First point [x, y].
   * @param {Array} p2 - Second point [x, y].
   * @param {Array} p3 - Third point [x, y].
   *
   * @returns {number} - Orientation value (COLLINEAR_VALUE, COUNTER_CLOCKWISE_VALUE, or CLOCKWISE_VALUE).
   */
  orientation(p1, p2, p3) {
    // Check if each point has exactly two coordinates (x, y)
    if (p1.length !== 2 || p2.length !== 2 || p3.length !== 2) {
      throw new TypeError(
        'Could not calculate orientation: ' +
          'Each point must be an array of two numbers [x, y]. Please check the input points.'
      );
    }

    // Calculate the cross product to determine orientation
    const val = (p2[1] - p1[1]) * (p3[0] - p2[0]) - (p2[0] - p1[0]) * (p3[1] - p2[1]);

    // Check if points are collinear
    if (val === 0) return COLLINEAR_VALUE;

    // Return orientation based on the sign of the cross product
    return val > 0 ? COUNTER_CLOCKWISE_VALUE : CLOCKWISE_VALUE;
  }

  /**
   * Determines the orientation of a polygon defined by its vertices.
   *
   * @param {Array} vertices - Array of vertices defining the polygon.
   *
   * @returns {number} - Orientation value (COUNTER_CLOCKWISE_VALUE or CLOCKWISE_VALUE).
   */
  determinePolygonOrientation(vertices) {
    // Initialize sum to store the total cross product sum
    let sum = 0;

    for (let i = 0; i < vertices.length; i++) {
      // Calculate the index of the next vertex, considering wrapping around for the last vertex
      const j = (i + 1) % vertices.length;
      // Calculate the cross product and accumulate it to the sum
      sum += (vertices[j][0] - vertices[i][0]) * (vertices[j][1] + vertices[i][1]);
    }

    // Determine the orientation based on the sign of the total cross product sum
    return sum > 0 ? COUNTER_CLOCKWISE_VALUE : CLOCKWISE_VALUE;
  }

  /**
   * Calculates the bisector vector of three points (p1, p2, p3).
   *
   * @param {Array} p1 - First point [x, y].
   * @param {Array} p2 - Second point [x, y].
   * @param {Array} p3 - Third point [x, y].
   *
   * @returns {Array} - Bisector vector [x, y].
   */
  calculateBisector(p1, p2, p3) {
    // Check if each point has exactly two coordinates
    if (p1.length !== 2 || p2.length !== 2 || p3.length !== 2) {
      throw new TypeError(
        'Could not calculate bisector:' +
          'Each point must be an array of two numbers [x, y]. Please check the input points.'
      );
    }

    // Calculate vectors v1 and v2 from p1 to p2 and from p3 to p2, respectively
    const v1 = [p1[0] - p2[0], p1[1] - p2[1]];
    const v2 = [p3[0] - p2[0], p3[1] - p2[1]];
    // Calculate the norms of vectors v1 and v2
    const v1Norm = Math.hypot(v1[0], v1[1]);
    const v2Norm = Math.hypot(v2[0], v2[1]);
    // Calculate the sum of normalized vectors v1 and v2 to get the bisector vector
    const bisector = [v1[0] / v1Norm + v2[0] / v2Norm, v1[1] / v1Norm + v2[1] / v2Norm];
    // Calculate the norm of the bisector vector
    const bisectorNorm = Math.hypot(bisector[0], bisector[1]);
    // Normalize the bisector vector and reverse its direction to get the final bisector vector
    return [-bisector[0] / bisectorNorm, -bisector[1] / bisectorNorm];
  }

  /**
   * Finds the intersection point of a ray (starting at point p and extending in direction) with the boundary.
   *
   * @param {Array} p - Starting point of the ray [x, y].
   * @param {Array} direction - Direction vector of the ray [dx, dy].
   *
   * @returns {Array|null} - Intersection point [x, y] or null if no intersection.
   */
  findIntersectionWithBoundary(p, direction) {
    const tValues = [];
    if (direction.length !== 2) {
      logger.error('Direction must have exactly two coordinates but it has', direction.length);
      return null;
    }

    // Calculate t values for intersection with vertical boundaries if direction[0] is not zero
    if (direction[0] !== 0) {
      tValues.push(-p[0] / direction[0], (1 - p[0]) / direction[0]);
    }

    // Calculate t values for intersection with horizontal boundaries if direction[1] is not zero
    if (direction[1] !== 0) {
      tValues.push(-p[1] / direction[1], (1 - p[1]) / direction[1]);
    }

    // Filter out negative t values (which represent intersections behind the starting point)
    const positiveTs = tValues.filter((t) => t > 0);

    // If there are no positive t values, it means no intersection with the boundary, return null
    if (!positiveTs.length) return null;

    // Find the smallest positive t value (nearest intersection point) and calculate the intersection coordinates
    const t = Math.min(...positiveTs);

    return [p[0] + t * direction[0], p[1] + t * direction[1]];
  }

  /**
   * Adjusts the direction of the bisector based on its orientation relative to the polygon.
   *
   * @param {Array} p1 - First point [x, y].
   * @param {Array} p2 - Second point [x, y].
   * @param {Array} p3 - Third point [x, y].
   * @param {number} orientationPolygon - Orientation of the polygon (CLOCKWISE_VALUE or COUNTER_CLOCKWISE_VALUE).
   *
   * @returns {Array} - Adjusted bisector direction [x, y].
   */
  adjustBisectorDirection(p1, p2, p3, orientationPolygon) {
    const bisector = this.calculateBisector(p1, p2, p3);
    // Create a mock point by adding the bisector vector to point p2
    const mockPoint = [p2[0] + bisector[0], p2[1] + bisector[1]];
    // Determine if the mock point is inside or outside the polygon based on its orientation
    const isInside =
      orientationPolygon === CLOCKWISE_VALUE
        ? this.orientation(p1, p2, mockPoint) === CLOCKWISE_VALUE
        : this.orientation(p1, p2, mockPoint) === COUNTER_CLOCKWISE_VALUE;

    // If the mock point is inside the polygon, reverse the direction of the bisector vector
    if (isInside) {
      bisector[0] = -bisector[0];
      bisector[1] = -bisector[1];
    }

    return bisector;
  }

  /**
   * Finds an edge line for a polygon line defined by its vertices.
   *
   * @param {Object} polygonLine - Polygon line object with properties 'rx1' and 'ry1'.
   * @param {Array} vertices - Array of vertices defining the polygon.
   * @param {number} polygonOrientation - Orientation of the polygon (CLOCKWISE_VALUE or COUNTER_CLOCKWISE_VALUE).
   *
   * @returns {Array|null} - Edge line [startPoint, endPoint] or null if not found.
   */
  findEdgeLineForPolygonLine(polygonLine, vertices, polygonOrientation) {
    let edgeLine = null;
    if (!polygonLine.hasOwnProperty('rx1') && polygonLine.hasOwnProperty('ry1')) {
      logger.error('Polygon line does not contain rx1, ry1 props:' + polygonLine);
      return edgeLine;
    }
    if (vertices.length < 3) {
      logger.error('There should be at least 3 vertices');
      return edgeLine;
    }

    const p2 = [polygonLine.rx1, polygonLine.ry1];
    // Find the index of p2 in the vertices array
    const index = vertices.findIndex((vertex) => vertex[0] === p2[0] && vertex[1] === p2[1]);
    // Determine the adjacent points (p1 and p3) of p2 in the vertices array
    const p1 = index !== 0 ? vertices[index - 1] : vertices[vertices.length - 1];
    const p3 = vertices[(index + 1) % vertices.length];
    try {
      const bisector = this.adjustBisectorDirection(p1, p2, p3, polygonOrientation);
      const endPoint = this.findIntersectionWithBoundary(p2, bisector);
      if (endPoint) {
        edgeLine = [p2, endPoint];
      }
    } catch (error) {
      logger.error('Error occurred while calculating bisector:', error);
    }

    return edgeLine;
  }

  /**
   * Determines if two line segments intersect.
   *
   * @param {Array} line1 - First line segment defined by two points [[x1, y1], [x2, y2]].
   * @param {Array} line2 - Second line segment defined by two points [[x3, y3], [x4, y4]].
   *
   * @returns {boolean} - True if the line segments intersect, false otherwise.
   */
  doLinesIntersect(line1, line2) {
    if (line1.length !== 2 || line2.length !== 2) {
      throw new TypeError('Could not perform intersection because one of the points!');
    }

    const [x1, y1] = line1[0];
    const [x2, y2] = line1[1];
    const [x3, y3] = line2[0];
    const [x4, y4] = line2[1];

    // Calculate determinant to determine if the lines are parallel
    const det = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4);
    if (det === 0) {
      // If determinant is zero, lines are parallel and do not intersect
      return false;
    }

    // Calculate parameters t and u to determine intersection point
    const t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / det;
    const u = -((x1 - x2) * (y1 - y3) - (y1 - y2) * (x1 - x3)) / det;

    // Return true if the intersection point lies within both line segments
    return t >= 0 && t <= 1 && u >= 0 && u <= 1;
  }

  /**
   * Determines if point is inside polygon.
   *
   * @param {Array} point Point [x, y].
   * @param {Array} polygon - List of points [[x1, y1], [x2, y2]].
   *
   * @returns {boolean} - True if the point is inside polygon, false otherwise.
   */
  isPointInsidePolygon(point, polygon) {
    const x = point[0];
    const y = point[1];
    let inside = false;

    for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
      const xi = polygon[i][0];
      const yi = polygon[i][1];
      const xj = polygon[j][0];
      const yj = polygon[j][1];

      const intersect = yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi;
      if (intersect) inside = !inside;
    }

    return inside;
  }

  /**
   * Finds the intersection point of two line segments.
   *
   * @param {Array} line1 - First line segment defined by two points [[x1, y1], [x2, y2]].
   * @param {Array} line2 - Second line segment defined by two points [[x3, y3], [x4, y4]].
   *
   * @returns {Array|null} - Intersection point [x, y] or null if no intersection.
   */
  findIntersectionPoint(line1, line2) {
    if (!this.doLinesIntersect(line1, line2)) {
      return null;
    }
    const [x1, y1] = line1[0];
    const [x2, y2] = line1[1];
    const [x3, y3] = line2[0];
    const [x4, y4] = line2[1];
    const det = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4);
    const t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / det;
    const u = -((x1 - x2) * (y1 - y3) - (y1 - y2) * (x1 - x3)) / det;

    // Check if the intersection point lies within the line segments
    if (t >= 0 && t <= 1 && u >= 0 && u <= 1) {
      // Intersection point lies within the line segments
      const intersectionX = x1 + t * (x2 - x1);
      const intersectionY = y1 + t * (y2 - y1);
      return [intersectionX, intersectionY];
    } else {
      // Intersection point lies outside the line segments
      return null;
    }
  }

  /**
   * Identifies the outer polygon line intersecting with the given edge line.
   *
   * @param {Array} edgeLine - Edge line defined by two points [[x1, y1], [x2, y2]].
   * @param {Object} outerPolygon - Object containing outer polygon lines with points.
   *
   * @returns {string|null} - Name of the intersecting line or null if no intersection found.
   */
  identifyCrossingOuterPolygonLine(edgeLine, outerPolygon) {
    for (const [lineName, lineData] of Object.entries(outerPolygon)) {
      const linePoints = lineData.points;
      for (let i = 0; i < linePoints.length; i++) {
        // Create line segment from two consecutive points of the outer polygon line
        const segment = [linePoints[i], linePoints[(i + 1) % linePoints.length]];
        if (this.doLinesIntersect(edgeLine, segment)) {
          return lineName;
        }
      }
    }
    return null; // No intersection found
  }

  /**
   * Calculates edge lines for each counting line based on vertices, polygon orientation, and image shape.
   *
   * @param {Array} countingLines - Array of counting lines.
   * @param {Array} vertices - Array of vertices defining the polygon.
   * @param {number} polygonOrientation - Orientation of the polygon (CLOCKWISE_VALUE or COUNTER_CLOCKWISE_VALUE).
   * @param {Array} imgShape - Shape of the image [width, height].
   *
   * @returns {Object} - Object containing edge line pairs for each counting line.
   */
  calculateEdgeLinesForCountingLines(countingLines, vertices, polygonOrientation, imgShape) {
    const [imgWidth, imgHeight] = imgShape;
    const edgeLinesPairsPerCLine = {};
    let pair = [];
    let firstLineData = null;
    countingLines.forEach((countingLine, index) => {
      const edgeLine = this.findEdgeLineForPolygonLine(countingLine, vertices, polygonOrientation);
      if (edgeLine) {
        const edgeLineAbsCoords = [
          [edgeLine[0][0] * imgWidth, edgeLine[0][1] * imgHeight],
          [edgeLine[1][0] * imgWidth, edgeLine[1][1] * imgHeight],
        ];
        const outerPolygonLine = this.identifyCrossingOuterPolygonLine(
          edgeLineAbsCoords,
          this.getOuterPolygon(imgWidth, imgHeight)
        );
        if (!outerPolygonLine) {
          logger.error(
            `Edge line for counting line
                         ${countingLine.name} is not crossing outer polygon! Skip this line!`
          );
          return;
        }
        const interSectionPoint = this.findIntersectionPoint(
          edgeLineAbsCoords,
          this.getOuterPolygon(imgWidth, imgHeight)[outerPolygonLine].points
        );
        if (null === firstLineData) {
          firstLineData = {
            edgeLine: edgeLine,
            outerPolygonLineCrossed: outerPolygonLine,
            intersectionPoint: interSectionPoint,
          };
        }

        pair.push({
          edgeLine: edgeLine,
          outerPolygonLineCrossed: outerPolygonLine,
          intersectionPoint: interSectionPoint,
        });
        if (pair.length === 2) {
          edgeLinesPairsPerCLine[countingLine.name] = pair.slice();
          pair.splice(0, pair.length);
          pair.push({
            edgeLine: edgeLine,
            outerPolygonLineCrossed: outerPolygonLine,
            intersectionPoint: interSectionPoint,
          });
          if (index === countingLines.length - 1) {
            pair.push(firstLineData);
            edgeLinesPairsPerCLine[countingLines[0].name] = pair.slice();
          }
        }
      }
    });

    return edgeLinesPairsPerCLine;
  }

  /**
   * Generates a closed polygon from two edge lines and neighbor points from imaginary outer polygon.
   *
   * @param {Object} line1 - First intersecting line object containing intersection point and edge line points.
   * @param {Object} line2 - Second intersecting line object containing intersection point and edge line points.
   * @param {Array} neighborPoints - Array of neighbor points.
   *
   * @returns {Array} - Closed polygon formed by the intersecting lines and neighbor points.
   */
  generateClosedPolygon(line1, line2, neighborPoints) {
    // Extract intersection points and lines
    const intersectionPoint1 = line1.intersectionPoint;
    const intersectionPoint2 = line2.intersectionPoint;
    const line1Points = line1.edgeLine;
    const line2Points = line2.edgeLine;

    // Determine which neighbor points are nearest to the intersection points
    const nearestNeighborPoint1 = neighborPoints.reduce((nearest, current) =>
      Math.abs(current[0] - intersectionPoint1[0]) + Math.abs(current[1] - intersectionPoint1[1]) <
      Math.abs(nearest[0] - intersectionPoint1[0]) + Math.abs(nearest[1] - intersectionPoint1[1])
        ? current
        : nearest
    );
    const nearestNeighborPoint2 = neighborPoints.reduce((nearest, current) =>
      Math.abs(current[0] - intersectionPoint2[0]) + Math.abs(current[1] - intersectionPoint2[1]) <
      Math.abs(nearest[0] - intersectionPoint2[0]) + Math.abs(nearest[1] - intersectionPoint2[1])
        ? current
        : nearest
    );

    // Determine the remaining two points based on their order in the lines
    const nonIntersectionPoint1 = line1Points.find((point) => point !== intersectionPoint1);
    const nonIntersectionPoint2 = line2Points.find((point) => point !== intersectionPoint2);

    // Construct the polygon points in the correct order
    return [
      [intersectionPoint1[0], intersectionPoint1[1]],
      [nearestNeighborPoint1[0], nearestNeighborPoint1[1]],
      [nearestNeighborPoint2[0], nearestNeighborPoint2[1]],
      [intersectionPoint2[0], intersectionPoint2[1]],
      nonIntersectionPoint2,
      nonIntersectionPoint1,
    ];
  }

  /**
   * Creates a polygon from edge lines and outer polygon line.
   *
   * @param {Object} edgeLine1 - First edge line object containing outer polygon line and edge line data.
   * @param {Object} edgeLine2 - Second edge line object containing outer polygon line and edge line data.
   * @param {Object} outerPolygon - Outer polygon object containing lines and points.
   * @param {Array} polygonCentroid - Centroid of the original polygon [x, y].
   *
   * @returns {Object} - Polygon object formed by the edge lines and outer polygon lines.
   */
  createPolygonOfEdgeLinesAndOuterPolygon(edgeLine1, edgeLine2, outerPolygon, polygonCentroid) {
    // Extract data from edge lines
    if (
      !edgeLine1.hasOwnProperty('outerPolygonLine') ||
      !edgeLine2.hasOwnProperty('outerPolygonLine') ||
      !edgeLine1.hasOwnProperty('edgeLine') ||
      !edgeLine2.hasOwnProperty('edgeLine')
    ) {
      throw TypeError('Invalid edgeLineData provided!');
    }

    const outerPolygonLine1 = edgeLine1.outerPolygonLine;
    const outerPolygonLine2 = edgeLine2.outerPolygonLine;
    // Check if both edge lines intersect with the same outer polygon line
    if (outerPolygonLine1 === outerPolygonLine2) {
      logger.log(
        `Both edge lines intersect with the same line from the outer polygon (${outerPolygonLine1}).`
      );
      return [
        edgeLine1['edgeLine'][0],
        edgeLine1['edgeLine'][1],
        edgeLine2['edgeLine'][1],
        edgeLine2['edgeLine'][0],
      ];
    }

    // Case where edge lines intersect with different outer polygon lines
    if (outerPolygon[outerPolygonLine2].neighbors.includes(outerPolygonLine1)) {
      const vertex = outerPolygon[outerPolygonLine1].vertices[outerPolygonLine2];
      logger.log(
        `Edge lines intersect with two different lines from the outer polygon (${outerPolygonLine1}, ${outerPolygonLine2}), which are neighbors.`
      );

      return [
        edgeLine1['edgeLine'][0],
        edgeLine1['edgeLine'][1],
        vertex,
        edgeLine2['edgeLine'][1],
        edgeLine2['edgeLine'][0],
      ];
    }

    // Case where edge lines intersect with two non-neighboring outer polygon lines
    const [neighbor1Name, neighbor2Name] = outerPolygon[outerPolygonLine1].neighbors;
    const neighbor1 = outerPolygon[neighbor1Name];
    const neighbor2 = outerPolygon[neighbor2Name];

    logger.log(
      `Edge lines intersect with two different lines from the outer polygon (${outerPolygonLine1}, ${outerPolygonLine2}), which are not neighbors.`
    );

    // Generate closed polygons for both cases
    const polygon1 = this.generateClosedPolygon(edgeLine1, edgeLine2, neighbor1.points);
    const polygon2 = this.generateClosedPolygon(edgeLine1, edgeLine2, neighbor2.points);

    // Check if original_polygon_centroid lies inside either polygon
    const polygon1ContainsCentroid = this.isPointInsidePolygon(polygonCentroid, polygon1);
    const polygon2ContainsCentroid = this.isPointInsidePolygon(polygonCentroid, polygon2);

    if (polygon1ContainsCentroid && polygon2ContainsCentroid) {
      logger.error('Both polygons contain the centroid of the counting lines polygon.');
      throw new Error('Both polygons contain the centroid of the counting lines polygon.');
    } else if (!polygon1ContainsCentroid && !polygon2ContainsCentroid) {
      logger.error('Neither polygon contains the centroid of the counting lines polygon.');
      throw new Error('Neither polygon contains the centroid of the counting lines polygon.');
    }

    return polygon1ContainsCentroid ? polygon1 : polygon2;
  }

  /**
   * Processes and scales the edge line data based on the image shape.
   *
   * @param {Object} edgeLineData - Object containing edge line data.
   * @param {Array} imgShape - Shape of the image [width, height].
   *
   * @returns {Object} - Scaled and transformed edge line data.
   */
  processAndScaleEdgeLine(edgeLineData, imgShape) {
    const { outerPolygonLineCrossed, intersectionPoint, edgeLine } = edgeLineData;
    const [imgWidth, imgHeight] = imgShape;

    // Check if the edge line data contains the required keys
    const requiredKeys = ['outerPolygonLineCrossed', 'intersectionPoint', 'edgeLine'];
    const hasRequiredKeys = requiredKeys.every((key) => Object.keys(edgeLineData).includes(key));

    if (!hasRequiredKeys) {
      throw new Error('Edge line data is missing required keys.');
    }

    // Scale the coordinates based on the image dimensions
    const scaledEdgeLine = edgeLine.map(([x, y]) => [x * imgWidth, y * imgHeight]);
    const scaledIntersectionPoint = [intersectionPoint[0], intersectionPoint[1]];

    return {
      outerPolygonLine: outerPolygonLineCrossed,
      intersectionPoint: scaledIntersectionPoint,
      edgeLine: scaledEdgeLine,
    };
  }

  /**
   * PostProcess counting areas to match the exact format from the track_counting module.
   *
   * @param {Object} countingAreas - Object containing data for every counting line from original polygon (per line name).
   * @param {Array} imgShape - Shape of the image [width, height].
   *
   * @returns {Array} - Transformed counting areas in array.
   */
  postProcessCountingAreas(countingAreas, imgShape) {
    const [imgWidth, imgHeight] = imgShape;
    const result = [];

    Object.keys(countingAreas).forEach((countingLineName) => {
      if (countingAreas.hasOwnProperty(countingLineName)) {
        let points = [];
        countingAreas[countingLineName].forEach((point) => {
          points.push({
            x: point[0],
            y: point[1],
            rx: point[0] / imgWidth,
            ry: point[1] / imgHeight,
          });
        });

        result.push({
          name: countingLineName,
          points: points,
        });
      }
    });

    return result;
  }

  /**
   * Calculates counting areas based on counting lines and image dimensions.
   *
   * @param {Array} countingLines - Array of counting lines.
   * @param {number} imgWidth - Width of the image.
   * @param {number} imgHeight - Height of the image.
   *
   * @returns {Object} - Object containing counting areas.
   */
  calculateCountingAreas(countingLines, imgWidth, imgHeight) {
    const countingAreas = {};
    const imgShape = [imgWidth, imgHeight];

    if (countingLines.length === 0) {
      return countingAreas;
    }

    try {
      // Generate the polygon representing the counting lines
      const countingLinesPolygon = this.getPolygonFromCountingLines(countingLines, [
        imgWidth,
        imgHeight,
      ]);
      // Calculate the vertices of the counting lines
      const vertices = countingLines.map((line) => [line.rx, line.ry]);
      // Calculate the orientation of the counting lines polygon
      const polygonOrientation = this.determinePolygonOrientation(vertices);

      // Calculate edge lines for each counting line
      const edgeLinesPairsPerCLine = this.calculateEdgeLinesForCountingLines(
        countingLines,
        vertices,
        polygonOrientation,
        imgShape
      );
      // Generate counting areas based on edge lines
      Object.keys(edgeLinesPairsPerCLine).forEach((cLineName) => {
        const edgeLinesPair = edgeLinesPairsPerCLine[cLineName];
        const edgeLine1 = edgeLinesPair[0];
        const edgeLine2 = edgeLinesPair[1];
        const absEdgeLine1 = this.processAndScaleEdgeLine(edgeLine1, imgShape);
        const absEdgeLine2 = this.processAndScaleEdgeLine(edgeLine2, imgShape);
        countingAreas[cLineName] = this.createPolygonOfEdgeLinesAndOuterPolygon(
          absEdgeLine1,
          absEdgeLine2,
          this.getOuterPolygon(imgWidth, imgHeight),
          countingLinesPolygon.centroid()
        );
      });
    } catch (error) {
      logger.error('An error occurred while trying to calculate counting areas:', error);
    }

    return {
      areas: this.postProcessCountingAreas(countingAreas, imgShape),
    };
  }
}
