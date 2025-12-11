//@flow
import { T } from 'lib/lioness';
import {
  FormBackButton,
  FormDeleteButton,
  FormErrorMessage,
  FormField,
  FormLabel,
  FormSaveButton,
  FormSuccessMessage,
} from 'modules/app/components/BaseForm';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import OrganizationSelect from 'modules/customers/components/OrganizationSelect';
import type { Measurement } from 'modules/measurements/typedefs';
import React, { memo } from 'react';
import { Divider, Form } from 'semantic-ui-react';
import { useSemanticUIFormik } from 'modules/app/hooks/forms';

type Props = {
  entity: Measurement,
  isLoading: boolean,
  isSaving: boolean,
  isSuccess: boolean,
  hasErrors: boolean,
  saveErrors: any,
  deleteErrors: any,
  onSave: Function,
  onDelete: Function,
  onGoBack: Function,
  deleteDisabled: boolean,
};

const MeasurementForm = (props: Props) => {
  const {
    entity: { instrumentType, dataSets = [], owner, remark } = {},
    onSave,
    isLoading,
    isSaving,
    hasErrors,
    deleteDisabled,
  } = props;

  const tokenDecoded = useDecodedJwtToken();
  const isSuperuser = tokenDecoded.isSuperuser;

  const formik = useSemanticUIFormik({
    initialValues: { owner: owner, remark: remark || '' },
    onSubmit: values => {
      onSave({ owner: values.owner, remark: values.remark });
    },
    enableReinitialize: !isSaving && !hasErrors,
    validateOnChange: false,
    validateOnBlur: false,
  });

  const formProps = { ...props, ...formik };

  return (
    <Form onSubmit={formik.handleSubmit}>
      <FormErrorMessage formProps={formProps} />
      <FormSuccessMessage formProps={formProps} />

      <Form.Field inline>
        <FormLabel display={<T>Instrument type</T>} />
        {instrumentType}
      </Form.Field>
      <Form.Field inline>
        <FormLabel display={<T>Serial</T>} />
        {dataSets.length && dataSets.map(ds => ds.measuringInstrumentSerial).join(', ')}
      </Form.Field>
      {isSuperuser && (
        <FormField
          required
          formProps={formProps}
          name="owner"
          label={<T>Owner</T>}
          disableMargin={true}
          component={
            <OrganizationSelect
              search
              value={owner && owner.url ? owner.url : ''}
              modelType={'customerAndDistributor'}
            />
          }
        />
      )}

      <FormField formProps={formProps} disableMargin={true} name="remark" label={<T>Remark</T>} />

      <Divider />
      <Form.Field>
        {isSuperuser && (
          <FormSaveButton formProps={formProps} loading={isLoading} disabled={isLoading} />
        )}
        <FormDeleteButton
          formProps={formProps}
          confirmationDialogDoubleConfirm={true}
          disabled={deleteDisabled}
        />
        <FormBackButton formProps={formProps} />
      </Form.Field>
    </Form>
  );
};

export default memo(MeasurementForm);
