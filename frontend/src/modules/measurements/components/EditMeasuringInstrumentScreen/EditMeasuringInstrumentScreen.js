//@flow
import React, { Fragment } from 'react';
import { useDispatch } from 'react-redux';
import isNumber from 'lodash/padStart';
import { Label, Loader, Menu, Segment, Tab } from 'semantic-ui-react';
import { T } from 'lib/lioness';
import { push } from 'connected-react-router';

import * as actionCreators from 'modules/measurements/actionCreators';
import PaneEditMeasuringInstrument from './PaneEditMeasuringInstrument';
import PaneMeasuringInstrumentConfigurations from './PaneMeasuringInstrumentConfigurations';
import PaneMeasuringInstrumentPatches from './PaneMeasuringInstrumentPatches';
import PaneMeasuringInstrumentUpdates from './PaneMeasuringInstrumentUpdates';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import { OperationModes } from 'lib/constants';
import { useParams } from 'react-router-dom';

export type Props = {
  area: 'measuringInstrument' | 'configurations' | 'updates',
  serial: number,
  instrumentType: 'argos' | 'sdr' | 'airgreen',
};

const onTabChange = (dispatch: Function, index: number, serial: string, instrumentType: string) => {
  switch (index) {
    default:
    case 0:
      dispatch(push(`/measuring-instruments/${instrumentType}/edit/${serial}`));
      break;
    case 1:
      dispatch(push(`/measuring-instruments/${instrumentType}/edit/${serial}/configurations`));
      break;
    case 2:
      dispatch(push(`/measuring-instruments/${instrumentType}/edit/${serial}/patches`));
      break;
    case 3:
      dispatch(push(`/measuring-instruments/${instrumentType}/edit/${serial}/updates`));
      break;
  }
};

const getActiveIndex = (area: string, isProvisionedAndPermanent: boolean) => {
  switch (area) {
    default:
    case 'measuringInstrument':
      return 0;
    case 'configurations':
      if (isProvisionedAndPermanent) return 0;
      return 1;
    case 'patches':
      return 2;
    case 'updates':
      return 3;
  }
};

const EditMeasuringInstrumentScreen = (props: Props) => {
  const { area } = props;
  const { serial, instrumentType } = useParams();
  const dispatch = useDispatch();
  const measuringInstrumentEntity = useGlobalSWR(
    actionCreators.getMeasuringInstrument(serial, instrumentType)
  );
  const configCollectionEntity = useGlobalSWR(
    actionCreators.getMeasuringInstrumentConfigs(serial, instrumentType),
    []
  );
  const patchCollectionEntity = useGlobalSWR(
    actionCreators.getMeasuringInstrumentPatches(serial),
    []
  );
  const updateCollectionEntity = useGlobalSWR(
    actionCreators.getMeasuringInstrumentUpdates(serial),
    []
  );

  const nConfigs = configCollectionEntity.data
    ? configCollectionEntity.isLoading
      ? measuringInstrumentEntity.data && measuringInstrumentEntity.data.nConfigurations
      : configCollectionEntity.data.length
    : 0;

  const nPatches = patchCollectionEntity.data
    ? patchCollectionEntity.isLoading
      ? measuringInstrumentEntity.data && measuringInstrumentEntity.data.nPatches
      : patchCollectionEntity.data.length
    : 0;

  const nUpdates = updateCollectionEntity.data
    ? updateCollectionEntity.isLoading
      ? measuringInstrumentEntity.data && measuringInstrumentEntity.data.updates
      : updateCollectionEntity.data.length
    : 0;

  const isProvisionedAndPermanent =
    measuringInstrumentEntity.data &&
    measuringInstrumentEntity.data.status &&
    measuringInstrumentEntity.data.status.operationMode === OperationModes.permanent;

  const panes = [
    {
      menuItem: (
        <Menu.Item key="properties">
          <T>Properties</T>
        </Menu.Item>
      ),
      // eslint-disable-next-line
      render: () => <PaneEditMeasuringInstrument serial={serial} instrumentType={instrumentType} />,
    },
    ...(!isNumber(nConfigs) || isProvisionedAndPermanent
      ? []
      : [
          {
            menuItem: (
              <Menu.Item key="configurations">
                <T>Configurations</T>
                &nbsp;
                {!isNumber(nConfigs) ? (
                  <Loader active inline size="mini" />
                ) : (
                  <Fragment>
                    <Label>{nConfigs}</Label>
                  </Fragment>
                )}
              </Menu.Item>
            ),
            // eslint-disable-next-line
            render: () => (
              <PaneMeasuringInstrumentConfigurations
                serial={serial}
                instrumentType={instrumentType}
              />
            ),
          },
        ]),

    {
      menuItem: (
        <Menu.Item key="patches">
          <T>Patches</T>
          &nbsp;
          {!isNumber(nPatches) ? (
            <Loader active inline size="mini" />
          ) : (
            <Fragment>
              <Label>{nPatches}</Label>
            </Fragment>
          )}
        </Menu.Item>
      ),
      // eslint-disable-next-line
      render: () => <PaneMeasuringInstrumentPatches serial={serial} />,
    },
    {
      menuItem: (
        <Menu.Item key="updates">
          <T>Updates</T>
          &nbsp;
          {!isNumber(nUpdates) ? (
            <Loader active inline size="mini" />
          ) : (
            <Fragment>
              <Label>{nUpdates}</Label>
            </Fragment>
          )}
        </Menu.Item>
      ),
      // eslint-disable-next-line
      render: () => <PaneMeasuringInstrumentUpdates serial={serial} />,
    },
  ];
  return (
    <Segment basic>
      <Tab
        activeIndex={getActiveIndex(area, isProvisionedAndPermanent)}
        panes={panes}
        onTabChange={(_, { activeIndex }) =>
          onTabChange(dispatch, activeIndex, serial, instrumentType)
        }
      />
    </Segment>
  );
};

export default EditMeasuringInstrumentScreen;
