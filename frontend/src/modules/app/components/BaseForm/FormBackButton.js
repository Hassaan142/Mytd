//@flow
import React from 'react';
import { BackButton } from 'modules/app/components/Button';

type FormProps = {
  isSaving: boolean,
  onGoBack: Function,
};

type Props = {
  formProps: FormProps,
};

const FormBackButton = ({ formProps: { onGoBack, isSaving } }: Props) => (
  <BackButton onGoBack={onGoBack} disabled={isSaving} />
);

export default FormBackButton;
