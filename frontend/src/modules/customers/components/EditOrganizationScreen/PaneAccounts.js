//@flow
import React from 'react';
import { Tab } from 'semantic-ui-react';

import OrganizationAccountListScreen from 'modules/customers/components/OrganizationAccountListScreen';

type Props = {
  id: number,
  model: string,
};

const PaneAccounts = ({ id, model }: Props) => (
  <Tab.Pane>
    <OrganizationAccountListScreen organizationId={id} model={model} />
  </Tab.Pane>
);

export default PaneAccounts;
