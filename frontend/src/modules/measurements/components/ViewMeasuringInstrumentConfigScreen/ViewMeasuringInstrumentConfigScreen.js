//@flow
import React from 'react';
import { useDispatch } from 'react-redux';
import { T, useTranslators } from 'lib/lioness';
import { Header, Segment } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import * as actionCreators from 'modules/measurements/actionCreators';
import ArgosConfigDataTable from './ArgosConfigDataTable';
import * as i18nUtil from 'i18n/util';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import { deleteMeasuringInstrumentConfig } from 'modules/measurements/actionCreators';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { useToasts } from 'react-toast-notifications';
import { useCrudResponseToasts } from 'modules/app/hooks/crud';
import { useParams } from 'react-router-dom';

type Props = {
  id: number,
  serial: number,
  instrumentType: 'argos' | 'sdr' | 'airgreen',
};

const measuringInstrumentConfigData = {
  argos: ArgosConfigDataTable,
};

const ViewMeasuringInstrumentConfigScreen = () => {
  const { id, serial, instrumentType } = useParams();
  const { locale } = useTranslators();
  const crudDelete = useGlobalAction(deleteMeasuringInstrumentConfig);
  const dispatch = useDispatch();
  const measuringInstrumentConfigEntity = useGlobalSWR(
    actionCreators.getMeasuringInstrumentConfig(serial, instrumentType, id)
  );
  const addToast = useToasts().addToast;
  const [addCrudSuccessToast, addCrudErrorToast] = useCrudResponseToasts(addToast);

  const onGoToConfigurationsList = () =>
    dispatch(push(`/measuring-instruments/${instrumentType}/edit/${serial}/configurations`));

  const onDelete = () => {
    crudDelete(serial, instrumentType, id)
      .then(() => {
        addCrudSuccessToast(`Configuration ${id} deleted.`);
        onGoToConfigurationsList();
      })
      .catch(err => {
        addCrudErrorToast(err, 'Could not delete configuration.');
      });
  };
  const Data = measuringInstrumentConfigData[instrumentType];
  return (
    <Segment basic>
      <div style={{ marginBottom: 24 }}>
        <Header style={{ marginBottom: 4 }}>
          {measuringInstrumentConfigEntity.data &&
            `${i18nUtil.formatDateReadable(
              new Date(measuringInstrumentConfigEntity.data.createdAt),
              locale,
              true
            )} - `}
          <T>Configuration</T>
          {` ${instrumentType} #${serial}`}
        </Header>
      </div>
      <LoadingOrErrorWrapper swrEntity={measuringInstrumentConfigEntity}>
        {Data && (
          <Data
            measuringInstrumentConfig={measuringInstrumentConfigEntity.data}
            onGoBack={onGoToConfigurationsList}
            onDelete={onDelete}
          />
        )}
      </LoadingOrErrorWrapper>
    </Segment>
  );
};

export default ViewMeasuringInstrumentConfigScreen;
