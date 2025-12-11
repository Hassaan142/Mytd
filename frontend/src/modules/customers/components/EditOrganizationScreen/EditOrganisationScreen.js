//@flow
import React, { Fragment } from 'react';
import { useDispatch } from 'react-redux';
import toNumber from 'lodash/toNumber';
import isNumber from 'lodash/isNumber';
import { Tab, Segment, Menu, Loader, Label } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import { T } from 'lib/lioness';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import * as actionCreators from 'modules/customers/actionCreators';
import { getUsers } from 'modules/auth/actionCreators';
import PaneBase from './PaneBase';
import PaneAccounts from './PaneAccounts';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import { mutate } from 'swr';
import BillingScreen from 'modules/billing/components/BillingScreen';
import { useParams } from 'react-router-dom';

type Props = {
  area: 'organization' | 'accounts' | 'billing',
  model: 'customer' | 'distributor',
};

const onTabChange = (dispatch: Function, index: number, id: number, model: string) => {
  index === 0
    ? dispatch(push(`/${model}s/edit/${id}`))
    : index === 1
      ? dispatch(push(`/${model}s/edit/${id}/accounts`))
      : dispatch(push(`/${model}s/edit/${id}/billing`));
};

const EditOrganizationScreen = ({ model, area }: Props) => {
  const dispatch = useDispatch();
  const { id } = useParams();
  const tokenDecoded = useDecodedJwtToken();
  const isOwnOrganization = tokenDecoded && tokenDecoded.organizationId === toNumber(id);
  const organizationEntity = useGlobalSWR(actionCreators.getOrganization(model, id));
  const userCollectionEntity = useGlobalSWR(getUsers(id));
  const mutateOrganizationData = () => {
    mutate(actionCreators.getOrganizations(model).payload.path);
  };
  const nUsers = userCollectionEntity.data
    ? userCollectionEntity.isLoading
      ? organizationEntity.data && organizationEntity.data.nUsers
      : userCollectionEntity.data.length
    : !userCollectionEntity.isLoading && 0;

  const panes = [
    {
      menuItem: (
        <Menu.Item key="base">
          <T>Base properties</T>
        </Menu.Item>
      ),
      render: () => (
        <PaneBase
          {...{
            id,
            model,
            tokenDecoded,
            isOwnOrganization,
            mutateOrganizationData,
          }}
        />
      ), // eslint-disable-line
    },
  ];
  if (
    (area !== 'organization' || !!id) &&
    (!isOwnOrganization || tokenDecoded.isOrganizationAdmin)
  ) {
    panes.push({
      menuItem: (
        <Menu.Item key="messages">
          <T>Accounts</T>
          &nbsp;
          {!isNumber(nUsers) ? (
            <Loader active inline size="mini" />
          ) : (
            <Fragment>
              <Label>{nUsers}</Label>
            </Fragment>
          )}
        </Menu.Item>
      ),
      render: () => <PaneAccounts {...{ id, model }} />, // eslint-disable-line
    });
  }
  if ((area !== 'accounts' || !!id) && (!isOwnOrganization || tokenDecoded.isOrganizationAdmin)) {
    panes.push({
      menuItem: (
        <Menu.Item key="billing">
          <T>Billing History</T>
        </Menu.Item>
      ),
      render: () => (
        <Tab.Pane>
          <BillingScreen
            organizationId={id}
            customerOrganization={id !== tokenDecoded.organizationId.toString()}
          />
        </Tab.Pane>
      ),
    });
  }
  const getActiveIndex = () => {
    return area === 'organization' ? 0 : area === 'accounts' ? 1 : 2;
  };

  return (
    <Segment basic>
      <Tab
        activeIndex={getActiveIndex()}
        panes={panes}
        onTabChange={(_, { activeIndex }) => onTabChange(dispatch, activeIndex, id, model)}
      />
    </Segment>
  );
};

export default EditOrganizationScreen;
