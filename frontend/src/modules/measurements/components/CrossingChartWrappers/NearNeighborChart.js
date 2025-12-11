import { useEffect, useMemo, useState } from 'react';
import type { ArgosMeasurement, Direction } from 'modules/measurements/typedefs';
import { CountingSummary, PedestrianStationDataPoint } from 'modules/measurements/typedefs';
import {
  ChartPlatforms,
  SpaciousSide,
} from 'modules/measurements/components/CrossingChartV2/typedefs';
import CrossingChartV2 from 'modules/measurements/components/CrossingChartV2';
import { useTranslators } from 'lib/lioness';
import {
  areDirectionsOpposite,
  DEFAULT_RADIUS,
  getDirectionsInCountingSummary,
} from 'modules/measurements/components/CrossingChartV2/utils';
import { DIRECTIONS } from 'lib/constants';

type Props = {
  measurement: ArgosMeasurement,
  spaciousSide: SpaciousSide,
  edgesData: CountingSummary,
  pedestrianStationsData: PedestrianStationDataPoint[],
};

const NearNeighborChart = (props: Props) => {
  const { measurement, spaciousSide, edgesData, pedestrianStationsData } = props;
  const { t } = useTranslators();
  const [chartPlatforms: ChartPlatforms, setChartPlatforms] = useState({});

  const directionToNames: { [key: Direction]: string } = useMemo(
    () => measurement.directionNamesPedestriansCls,
    [measurement.directionNamesPedestriansCls]
  );
  const directionToNameEntries: [Direction, string][] = useMemo(
    () => _.entries(directionToNames),
    [directionToNames]
  );

  const mergedCounts = useMemo(() => {
    if (_.isEmpty(edgesData)) return {};
    const directionsInEdges: Direction[] = getDirectionsInCountingSummary(edgesData);
    if (!_.isEqual(directionsInEdges.sort(), measurement.directionsPedestriansCls.sort()))
      return {};
    if (!pedestrianStationsData.length) return edgesData;

    const merged = _.cloneDeep(edgesData);
    pedestrianStationsData.forEach((item) => {
      let origin = item.origin;
      item.pedestrianStations.forEach((destination) => {
        merged[origin][destination] += 1;
        merged[item.origin][item.destination] -= 1;
        origin = destination;
      });
      merged[origin][item.destination] += 1;
    });

    return merged;
  }, [edgesData, measurement.directionsPedestriansCls, pedestrianStationsData]);

  useEffect(() => {
    if (
      !measurement.dataSets?.length ||
      !mergedCounts ||
      _.isEmpty(mergedCounts) ||
      !_.isEmpty(chartPlatforms)
    )
      return;

    // Initialize platform data
    const platforms: ChartPlatforms = new ChartPlatforms(directionToNameEntries);

    // Add neighbor details if available
    if (!_.isEmpty(measurement.pedestriansPolygonsNeighborMap)) {
      directionToNameEntries.forEach(([direction]) => {
        const neighbors = measurement.pedestriansPolygonsNeighborMap[direction];
        if (neighbors?.length) {
          platforms.platforms[direction].neighbors = neighbors;
        }
      });
    }

    // Set initial counts
    const directionsInCounts: Direction[] = getDirectionsInCountingSummary(edgesData);
    if (
      !mergedCounts ||
      !_.isEqual(directionsInCounts.sort(), measurement.directionsPedestriansCls.sort())
    ) {
      return;
    }

    // lodash.set would also work here, but it is almost 3x more expensive.
    // Even though in < 10 ms range it doesn't matter, want to keep things superfast!
    _.entries(mergedCounts).forEach(([originDirection: Direction, counts]) => {
      _.entries(counts).forEach(([destinationDirection: Direction, count]) => {
        const origin = platforms.platforms[originDirection];
        const destination = platforms.platforms[destinationDirection];

        const isNeighbor = origin.neighbors.includes(destinationDirection);
        if (!isNeighbor) return;

        origin.movement.totalOut += count;

        const directionsAreOpposite = areDirectionsOpposite(originDirection, destinationDirection);
        const isLeftNeighbor = origin.neighbors[0] === destinationDirection;
        let outFromFront = directionsAreOpposite;

        if (!directionsAreOpposite) {
          const originDirectionIndex = DIRECTIONS.indexOf(origin.direction);
          const destinationDirectionIndex = DIRECTIONS.indexOf(destination.direction);
          const diff =
            (destinationDirectionIndex - originDirectionIndex + DIRECTIONS.length) %
            DIRECTIONS.length;

          if ((isLeftNeighbor && diff < 4) || (!isLeftNeighbor && diff > 4)) {
            outFromFront = true;
          }
        }

        if (outFromFront) {
          origin.movement.totalOutInFront += count;
          origin.rawMovementData.frontOut[destinationDirection] = count;

          destination.movement.totalIn += count;
          destination.rawMovementData.frontIn[originDirection] = count;
        } else if (isLeftNeighbor) {
          origin.rawMovementData.leftOut = count;
          destination.movement.totalIn += count;
        } else {
          origin.rawMovementData.rightOut = count;
          destination.movement.totalIn += count;
        }
      });
    });

    setChartPlatforms(platforms);
  }, [
    chartPlatforms,
    directionToNameEntries,
    measurement.dataSets?.length,
    measurement.directionsPedestriansCls,
    measurement.pedestriansPolygonsNeighborMap,
    mergedCounts,
  ]);

  return (
    <>
      <div style={{ width: '100%' }}>
        {!_.isEmpty(chartPlatforms) && (
          <CrossingChartV2
            initialPlatforms={chartPlatforms}
            crossingChartTitle={t('Pedestrian Crossing Chart')}
            platformType={'box'}
            spaciousSide={spaciousSide}
            radius={DEFAULT_RADIUS}
          />
        )}
      </div>
    </>
  );
};

export default NearNeighborChart;
