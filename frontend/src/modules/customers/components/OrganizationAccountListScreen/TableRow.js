//@flow
import React, { useState } from 'react';
import { T, useTranslators } from 'lib/lioness';
import { Confirm, Dropdown, Table, Icon, Label, Loader } from 'semantic-ui-react';
import * as i18nUtil from 'i18n/util';
import { useToggle } from 'modules/app/hooks';
import { apiClient } from 'store';
import ShowInvitationLink from './ShowInvitationLink';
import type { JwtToken } from 'typedefs';
import type { Account, Organization } from 'modules/auth/typedefs';

type Props = {
  account: Account,
  organization: Organization,
  organizationIsLoading: boolean,
  isCurrentUser: boolean,
  tokenDecoded: JwtToken,
  openAccount: Function,
  sendInvitation: Function,
  deleteAccount: Function,
  activateAccount: Function,
  deactivateAccount: Function,
  loginAs: Function,
  isPending: boolean,
  isMenuDisabled: boolean,
};

const performActions = (...args) => {
  args.forEach(arg => arg());
};

const TableRow = (props: Props) => {
  const {
    account,
    isCurrentUser,
    sendInvitation,
    deleteAccount,
    activateAccount,
    deactivateAccount,
    openAccount,
    organization: { organizationAdminUser } = {},
    organizationIsLoading,
    tokenDecoded,
    loginAs,
    isPending,
    isMenuDisabled,
  } = props;

  const [invitationLinkData, setInvitationLinkData] = useState({});
  const [toggleActivateOn, , showActivate, hideActivate] = useToggle();
  const [toggleDeactivateOn, , showDeactivate, hideDeactivate] = useToggle();
  const [toggleDeleteOn, , showDelete, hideDelete] = useToggle();
  const [toggleInviteOn, , showInvite, hideInvite] = useToggle();
  const [toggleShowInvitationLink, , showInvitationLink, hideInvitationLink] = useToggle();
  const { t, locale } = useTranslators();

  const fetchInvitationLink = async () => {
    const response = await apiClient.get(account.links.getInvitationLink);
    setInvitationLinkData(response);
  };

  return (
    // Note that we do not use onClick on Table.Row but on each cell. The reason therefore
    // seems to be a bug: when clicking somewhere on the modal dialog that is open on one of
    // the actions to some strange reason the Table.Row onClick handler gets called.
    <Table.Row style={{ cursor: !isCurrentUser && 'pointer' }}>
      <ShowInvitationLink
        invitationLink={invitationLinkData.invitationLink}
        email={invitationLinkData.email}
        isOpen={toggleShowInvitationLink}
        onClose={e => {
          e.stopPropagation();
          return hideInvitationLink();
        }}
      />
      <Confirm
        open={toggleInviteOn}
        content={
          account.dateLastInvitationEmailSent
            ? `${t('Resend invitation')}?`
            : `${t('Send invitation')}?`
        }
        onCancel={e => {
          e.stopPropagation();
          return hideInvite();
        }}
        onConfirm={e => {
          e.stopPropagation();
          return performActions(hideInvite, sendInvitation);
        }}
      />
      <Confirm
        open={toggleDeleteOn}
        content={`${t('Delete')}?`}
        onCancel={e => {
          e.stopPropagation();
          return hideDelete();
        }}
        onConfirm={e => {
          e.stopPropagation();
          return performActions(hideDelete, deleteAccount);
        }}
      />
      <Confirm
        open={toggleActivateOn}
        content={`${t('Activate')}?`}
        onCancel={e => {
          e.stopPropagation();
          return hideActivate();
        }}
        onConfirm={e => {
          e.stopPropagation();
          return performActions(hideActivate, activateAccount);
        }}
      />
      <Confirm
        open={toggleDeactivateOn}
        content={`${t('Deactivate')}?`}
        onCancel={e => {
          e.stopPropagation();
          return hideDeactivate();
        }}
        onConfirm={e => {
          e.stopPropagation();
          return performActions(hideDeactivate, deactivateAccount);
        }}
      />
      <Table.Cell onClick={!isCurrentUser ? openAccount : () => {}}>{account.id}</Table.Cell>
      <Table.Cell>
        {account.email}
        {isCurrentUser && (
          <span>
            {' '}
            <Label size="small" color="blue">
              <T>Logged in</T>
            </Label>
          </span>
        )}
      </Table.Cell>
      <Table.Cell onClick={!isCurrentUser ? openAccount : () => {}}>
        {i18nUtil.formatDateReadable(account.dateCreated, locale, true)}
      </Table.Cell>
      <Table.Cell onClick={!isCurrentUser ? openAccount : () => {}}>
        {organizationIsLoading ? (
          <Loader active size="tiny" inline />
        ) : organizationAdminUser && account.url === organizationAdminUser.url ? (
          <Label color="blue">
            <T>Admin</T>
          </Label>
        ) : (
          <Label>
            <T>User</T>
          </Label>
        )}
      </Table.Cell>
      <Table.Cell onClick={!isCurrentUser ? openAccount : () => {}} textAlign="center">
        <Icon name={account.isActive ? 'check' : 'ban'} />
      </Table.Cell>
      <Table.Cell onClick={!isCurrentUser ? openAccount : () => {}}>
        {!isCurrentUser && (
          <Dropdown
            disabled={isMenuDisabled}
            loading={isPending}
            pointing="right"
            floating
            icon="caret down"
          >
            <Dropdown.Menu>
              {tokenDecoded.isSuperuser && (
                <Dropdown.Item
                  disabled={!account.isActive}
                  icon="sign in alternate"
                  onClick={loginAs}
                  content={<T>Log in as user</T>}
                />
              )}
              <Dropdown.Item
                icon="folder open outline"
                onClick={openAccount}
                content={<T>Open</T>}
              />
              {!account.isActive ? (
                <Dropdown.Item
                  icon="check circle outline"
                  onClick={showActivate}
                  content={<T>Activate</T>}
                />
              ) : (
                <Dropdown.Item icon="ban" onClick={showDeactivate} content={<T>Deactivate</T>} />
              )}
              <Dropdown.Item
                disabled={!account.isActive}
                icon={<Icon className="outline" name="mail" />}
                onClick={showInvite}
                content={
                  account.dateLastInvitationEmailSent ? (
                    <T>Resend invitation</T>
                  ) : (
                    <T>Send invitation</T>
                  )
                }
              />
              <Dropdown.Item
                disabled={!account.isActive}
                icon={<Icon name="eye" />}
                onClick={() => performActions(fetchInvitationLink, showInvitationLink)}
                content={<T>Show invitation link</T>}
              />
              <Dropdown.Item icon="trash" onClick={showDelete} content={<T>Delete</T>} />
            </Dropdown.Menu>
          </Dropdown>
        )}
      </Table.Cell>
    </Table.Row>
  );
};

export default TableRow;
