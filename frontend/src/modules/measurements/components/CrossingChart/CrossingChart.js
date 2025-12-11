//@flow
import React, {createRef, Fragment, PureComponent} from 'react';
import { T } from 'lib/lioness';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';
import * as util from './util';
import Edge from './Edge';
import Connection from './Connection';
import Tooltip from './Tooltip';
import { COLORS, DIRECTIONS } from 'lib/constants';
import type {
  Direction,
  EdgeData,
  EdgeTraffic,
  PedestrianStationDataPoint,
} from 'modules/measurements/typedefs';
import { Button, Header, Icon, Modal, Segment, Table } from 'semantic-ui-react';

type Props = {
  size: number,
  edgesData: EdgeData,
  directions: Direction[],
  directionNames: { [Direction]: string } | null,
  isLoadingMeasurementData?: boolean,
  crossingChartTitle: string,
  showIntermediateStationsData?: boolean,
  pedestrianStationsData?: PedestrianStationDataPoint[],
};

type State = {
  edgeData: EdgeTraffic,
  activeEdge?: Direction,
  activeCourse?: 'in' | 'out' | 'both',
  mouseX: number,
  mouseY: number,
  tooltipHidden: boolean,
  intermediateStationsActiveDirections: [Direction, Direction] | null,
};

class CrossingChart extends PureComponent<Props, State> {
  static defaultProps = { size: 300 };

  static RADIUS = 65;
  static EDGE_SCALE_FACTOR = 0.2;

  constructor(props: Props) {
    super(props);
    this.chartRef = createRef();
    this.state = {
      edgeOffsets: {},
      mouseX: 0,
      mouseY: 0,
      tooltipHidden: false,
    };
  }

  getScaleFactor = (edgeAmount: number) => {
    switch (edgeAmount) {
      case 2:
        return 0.5;
      case 3:
        return 0.8;
      case 4:
        return 0.8;
      case 5:
        return 0.8;
      case 6:
        return 0.7;
      case 7:
        return 0.5;
      case 8:
        return 0.3;
      default:
        return 1;
    }
  };

  calculateEdgeOffsets = () => {
    const { edgesData, isLoadingMeasurementData } = this.props;
    if (!isLoadingMeasurementData) {
      const edges = Object.keys(edgesData || {});
      const scale = this.getScaleFactor(
        edges.filter(
          (origin) => Object.values(edgesData[origin]).reduce((total, dest) => total + dest, 0) > 0
        ).length
      );
      const gap = 1 / (edges.length || 1);
      const edgeOffsets = util.getEdgeOffsets(edgesData, scale, gap);
      this.setState({ edgeOffsets: edgeOffsets });
    }
  };

  componentDidMount() {
    this.calculateEdgeOffsets();
  }

  componentDidUpdate(prevProps: Props, prevState: State) {
    if (prevProps.isLoadingMeasurementData && !this.props.isLoadingMeasurementData) {
      this.calculateEdgeOffsets();
    }

    if (this.state.activeEdge !== prevState.activeEdge) {
      this.setState({ tooltipHidden: false });
    }
  }

  setMouseCoordinates = (event) => {
    const chartRect = this.chartRef.current?.getBoundingClientRect();
    if (chartRect) {
      this.setState({
        mouseX: event.clientX - chartRect.left,
        mouseY: event.clientY - chartRect.top,
      });
    }
  };


  getTooltipOffset = (edge: Direction) => {
    switch (edge) {
      case 'N':
        return [30, -15];
      case 'S':
        return [30, -200];
      case 'NE':
      case 'E':
      case 'SE':
        return [-15, -15];

      case 'SW':
      case 'W':
      case 'NW':
        return [-230, -15];
      default:
        return [0, 0];
    }
  };
  setActiveEdge = (activeEdge?: Direction, course: 'in' | 'out' | 'both' = 'both') =>
    this.setState({ activeEdge, activeCourse: course });

  getEdgeActiveState = (from: Direction, to: Direction): 'active' | 'inactive' | 'normal' => {
    const { activeEdge, activeCourse } = this.state;
    return (activeCourse === 'both' && activeEdge === from) ||
      activeEdge === to ||
      (activeCourse === 'out' && activeEdge === from) ||
      (activeCourse === 'in' && activeEdge === to)
      ? 'active'
      : activeEdge
        ? 'inactive'
        : 'normal';
  };

  getConnectionCoordinates = (
    edgeOffsets: EdgeTraffic,
    radius: number,
    angleFrom: number,
    angleTo: number,
    from: Direction,
    to: Direction
  ) => [
    util.getXYWithXOffset(
      angleFrom,
      radius,
      edgeOffsets[from].out[to].offset + edgeOffsets[from].out[to].width / 2
    ),
    util.getXYWithXOffset(
      angleTo,
      radius,
      -(edgeOffsets[to].in[from].offset + edgeOffsets[to].in[from].width / 2)
    ),
  ];

  getAngleOffset = (
    edgeOffsets: EdgeTraffic,
    direction: Direction,
    directions: Direction[]
  ): number => {
    const totalWidthTo = edgeOffsets[direction]
      ? Object.keys(edgeOffsets[direction].in).reduce(
          (acc, from) => acc + edgeOffsets[direction].in[from].width,
          0
        )
      : 0;
    const totalWidthFrom = edgeOffsets[direction]
      ? Object.keys(edgeOffsets[direction].out).reduce(
          (acc, to) => acc + edgeOffsets[direction].out[to].width,
          0
        )
      : 0;
    const idx = DIRECTIONS.indexOf(direction);
    const nextDirectionExists = directions.indexOf(util.getOverflowed(DIRECTIONS, idx + 1)) >= 0;
    const prevDirectionExists = directions.indexOf(util.getOverflowed(DIRECTIONS, idx - 1)) >= 0;
    if (totalWidthTo > 30 && nextDirectionExists && !prevDirectionExists) {
      return -(Math.ceil((totalWidthTo - 30) / 10) * 15);
    }
    if (totalWidthFrom > 30 && !nextDirectionExists && prevDirectionExists) {
      return (Math.ceil(totalWidthTo - 30) / 10) * 15;
    }
    return 0;
  };

  hideTooltip = () => this.setState({ tooltipHidden: true });

  hideInterMediateStationsModal = () =>
    this.setState({ intermediateStationsActiveDirections: null });
  showInterMediateStationsModal = (from: Direction, to: Direction) =>
    this.setState({ intermediateStationsActiveDirections: [from, to] });

  renderInterMediateStationsData = () => {
    if (!this.state.intermediateStationsActiveDirections) return;
    let [fromEdge, toEdge] = this.state.intermediateStationsActiveDirections;

    const getData = (from: Direction, to: Direction) => {
      const directions = [
        from,
        ...this.props.directions.filter(
          (d) => !this.state.intermediateStationsActiveDirections.includes(d)
        ),
      ];

      const counts = {};
      directions.forEach(
        (d, index) => (counts[d] = index ? 0 : this.state.edgeOffsets[from].out[to].amount)
      );

      const movementsWithIntermediateStations: PedestrianStationDataPoint[] =
        this.props.pedestrianStationsData.filter(
          (item) => item.origin === from && item.destination === to
        );

      if (movementsWithIntermediateStations.length) {
        movementsWithIntermediateStations.forEach((item) => {
          const fromDirection = item.pedestrianStations[item.pedestrianStations.length - 1];
          counts[fromDirection] += 1;
          counts[from] -= 1;
        });
      }

      return (
        <>
          <Header>
            <T>Paths taken when moving from </T>
            {from}
            &nbsp;<T>to</T>&nbsp;
            {to}
          </Header>
          <Table>
            <Table.Header>
              <Table.Row>
                <Table.HeaderCell width={1}>
                  <strong>
                    <T>Direction</T>
                  </strong>
                </Table.HeaderCell>
                {directions.map((direction, index) => (
                  <Table.HeaderCell key={index} width={cellWidth} style={{ fontWeight: 500 }}>
                    {direction}
                    {index === 0 && (
                      <>
                        &nbsp;(<T>Direct</T>)
                      </>
                    )}
                  </Table.HeaderCell>
                ))}
              </Table.Row>
              <Table.Row>
                <Table.HeaderCell>
                  <strong>
                    <T>Name</T>
                  </strong>
                </Table.HeaderCell>
                {directions.map((direction, index) => (
                  <Table.HeaderCell key={index} width={cellWidth} style={{ fontWeight: 500 }}>
                    {this.props.directionNames[direction]}
                    {index === 0 && (
                      <>
                        &nbsp;(<T>Direct</T>)
                      </>
                    )}
                  </Table.HeaderCell>
                ))}
              </Table.Row>
            </Table.Header>
            <Table.Body>
              <Table.Row>
                <Table.Cell width={1}></Table.Cell>
                {directions.map((direction, index) => (
                  <Table.Cell key={index} width={cellWidth}>
                    {counts[direction]}
                  </Table.Cell>
                ))}
              </Table.Row>
            </Table.Body>
          </Table>
        </>
      );
    };

    const cellWidth = 3;
    return (
      <Segment style={{ margin: 16 }}>
        {getData(fromEdge, toEdge)}
        {getData(toEdge, fromEdge)}
      </Segment>
    );
  };

  render() {
    const { edgeOffsets, activeEdge, activeCourse, mouseX, mouseY } = this.state;
    const { edgesData, isLoadingMeasurementData, directions, directionNames, crossingChartTitle } =
      this.props;

    const sum = edgesData && util.getEdgeDataSum(edgesData);

    if (!edgesData || isLoadingMeasurementData) {
      return <LoadingSpinner />;
    }

    if (!sum) {
      return (
        <div>
          <h3>
            <T>No measurement data available</T>
          </h3>
        </div>
      );
    }

    const offset = activeEdge ? this.getTooltipOffset(activeEdge) : [0, 0];

    const edgeAngles = directions.reduce((acc, direction) => {
      return {
        ...acc,
        [direction]:
          DIRECTIONS.indexOf(direction) * 45 +
          (['NW', 'SW', 'NE', 'SE'].includes(direction)
            ? this.getAngleOffset(edgeOffsets, direction, directions)
            : 0),
      };
    }, {});

    const connectionAngles = directions.reduce((acc, direction) => {
      return { ...acc, [direction]: util.connectionAngleFromEdgeAngle(edgeAngles[direction]) };
    }, {});
    const showIntermediateStationsData = this.props.showIntermediateStationsData;
    const intermediateStationsActiveDirections = this.state.intermediateStationsActiveDirections;

    return (
      <div onMouseMove={this.setMouseCoordinates}>
        <h3>{crossingChartTitle}</h3>
        {activeEdge && activeCourse === 'both' && !this.state.tooltipHidden && (
          <Tooltip
            edge={activeEdge}
            edgeData={edgeOffsets[activeEdge]}
            chartRef={this.chartRef}
            offset={[mouseX + 15, mouseY + 15]}
            onClose={this.hideTooltip}
          />
        )}
        {showIntermediateStationsData && (
          <Modal
            open={!!intermediateStationsActiveDirections}
            closeOnDocumentClick
            closeOnDimmerClick
            onClose={this.hideInterMediateStationsModal}
            size={'tiny'}
          >
            {this.renderInterMediateStationsData()}
            <Modal.Actions>
              <Button primary onClick={this.hideInterMediateStationsModal}>
                <Icon name="close" />
                <T>Close</T>
              </Button>
            </Modal.Actions>
          </Modal>
        )}
        <div
          ref={this.chartRef}
          onMouseMove={this.setMouseCoordinates}
          style={{
            display: 'block',
            position: 'relative',
            width: '100%',
            paddingBottom: '100%',
            verticalAlign: 'middle',
          }}
        >
          <svg
            width="100%"
            style={{ display: 'block', position: 'absolute', top: 0, left: 0 }}
            preserveAspectRatio="xMinYMin meet"
            viewBox="0 0 200 200"
            xmlns="http://www.w3.org/2000/svg"
          >
            <g>
              {DIRECTIONS.filter((d) => Object.keys(edgeOffsets).includes(d)).map(
                (fromEdge, index) => {
                  const directionName = directionNames[fromEdge] || fromEdge;
                  return (
                    <Fragment key={index}>
                      <Edge
                        direction={fromEdge}
                        directionName={directionName}
                        radius={CrossingChart.RADIUS}
                        angle={edgeAngles[fromEdge]}
                        edgeData={edgeOffsets}
                        incoming={util.getTotalIncoming(fromEdge, edgesData)}
                        outgoing={util.getTotalOutgoing(fromEdge, edgesData)}
                        onHover={(edge) => this.setActiveEdge(edge, 'both')}
                        isActive={this.state.activeEdge === fromEdge}
                      />
                      {DIRECTIONS.filter((d) =>
                        Object.keys(edgeOffsets[fromEdge].out).includes(d)
                      ).map((toEdge) => {
                        const arrowCoordinates = this.getConnectionCoordinates(
                          edgeOffsets,
                          CrossingChart.RADIUS,
                          connectionAngles[fromEdge],
                          connectionAngles[toEdge],
                          fromEdge,
                          toEdge
                        );
                        const activeState = this.getEdgeActiveState(fromEdge, toEdge);

                        return (
                          <Connection
                            key={`${fromEdge}-${toEdge}`}
                            activeState={activeState}
                            color={COLORS[index]}
                            from={arrowCoordinates[0]}
                            to={arrowCoordinates[1]}
                            fromDirection={fromEdge}
                            toDirection={toEdge}
                            angleFrom={connectionAngles[fromEdge]}
                            angleTo={connectionAngles[toEdge]}
                            translateFunction={util.translateCoordinates([100, 100])}
                            width={edgeOffsets[fromEdge].out[toEdge].width}
                            onHover={(edge?: Direction) => this.setActiveEdge(edge, 'in')}
                            onClick={() => this.showInterMediateStationsModal(fromEdge, toEdge)}
                          />
                        );
                      })}
                    </Fragment>
                  );
                }
              )}
            </g>
          </svg>
        </div>
      </div>
    );
  }
}

export default CrossingChart;
