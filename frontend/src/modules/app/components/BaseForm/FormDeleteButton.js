//@flow
import React, { memo } from 'react';
import DeleteButton from 'modules/app/components/Button/DeleteButton';

type FormProps = {
  isSaving: boolean,
  isLoading: boolean,
  onDelete: Function,
};

type Props = {
  formProps: FormProps,
  disabled?: boolean,
  loading?: boolean,
};

const FormDeleteButton = (props: Props) => {
  const {
    formProps: { isSaving, isLoading, onDelete },
    loading = false,
    disabled = false,
    ...rest
  } = props;

  const btnLoading = isSaving || isLoading || loading;
  const btnDisabled = btnLoading || disabled;
  return (
    <DeleteButton
      {...rest}
      labelPosition="left"
      onDelete={onDelete}
      disabled={btnDisabled}
      loading={btnLoading}
    />
  );
};

export default memo(FormDeleteButton);
