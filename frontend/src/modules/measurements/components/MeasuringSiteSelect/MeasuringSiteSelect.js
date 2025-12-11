//@flow
import React from 'react';
import { Dropdown } from 'semantic-ui-react';
import * as actionCreators from 'modules/measurements/actionCreators';
import type { MeasuringSite } from 'modules/measurements/typedefs';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';

type Props = {
  loading?: boolean,
  disabled?: boolean,
  keyAttr?: string,
};

const MeasuringSitesSelect = (props: Props) => {
  const { loading = false, disabled = false, keyAttr = 'url', ...rest } = props;
  const measuringSitesEntity = useGlobalSWR(actionCreators.getMeasuringSites());
  const options = measuringSitesEntity.isLoading
    ? []
    : measuringSitesEntity.data.map((site: MeasuringSite) => ({
        key: site[keyAttr],
        value: site[keyAttr],
        text: site.name,
      }));

  return (
    <LoadingOrErrorWrapper swrEntity={measuringSitesEntity} showLoading={false}>
      <Dropdown
        {...rest}
        loading={loading || measuringSitesEntity.isLoading}
        disabled={disabled || measuringSitesEntity.isLoading}
        options={options}
      />
    </LoadingOrErrorWrapper>
  );
};

export default MeasuringSitesSelect;
