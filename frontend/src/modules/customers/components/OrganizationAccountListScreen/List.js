//@flow
import React from 'react';
import { Table } from 'semantic-ui-react';

import TableRow from './TableRow';
import TableHeader from './TableHeader';
import type { Account, Organization } from 'modules/auth/typedefs';
import type { JwtToken } from 'typedefs';

type Props = {
  entities: Account[],
  organization: Organization,
  organizationIsLoading: boolean,
  tokenDecoded: JwtToken,
  pendingAccountId: number,
  openAccount: number => void,
  sendInvitation: Account => void,
  deleteAccount: Account => void,
  activateAccount: Account => void,
  deactivateAccount: Account => void,
  loginAs: string => void,
};

const List = (props: Props) => {
  const {
    entities,
    tokenDecoded,
    pendingAccountId,
    deleteAccount,
    activateAccount,
    deactivateAccount,
    openAccount,
    loginAs,
    sendInvitation,
    organization,
    organizationIsLoading,
  } = props;

  return (
    <Table selectable>
      <TableHeader />
      <Table.Body>
        {entities &&
          entities.map(account => (
            <TableRow
              key={account.id}
              account={account}
              tokenDecoded={tokenDecoded}
              sendInvitation={() => sendInvitation(account)}
              deleteAccount={() => deleteAccount(account)}
              activateAccount={() => activateAccount(account)}
              deactivateAccount={() => deactivateAccount(account)}
              openAccount={() => openAccount(account.id)}
              loginAs={() => loginAs(account.url)}
              organization={organization}
              organizationIsLoading={organizationIsLoading}
              isCurrentUser={tokenDecoded.userId === account.id}
              isPending={pendingAccountId === account.id}
              isMenuDisabled={!!pendingAccountId}
            />
          ))}
      </Table.Body>
    </Table>
  );
};

export default List;
