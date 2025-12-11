//@flow
import { reportParametersToRequest } from './mappers';
import type {
  MeasurementDataGetFilters,
  Measurement,
  MeasurementData,
  MeasurementDataSet,
  MeasurementTimeline,
  MeasuringInstrument,
  MeasuringInstrumentConfig,
  MeasuringInstrumentPatch,
  MeasuringSite,
  ReportParameters,
} from 'modules/measurements/typedefs';
import { ArgosAnalysisTrackObjects } from 'modules/measurements/typedefs';
import type { CrudAction } from 'lib/comms_v2/typeDefs';
import {
  createRecord,
  deleteRecord,
  fetchCollection,
  fetchRecord,
  updateRecord,
} from 'lib/comms_v2/actionCreators';

export const getMeasuringSite = (id: number): CrudAction<MeasuringSite> => {
  return fetchRecord('measuringSite', id, `/measuring/measuring-sites/${id}/`);
};

export const duplicateMeasurementAction = (measurementId, data: any): CrudAction<MeasuringSite> => {
  return createRecord(
    'measuringSite',
    `/measuring/measurements/argos/${measurementId}/duplicate/`,
    data
  );
};

export const getMeasuringSites = (): CrudAction<MeasuringSite> => {
  return fetchCollection('measuringSite', `/measuring/measuring-sites/`);
};

export const getMeasuringSitesForMeasurement = (
  measurementId: number
): CrudAction<MeasuringSite> => {
  return fetchCollection('measuringSite', `/measuring/measuring-sites/`, {
    measurements: measurementId,
  });
};

export const createMeasuringSite = (values: *): CrudAction<MeasuringSite> => {
  return createRecord('measuringSite', '/measuring/measuring-sites/', values);
};

export const updateMeasuringSite = (id: number, values: *): CrudAction<MeasuringSite> => {
  return updateRecord(
    'measuringSite',
    id,
    `/measuring/measuring-sites/${id}/`,
    values,
    {},
    {
      method: 'PATCH',
    }
  );
};

export const deleteMeasuringSite = (id: number): CrudAction<MeasuringSite> => {
  return deleteRecord('measuringSite', id, `/measuring/measuring-sites/${id}/`);
};

export const getMeasurements = (params: {
  measuringSite: number,
  owner: number,
  limit: number,
  offset: number,
  ordering: string,
  dateRange: Date,
}): CrudAction<Measurement> => {
  return fetchCollection('measurement', `/measuring/measurements/`, params);
};

export const getMeasurement = (id: number, instrumentType: string): CrudAction<Measurement> => {
  return fetchRecord(
    `${instrumentType}Measurement`,
    id,
    `/measuring/measurements/${instrumentType}/${id}/`
  );
};

export const getArgosFile = (id: number, instrumentType: string): CrudAction<Measurement> => {
  return fetchRecord(
    `${instrumentType}MeasurementFileExport`,
    id,
    `/measuring/measurements/${instrumentType}/${id}/download`
  );
};

export const getMeasurementData = (
  id: number,
  instrumentType: string,
  filters: MeasurementDataGetFilters = {}
): CrudAction<MeasurementData> => {
  return fetchRecord(
    `${instrumentType}MeasurementData`,
    id,
    `/measuring/measurements/${instrumentType}/${id}/data/`,
    filters
  );
};

export const getMeasurementDataDetailed = (
  id: number,
  instrumentType: string,
  filters: MeasurementDataGetFilters = {}
): CrudAction<MeasurementData> => {
  return fetchRecord(
    `${instrumentType}MeasurementData`,
    id,
    `/measuring/measurements/${instrumentType}/${id}/data/detailed`,
    filters
  );
};

export const getIntermediatePedestrianStations = (
  id: number,
  instrumentType: string,
  filters: MeasurementDataGetFilters = {}
): CrudAction<MeasurementData> => {
  return fetchRecord(
    `${instrumentType}MeasurementData`,
    id,
    `/measuring/measurements/${instrumentType}/${id}/data/pedestrian-intermediate-stations/`,
    filters
  );
};

export const getMeasurementDataSamples = (
  id: number,
  instrumentType: string,
  filters: MeasurementDataGetFilters = {}
): CrudAction<MeasurementData> => {
  return fetchRecord(
    `${instrumentType}MeasurementDataSamplesOnly`,
    id,
    `/measuring/measurements/${instrumentType}/${id}/data/samples`,
    filters
  );
};

export const createMeasurementForSiteFromFile = (
  measuringSiteId: number,
  instrumentType: string,
  argos_tusd_file: string,
  importTracks: boolean = true
): CrudAction<Measurement> => {
  return createRecord(
    'measurement',
    `/measuring/measuring-sites/${measuringSiteId}/upload/${instrumentType}/`,
    { argos_tusd_file, importTracks }
  );
};

export const createMeasurementForSiteFromFiles = (
  measuringSiteId: number,
  instrumentType: string,
  argos_tusd_file: string,
  merge_with_argos_tusd_file: string,
  timelines: Array<MeasurementTimeline>,
  importTracks: boolean = true
): CrudAction<Measurement> => {
  return createRecord(
    'measurement',
    `/measuring/measuring-sites/${measuringSiteId}/upload/${instrumentType}/merge/`,
    { argos_tusd_file, merge_with_argos_tusd_file, timelines, importTracks }
  );
};

export const createSplitMeasurementForSiteFromFiles = (
  measuringSiteId: number,
  instrumentType: string,
  argos_tusd_file: string,
  merge_with_argos_tusd_file: string,
  timelines: Array<MeasurementTimeline>,
  importTracks: boolean = true
): CrudAction<Measurement> => {
  return createRecord(
    'measurement',
    `/measuring/measuring-sites/${measuringSiteId}/upload/${instrumentType}/split/`,
    { argos_tusd_file, merge_with_argos_tusd_file, timelines, importTracks }
  );
};

export const updateMeasurement = (
  id: number,
  instrumentType: string,
  values: *
): CrudAction<Measurement> => {
  return updateRecord(
    `${instrumentType}Measurement`,
    id,
    `/measuring/measurements/${instrumentType}/${id}/`,
    values,
    {},
    {
      method: 'PATCH',
    }
  );
};

export const deleteMeasurement = (
  id: number,
  instrumentType: string,
  concreteModel = true // TODO: not sure if this is the way to go. Why do we actually separate between concrete and not?
): CrudAction<Measurement> => {
  return deleteRecord(
    concreteModel ? `${instrumentType}Measurement` : 'measurement',
    id,
    `/measuring/measurements/${instrumentType}/${id}/`
  );
};

export const updateMeasurementData = (
  id: number,
  instrumentType: string,
  forceOldCounting?: boolean
): CrudAction<Measurement> => {
  return updateRecord(
    `${instrumentType}Measurement`,
    id,
    `/measuring/measurements/${instrumentType}/${id}/update-data/`,
    { forceOldCounting: forceOldCounting },
    {},
    {
      method: 'POST',
    }
  );
};

export const getPortLinesFromDistances = (
  body: *,
  measurementId: number,
  instrumentType: string
) => {
  return createRecord(
    'Portlines',
    `/measuring/measurements/${instrumentType}/${measurementId}/infer-port-lines/`,
    body
  );
};

export const getMeasurementDataSets = (
  measurementId: number,
  instrumentType: string
): CrudAction<MeasurementDataSet> => {
  return fetchCollection(
    `${instrumentType}MeasurementDataSet`,
    `/measuring/measurements/${instrumentType}/${measurementId}/data-sets/`
  );
};

export const getMeasurementDataSet = (
  id: number,
  measurementId: number,
  instrumentType: string
): CrudAction<Measurement> => {
  return fetchRecord(
    `${instrumentType}MeasurementDataSet`,
    id,
    `/measuring/measurements/${instrumentType}/${measurementId}/data-sets/${id}/`
  );
};

export const updateMeasurementDataSet = (
  id: number,
  measurementId: number,
  instrumentType: string,
  values: *
): CrudAction<MeasurementDataSet> => {
  return updateRecord(
    `${instrumentType}MeasurementDataSet`,
    id,
    `/measuring/measurements/${instrumentType}/${measurementId}/data-sets/${id}/`,
    values,
    {},
    {
      method: 'PATCH',
    }
  );
};

export const getMeasurementDataSetAnalysisTracks = (
  id: number,
  measurementId: number,
  instrumentType: string,
  filters = {}
): CrudAction<ArgosAnalysisTrackObjects> =>
  fetchRecord(
    `${instrumentType}DataSetAnalysisTracks`,
    id,
    `/measuring/measurements/${instrumentType}/${measurementId}/data-sets/${id}/get-analysis-tracks/`,
    filters
  );

export const getMeasuringInstrument = (
  serial: string,
  instrumentType: string
): CrudAction<MeasuringInstrument> => {
  return fetchRecord(
    'measuringInstrument',
    serial,
    `/measuring/measuring-instruments/${serial}/?instrument_type=${instrumentType}`
  );
};

export const getMeasuringInstruments = (): CrudAction<MeasuringInstrument> => {
  return fetchCollection('measuringInstrument', `/measuring/measuring-instruments/`);
};

export const updateMeasuringInstrument = (
  serial: string,
  values: any
): CrudAction<MeasuringInstrument> => {
  return updateRecord(
    'measuringInstrument',
    serial,
    `/measuring/measuring-instruments/${serial}/`,
    values,
    {},
    {
      method: 'PATCH',
    }
  );
};

export const createMeasuringInstrument = (values: *): CrudAction<MeasuringInstrument> => {
  return createRecord('measuringInstrument', '/measuring/measuring-instruments/', values);
};

export const createRMSConnection = (serial): CrudAction<MeasuringInstrument> => {
  return createRecord(
    'measuringInstrument',
    `/measuring/measuring-instruments/${serial}/create-rms-ui-connection/`
  );
};

export const deleteMeasuringInstrument = (serial: string): CrudAction<Measurement> => {
  return deleteRecord('measuringInstrument', serial, `/measuring/measuring-instruments/${serial}/`);
};

export const deleteMeasuringInstrumentConfig = (
  serial: string,
  instrumentType: string,
  id: number
): CrudAction<Measurement> => {
  return deleteRecord(
    'measuringInstrumentConfig',
    serial,
    `/measuring/measuring-instruments/${serial}/configurations/${instrumentType}/${id}`
  );
};
export const deprovisionMeasuringInstrument = (
  serial: string,
  instrumentType: string
): CrudAction<Measurement> => {
  return deleteRecord(
    'measuringInstrument',
    serial,
    `/measuring/measuring-instruments/${serial}/de-provision/${instrumentType}`
  );
};

export const createReport = (
  measurementId: number,
  instrumentType: string,
  values: ReportParameters
): CrudAction<ReportParameters> =>
  createRecord(
    'report',
    `/measuring/measurements/${instrumentType}/${measurementId}/report/${values.format || 'pdf'}/`,
    reportParametersToRequest(values)
  );

export const getArgosReleases = (): CrudAction<ArgosRelease> => {
  return fetchCollection('argosRelease', `/system/argos-releases/`);
};

export const getMeasuringInstrumentConfig = (
  serial: string,
  instrumentType: string,
  id: number
): CrudAction<MeasuringInstrumentConfig> => {
  return fetchRecord(
    'measuringInstrumentConfig',
    id,
    `/measuring/measuring-instruments/${serial}/configurations/${instrumentType}/${id}`
  );
};

export const getMeasuringInstrumentConfigs = (
  serial: string,
  instrumentType: string
): CrudAction<MeasuringInstrumentConfig> => {
  return fetchCollection(
    'measuringInstrumentConfig',
    `/measuring/measuring-instruments/${serial}/configurations/${instrumentType}/`,
    { serial: serial }
  );
};

export const getMeasuringInstrumentPatches = (
  serial: string
): CrudAction<MeasuringInstrumentPatch> => {
  return fetchCollection(
    'measuringInstrumentPatch',
    `/measuring/measuring-instruments/${serial}/patches/`,
    { serial: serial }
  );
};

export const confirmMeasuringInstrumentPatch = (
  id: number,
  serial: string
): CrudAction<MeasuringInstrumentPatch> => {
  return updateRecord(
    'measuringInstrumentPatch',
    id,
    `/measuring/measuring-instruments/${serial}/patches/${id}/confirm/`,
    {}
  );
};

export const getMeasuringInstrumentUpdates = (
  serial: string
): CrudAction<MeasuringInstrumentUpdate> => {
  return fetchCollection(
    'measuringInstrumentUpdate',
    `/measuring/measuring-instruments/${serial}/updates/`
  );
};

export const createMeasuringInstrumentConfig = (
  serial: string,
  instrumentType: string,
  values: *,
  ...args
): CrudAction<MeasuringInstrument> => {
  return createRecord(
    'measuringInstrumentConfig',
    `/measuring/measuring-instruments/${serial}/configurations/${instrumentType}/`,
    values,
    ...args
  );
};

export const getFileValidity = (fileIds: Array<string>) =>
  createRecord('', '/measuring/measurements/verify-envelope/', { fileIds: fileIds }, undefined, {
    method: 'put',
  });
