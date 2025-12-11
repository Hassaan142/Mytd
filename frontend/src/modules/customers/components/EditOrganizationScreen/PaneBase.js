//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { Tab } from 'semantic-ui-react';
import { getUser } from 'modules/auth/actionCreators';
import * as actionCreators from 'modules/customers/actionCreators';
import ViewEntityScreen from 'modules/app/components/ViewEntityScreen';
import OrganizationForm from 'modules/customers/components/OrganizationForm';
import DisplayOrganization from './DisplayOrganization';
import type { JwtToken } from 'typedefs';
import type { Organization } from 'modules/auth/typedefs';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import EditEntityScreen from 'modules/app/components/EditEntityScreen';
import storageService from 'lib/storageService';
import { apiClient } from 'store';
import { push } from 'connected-react-router';
import { useDispatch } from 'react-redux';

type Props = {
  id: number,
  model: 'customer' | 'distributor',
  tokenDecoded: JwtToken,
  isOwnOrganization: boolean,
  mutateOrganizationData: () => void,
};

const PaneBase = ({
  id,
  model,
  tokenDecoded,
  isOwnOrganization,
  mutateOrganizationData,
}: Props) => {
  const currentUserEntity = useGlobalSWR(getUser(tokenDecoded.userId));
  const entityProps = {
    id,
    model,
    modelName: model === 'customer' ? <T>Customer</T> : <T>Distributor</T>,
    getSubTitle: (entity: Organization) => (entity ? entity.name : ''),
    getAction: (id: number) => actionCreators.getOrganization(model, id),
    backUrl: `/${model}s`,
  };

  const dispatch = useDispatch();
  const afterDeleteSuccessful = id => {
    mutateOrganizationData();
    if (tokenDecoded.organizationId.toString() === id) {
      storageService.remove('token');
      apiClient.setAccessToken();
      dispatch(push('/auth/login'));
    } else {
      dispatch(push('/customers'));
    }
  };

  return (
    <Tab.Pane>
      {isOwnOrganization && !tokenDecoded.isOrganizationAdmin ? (
        <ViewEntityScreen {...entityProps} DisplayComponent={DisplayOrganization} />
      ) : (
        <LoadingOrErrorWrapper swrEntity={currentUserEntity} showLoading={false}>
          <EditEntityScreen
            {...entityProps}
            FormComponent={OrganizationForm}
            updateAction={(id: number, values: *) =>
              actionCreators.updateOrganization(model, id, values)
            }
            deleteAction={(id: number) => actionCreators.deleteOrganization(model, id)}
            onGetDeleteRedirectUrl={() => entityProps.backUrl}
            afterDeleteSuccessful={afterDeleteSuccessful}
            getOnDeleteToastContent={(values: Organization, response: {}, error: boolean) =>
              error ? null : model === 'customer' ? (
                <T message={'Customer ({{ name }}) deleted.'} name={values.name} />
              ) : (
                <T message={'Distributor ({{ name }}) deleted.'} name={values.name} />
              )
            }
            user={currentUserEntity.data}
            isOwnOrganization={isOwnOrganization}
            organizationType={model}
          />
        </LoadingOrErrorWrapper>
      )}
    </Tab.Pane>
  );
};

export default PaneBase;
