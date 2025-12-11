//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import * as actionCreators from 'modules/measurements/actionCreators';
import { getCustomer } from 'modules/customers/actionCreators';
import ArgosConfigForm from './ArgosConfigForm';
import CreateEntityScreen from 'modules/app/components/CreateEntityScreen';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import { useParams } from 'react-router-dom';

const measuringInstrumentConfigForm = {
  argos: ArgosConfigForm,
};

const CreateMeasuringInstrumentConfigScreen = () => {
  const { serial, instrumentType } = useParams();
  const tokenDecoded = useDecodedJwtToken();

  const measuringInstrumentEntity = useGlobalSWR(
    actionCreators.getMeasuringInstrument(serial, instrumentType)
  );

  const customerEntity =
    // eslint-disable-next-line
    // react-hooks/rules-of-hooks
    !tokenDecoded.isDistributor && useGlobalSWR(getCustomer(tokenDecoded.organizationId));

  const entity = tokenDecoded.isDistributor ? measuringInstrumentEntity : customerEntity;

  const Form = measuringInstrumentConfigForm[instrumentType];
  return (
    <LoadingOrErrorWrapper swrEntity={entity} showLoading={false}>
      {Form && (
        <CreateEntityScreen
          model={'measuringInstrumentConfig'}
          modelName={
            <span>
              <T>Configuration</T> ({` ${instrumentType} #${serial}`})
            </span>
          }
          FormComponent={Form}
          createAction={(values: *) =>
            actionCreators.createMeasuringInstrumentConfig(serial, instrumentType, values)
          }
          getOnCreateToastContent={(values: {}, response: {}, error: boolean) =>
            error ? null : <T message={'Configuration created.'} />
          }
          onGetCreateRedirectUrl={(response) => {
            return `/measuring-instruments/${instrumentType}/edit/${serial}/configurations/${response.id}`;
          }}
          backUrl={`/measuring-instruments/${instrumentType}/edit/${serial}/configurations`}
          owner={tokenDecoded.isDistributor ? entity.data && entity.data.owner : entity.data}
          measuringInstrumentStatus={
            !measuringInstrumentEntity.isLoading && measuringInstrumentEntity.data.status
          }
          isLoading={entity.isLoading}
        />
      )}
    </LoadingOrErrorWrapper>
  );
};

export default CreateMeasuringInstrumentConfigScreen;
