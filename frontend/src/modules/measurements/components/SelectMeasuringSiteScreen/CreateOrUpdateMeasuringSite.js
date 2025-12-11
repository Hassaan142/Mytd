//@flow
import React, { useState, useEffect } from 'react';
import { useTranslators } from 'lib/lioness';
import { Button, Input } from 'semantic-ui-react';
import LeftRight from 'modules/app/components/LeftRight/LeftRight';
import type { MeasuringSite } from 'modules/measurements/typedefs';

type Props = {
  isLoading: boolean,
  onConfirm: Function,
  onCancel: Function,
  measuringSite?: MeasuringSite,
  defaultName: string,
};

const CreateOrUpdateMeasuringSite = (props: Props) => {
  const { isLoading, onConfirm, onCancel, measuringSite = {}, defaultName } = props;
  const { t } = useTranslators();
  const [name, setName] = useState(measuringSite.name);
  const [nameIsDirty, setNameIsDirty] = useState(!!measuringSite.name);
  const setValue = e => {
    setName(e.target.value);
    setNameIsDirty(!!e.target.value);
  };

  useEffect(() => {
    !nameIsDirty && setName(defaultName);
  }, [defaultName, nameIsDirty]);

  return (
    <LeftRight segmented={false} style={{ flexGrow: 1 }}>
      <LeftRight.Cell width={8}>
        <Input
          value={name || ''}
          onChange={setValue}
          fluid
          size="small"
          placeholder={measuringSite.id ? measuringSite.name : t('Name for new measuring site')}
          disabled={isLoading}
          loading={isLoading}
        />
      </LeftRight.Cell>

      <LeftRight.Cell textAlign="right" width={8}>
        <Button
          basic
          positive
          icon="check"
          fluid={false}
          disabled={!name || isLoading}
          loading={isLoading}
          content={measuringSite ? t('Save') : t('Create')}
          onClick={() => onConfirm(name)}
        />
        <Button
          basic
          negative
          icon="cancel"
          fluid={false}
          content={t('Cancel')}
          onClick={onCancel}
        />
      </LeftRight.Cell>
    </LeftRight>
  );
};

export default CreateOrUpdateMeasuringSite;
