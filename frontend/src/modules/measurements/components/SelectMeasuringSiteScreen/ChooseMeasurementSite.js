//@flow
import React, { Fragment } from 'react';
import { T, useTranslators } from 'lib/lioness';
import { Button, Header } from 'semantic-ui-react';
import LeftRight from 'modules/app/components/LeftRight/LeftRight';
import DeleteButton from 'modules/app/components/Button/DeleteButton';
import MeasuringSitesSelect from 'modules/measurements/components/MeasuringSiteSelect';

type Props = {
  isLoading: boolean,
  measuringSiteId?: string,
  createOrUpdateEnabled: boolean,
  deleteEnabled: boolean,
  onToggleCreateOrUpdateOn: boolean => void,
  onSelectMeasuringSite: number => void,
  onDeleteMeasuringSite: number => void,
};

const ChooseMeasurementSite = (props: Props) => {
  const {
    isLoading = false,
    measuringSiteId,
    createOrUpdateEnabled = true,
    onToggleCreateOrUpdateOn,
    onSelectMeasuringSite,
    onDeleteMeasuringSite,
    deleteEnabled = false,
  } = props;
  const { t } = useTranslators();

  return (
    <LeftRight segmented={false} style={{ flexGrow: 1 }}>
      <LeftRight.Cell width={8}>
        <Header size="small">
          <MeasuringSitesSelect
            selection
            search
            fluid
            clearable
            keyAttr="id"
            loading={isLoading}
            disabled={isLoading}
            placeholder={t('Please choose a measuring site')}
            value={measuringSiteId || ''}
            onChange={(e, { value }) => onSelectMeasuringSite(value)}
          />
        </Header>
      </LeftRight.Cell>

      <LeftRight.Cell textAlign="right" width={8}>
        {createOrUpdateEnabled &&
          (measuringSiteId ? (
            <Fragment>
              <Button
                basic
                icon="edit"
                toggle
                content={<T>Edit measuring site</T>}
                loading={isLoading}
                disabled={isLoading}
                onClick={() => onToggleCreateOrUpdateOn(false)}
              />
              <DeleteButton
                loading={isLoading}
                disabled={isLoading || !deleteEnabled}
                confirmationDialogDoubleConfirm={true}
                onDelete={() => onDeleteMeasuringSite(measuringSiteId)}
              />
            </Fragment>
          ) : (
            <Button
              basic
              icon="plus"
              toggle
              positive
              content={<T>Create new measuring site</T>}
              loading={isLoading}
              disabled={isLoading}
              onClick={() => onToggleCreateOrUpdateOn(true)}
            />
          ))}
      </LeftRight.Cell>
    </LeftRight>
  );
};

export default ChooseMeasurementSite;
