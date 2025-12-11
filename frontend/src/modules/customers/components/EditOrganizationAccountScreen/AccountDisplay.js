//@flow
import React, { Fragment } from 'react';
import { T, useTranslators } from 'lib/lioness';
import { Table, Icon } from 'semantic-ui-react';

import * as i18nUtil from 'i18n/util';
import BackButton from 'modules/app/components/Button/BackButton';

import type { User } from 'modules/auth/typedefs';

type Props = {
  entity: User,
  onGoBack: Function,
};

const AccountDisplay = (props: Props) => {
  const { entity, onGoBack } = props;
  const { t, locale } = useTranslators();

  const dataMap = {
    firstName: t('First name'),
    lastName: t('Last name'),
    email: t('E-Mail'),
    honorificPrefix: t('Honorific prefix'),
    honorificSuffix: t('Honorific suffix'),
  };

  return (
    <Fragment>
      <Table>
        <Table.Header>
          <Table.Row>
            <Table.HeaderCell colSpan="2">
              <T>Account data</T>
            </Table.HeaderCell>
          </Table.Row>
        </Table.Header>

        <Table.Body>
          {Object.keys(dataMap).map(key => (
            <Table.Row key={key}>
              <Table.Cell>{dataMap[key]}</Table.Cell>
              <Table.Cell>{entity[key]}</Table.Cell>
            </Table.Row>
          ))}
          {entity.dateCreated && (
            <Table.Row key="dateCreated">
              <Table.Cell>
                <T>Created</T>
              </Table.Cell>
              <Table.Cell>
                {i18nUtil.formatDateReadable(entity.dateCreated, locale, true)}
              </Table.Cell>
            </Table.Row>
          )}
          <Table.Row key="isActive">
            <Table.Cell>
              <T>Activated</T>
            </Table.Cell>
            <Table.Cell>
              <Icon name={entity.isActive ? 'check' : 'ban'} />
            </Table.Cell>
          </Table.Row>
          {entity.dateConfirmed && (
            <Table.Row key="dateConfirmed">
              <Table.Cell>
                <T>Confirmed</T>
              </Table.Cell>
              <Table.Cell>
                {i18nUtil.formatDateReadable(entity.dateConfirmed, locale, true)}
              </Table.Cell>
            </Table.Row>
          )}
        </Table.Body>
      </Table>
      <BackButton onGoBack={onGoBack} />
    </Fragment>
  );
};

export default AccountDisplay;
