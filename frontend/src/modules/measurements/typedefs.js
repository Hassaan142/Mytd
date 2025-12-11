//@flow
import type { Coordinates } from 'modules/map/typedefs';
import type { Address, Organization, User } from 'modules/auth/typedefs';
import analysisTypes from './analysisTypes';

export type WeekdayShort = 'MON' | 'TUE' | 'WED' | 'THU' | 'FRI' | 'SAT' | 'SUN';
export type Direction = 'N' | 'NE' | 'E' | 'SE' | 'S' | 'SW' | 'W' | 'NW';

export type VehicleClass =
  | 'BICYCLE'
  | 'BUS'
  | 'CAR'
  | 'CAR_W_TRAILER'
  | 'MOTORBIKE'
  | 'SEMI_TRAILER_TRUCK'
  | 'TRANSPORTER_W_WINDOW'
  | 'TRANSPORTER_WO_WINDOW'
  | 'TRUCK'
  | 'TRUCK_W_TRAILER'
  | 'PEDESTRIAN';

export type VehicleGroup = 'VEHICLE_GROUP_1' | 'VEHICLE_GROUP_2' | 'VEHICLE_GROUP_3';

export type PortLine = {
  name: string,
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  absoluteCoordinates: {
    x1: number,
    y1: number,
    x2: number,
    y2: number,
  },
  description: string,
  distance: number,
  disabled: boolean,
  directionName?: string,
};

export type Polygon = {
  name: string,
  type: string,
  portLines: PortLine[],
  port_lines: PortLine[],
  points?: Object,
  canvasObject?: Object,
};

export type Distance = {
  distance: number,
  fromPortLine: string,
  toPortLine: string,
  line: {
    x1: number,
    y1: number,
    x2: number,
    y2: number,
  },
};

export type ReportParameters = {
  configStartDate: Date,
  configStartTime: string,
  configEndDate: Date,
  configEndTime: string,
  configTimeInterval: string,
  configVehicleClasses: VehicleClass[],
  weekdays: WeekdayShort[],
  authorInstitution: string,
  authorEmail: string,
  authorCity: string,
  authorPostalCode: string,
  authorCountry: string,
  authorStreet: string,
  authorPhone: string,
  authorLogoKey?: string,
};

export type ReportParametersRequest = {
  configStartDate: string,
  configEndDate: string,
  configStartTime: string,
  configEndTime: string,
  configWeekdays: WeekdayShort[],
  configVehicleClasses: VehicleClass[],
  authorInstitution: string,
  authorEmail: string,
  authorCity: string,
  authorPostalCode: string,
  authorCountry: string,
  authorStreet: string,
  authorPhone: string,
  authorLogoKey?: string,
};

export type MeasuringSite = {
  id: number,
  url: string,
  name: string,
  address: Address,
  coordinates: Coordinates,
  creator: string,
  owner: string,
  amountMeasurements?: number,
  measurements?: string[],
  instrumentTypes?: string[],
};

export type Snapshot = {
  url: string,
  width: number,
  height: number,
};

export type EmptySnapshot = {
  url: null,
  width: null,
  height: null,
};

export type PaginationState = {
  current: number,
  last: number,
};

export type ArgosMeasurementUploadConfigurationParsed = {
  lines: PortLine[],
  distances: *,
  measurementType: 'traffic' | 'speed',
  fps: number,
  polygonMode: boolean,
  trackingVersion: string,
  pitchAngle: number,
  pdPolygons: *,
  country: string,
};

export type ArgosMeasurementUpload = {
  zipPassword: string,
  configurationParsed: ArgosMeasurementUploadConfigurationParsed,
};

export type EdgeTrafficPath = {
  [Direction]: { offset: number, width: number, amount: number },
};

export type EdgeTraffic = {
  [Direction]: {
    in: EdgeTrafficPath,
    out: EdgeTrafficPath,
  },
};

export type Point = [number, number];

export type MeasurementDataGetFilters = {
  vehicleClasses?: VehicleClass[],
  freq?: number,
  start?: string,
  end?: string,
};

export type RMSConnectInfoType = {
  teltonikaRmsConnectUrl: string,
  teltonikaRmsPassword: string,
  teltonikaRmsConnectExpiry: string,
};

export type MeasuringInstrumentArgosStatus = {
  wifiSsid: string,
  wifiPassword: string,
  externalWifiSsid: string,
  externalWifiIpAddress: string,
  systemVersion?: string,
  jetsonVersion?: string,
  jetpackVersion?: string,
  defaultGuiAdminUsername: string,
  defaultGuiAdminPassword: string,
  systemUserPassword: string,
  operationMode: string,
  hasTeltonikaRmsSupport: boolean,
  teltonika?: RMSConnectInfoType,
};

export type MeasuringInstrument = {
  id: number,
  url: string,
  instrumentType: string,
  serial: string,
  owner: Organization,
  status: MeasuringInstrumentArgosStatus,
  nConfigurations: number,
  configurations: string,
  nPatches: number,
  flatRateExpirationDate: Date,
  flatRateStartDate: Date,
  flatRateEndDate: Date,
  postpaidEnabled: boolean,
  postpaidCurrency: string,
  postpaidRatePerHour: number,
  version: number,
};

export type MeasuringInstrumentArgosConfig = {
  id: number,
  url: string,
  measuringInstrument: MeasuringInstrument,
  guiUsername: string,
  guiPassword: string,
  guiAdminUsername: string,
  guiAdminPassword: string,
  guiCustomerName: string,
  guiCustomerDescription: string,
  distanceMeasurement: boolean,
  debugMode?: boolean,
  recordVideo?: boolean,
  videoQuality: string,
  batteryType?: number,
  batteryTaHours?: number,
  batteryStandbyHours?: number,
  batteryCount?: number,
  file: string,
  creator: User,
  createdAt: string,
};

export type MeasuringInstrumentConfig = MeasuringInstrumentArgosConfig;

export type ArgosRelease = {
  id: number,
  version: string,
  dependencies: string,
};

export type Patch = {
  url: string,
  id: number,
  level: number,
  instrumentType: string,
  uuid: string,
  version_expr: string,
  description: string,
  createdAt: string,
  updatedAt: string,
  file: string,
  numInstrumentsAllocated: number,
  numInstrumentsApplied: number,
};

export type Update = {
  url: string,
  id: number,
  version: string,
  instrumentType: string,
  uuid: string,
  version_expr: string,
  description: string,
  createdAt: string,
  updatedAt: string,
  file: string,
};

export type MeasuringInstrumentPatch = {
  id: number,
  patch: Patch,
  createdAt: string,
  updatedAt: string,
  applied: boolean,
  oldSystemUserPassword: string,
  newSystemUserPassword: string,
};

export type MeasuringInstrumentUpdate = {
  id: number,
  update: Update,
  createdAt: string,
  updatedAt: string,
};

export type VType = 'v15' | 'v50' | 'v85' | 'vavg' | 'vmax' | 'vmin';

export type SpeedSet = {
  amount: number,
  v15: number,
  v50: number,
  v85: number,
  vavg: number,
  vmax: number,
  vmin: number,
};

export type PeakHour = {
  total: [number | null, number | null],
  datetime: string,
  edges: {
    [Direction]: {
      total: [number | null, number | null],
      [Direction]: [number | null, number | null],
    },
  },
};

export type EdgeData = {
  [from: Direction]: {
    [to: Direction]: SpeedSet & {
      BICYCLE?: number,
      BUS?: number,
      CAR?: number,
      CAR_W_TRAILER?: number,
      MOTORBIKE?: number,
      SEMI_TRAILER_TRUCK?: number,
      TRANSPORTER_W_WINDOW?: number,
      TRANSPORTER_WO_WINDOW?: number,
      TRUCK?: number,
      TRUCK_W_TRAILER?: number,
      PEDESTRIAN?: number,
    },
  },
};

export type SamplePayload = SpeedSet & {
  edges?: {
    [from: Direction]: {
      [to: Direction]: SpeedSet,
    },
  },
  BICYCLE?: SpeedSet,
  BUS?: SpeedSet,
  CAR?: SpeedSet,
  CAR_W_TRAILER?: SpeedSet,
  MOTORBIKE?: SpeedSet,
  SEMI_TRAILER_TRUCK?: SpeedSet,
  TRANSPORTER_W_WINDOW?: SpeedSet,
  TRANSPORTER_WO_WINDOW?: SpeedSet,
  TRUCK?: SpeedSet,
  TRUCK_W_TRAILER?: SpeedSet,
};

export type MeasurementDataFieldsForObjectClass = {
  samples: [string, SamplePayload | null][],
  edges: EdgeData,
  total: SpeedSet & {
    BICYCLE?: number,
    BUS?: number,
    CAR?: number,
    CAR_W_TRAILER?: number,
    MOTORBIKE?: number,
    SEMI_TRAILER_TRUCK?: number,
    TRANSPORTER_W_WINDOW?: number,
    TRANSPORTER_WO_WINDOW?: number,
    TRUCK?: number,
    TRUCK_W_TRAILER?: number,
    PEDESTRIAN?: number,
  },
  peakHours: {
    morning?: PeakHour,
    afternoon?: PeakHour,
    evening?: PeakHour,
  },
};

export type PedestrianStationDataPoint = {
  origin: Direction,
  destination: Direction,
  pedestrianStations: Direction[],
};

export type MeasurementDataSample = [string, { amount: number }];

export type Analysis = {
  // TODO: Cleanup
  name: string,
  location: string,
  snapshotImage: null,
  snapshotImageName: string,
  countingLines: [],
  polygons: [],
  type: analysisTypes.speed.name | analysisTypes.traffic.name,
  pedestrianCounting: boolean,
  vehiclesCounting: boolean,
  // startDatetime: string,
  // duration: number,
  // days: number,
  // minutes: number,
  // hours: number,
  // tracking: boolean,
  // recordVideo: boolean,
  // videoDownloadAt: null,
  // status: string,
  //createdAt
};

export type FileValidityData = {
  envelope: {
    time: Date,
    serial: string,
    endTime: Date,
    uiVersion: 'v1.1.0',
    detectorVersion: 'v0.30.0',
    trackingVersion: 'v0.0.3',
    countingVersion: 'v8.0.1',
  },
  instrument: MeasuringInstrument,
};

export type VerifiedFileEnvelopeResponse = {
  data: Array<FileValidityData>,
};

export type MeasurementTimeline = { start: Date, end: Date, overlaps: boolean };

export type ArgosAnalysisTrackDataPoint = {
  positionX: number,
  positionY: number,
  bboxWidth: number,
  bboxHeight: number,
  area: number,
  timestamp: string,
  frameNum: number,
  consecutiveInvisibleCount: number,
  confidence: number,
  predictedDistance: number,
  distance: number,
};

export type ArgosAnalysisTrackData = {
  points: ArgosAnalysisTrackDataPoint[],
  classId: number,
  averageScore: number,
};

export type ArgosAnalysisTrackObject = {
  eventSequence: number,
  trackId: number,
  startTimestamp: string,
  endTimestamp: string,
  vehicleClass: VehicleClass,
  trackData: ArgosAnalysisTrackData,
};

export type ArgosAnalysisTrackObjects = ArgosAnalysisTrackObject[];

export type CountingSummary = {
  [key: Direction]: { [key: Direction]: number },
};

export type MeasurementDataSet = {
  id: number,
  measuringInstrument: string,
  measuringInstrumentSerial: string,
  dataStart: string,
  dataEnd: string,
  dataIsSpeedMeasured: boolean,
  dataCount: number,
  dataIsStale: boolean,
  instrumentOperationMode: string,
};

export type ArgosMeasurementDataSet = MeasurementDataSet & {
  directions: Direction[],
  portLines: PortLine[],
  directionsPedestriansCls: Direction[],
  directionsValid: boolean,
  polygonMode: boolean,
  polygons: Polygon[],
  distances: Distance[],
  snapshot: Snapshot | EmptySnapshot,
  upload: ArgosMeasurementUpload,
  uuid: string,
  isStreamed: boolean,
  isEndless: boolean,
  canBeRecounted: boolean,
};

export type MeasurementData = {
  vehicles: MeasurementDataFieldsForObjectClass,
  pedestrians: MeasurementDataFieldsForObjectClass,
  bicycles: MeasurementDataFieldsForObjectClass,
};

export type Measurement = {
  id: number,
  url: string,
  instrumentType: string,
  name: string,
  dataStart: string,
  dataEnd: string,
  coordinates: Coordinates,
  directionNames: {
    [Direction]: string,
  } | null,
  directionNamesPedestriansCls: {
    [Direction]: string,
  } | null,
  snapshot: Snapshot | EmptySnapshot,
  measuringSite: string,
  measuringSiteId: number,
  creator: string,
  owner: string,
  isAccepted: boolean,
  dataIsSpeedMeasured: boolean,
  dataCount: number,
  dataIsStale: boolean,
  isMerge: boolean,
  isMergeValid: boolean,
  directions: Direction[],
  directionsPedestriansCls: Direction[],
  directionsValid: boolean,
  dataSets: MeasurementDataSet[],
  odMatrix: *,
  updateDataTaskId: number,
  remark: string,
};

export type ArgosMeasurement = Measurement & {
  directions: Direction[],
  directionsValid: boolean,
  dataSources: string[],
  dataSets: ArgosMeasurementDataSet[],
  namedCountingSummary: NamedCountingSummary,
  pedestriansPolygonsNeighborMap: {
    [key: Direction]: [Direction, Direction],
  },
  canBeDeleted: boolean,
};
