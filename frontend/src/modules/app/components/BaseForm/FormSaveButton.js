//@flow
import React from 'react';
import SaveButton from 'modules/app/components/Button/SaveButton';

type FormProps = {
  isSaving: boolean,
  isLoading: boolean,
};

type Props = {
  formProps: FormProps,
  disabled?: boolean,
  loading?: boolean,
};

const FormSaveButton = (props: Props) => {
  const {
    formProps: { isSaving, isLoading },
    loading = false,
    disabled = false,
    ...rest
  } = props;

  const btnLoading = isSaving || isLoading || loading;
  const btnDisabled = btnLoading || disabled;
  return <SaveButton {...rest} disabled={btnDisabled} loading={btnLoading} type="submit" />;
};

export default FormSaveButton;
