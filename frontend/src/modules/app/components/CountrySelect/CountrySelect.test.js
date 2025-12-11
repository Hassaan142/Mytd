//@flow
import React from 'react';
import renderer from 'react-test-renderer';
import { LionessProvider, T } from 'lib/lioness';
import messages from 'i18n/messages.json';
import { useSemanticUIFormik } from '../../hooks/forms';
import { unflatten } from 'flattenizer';
import { Form } from 'semantic-ui-react';
import { FormField } from '../BaseForm';
import CountrySelect from './CountrySelect';

const { it, expect } = global;

// Component
const CountrySelectTestForm = (props) => {
  const {
    entity: { name = 'name', coordinates, address = { countryCode: 'US' } } = {},

    onSave = () => {},

    isSaving = () => {},

    hasErrors = () => {},
  } = props;
  const formik = useSemanticUIFormik({
    initialValues: {
      name,
      coordinates: !coordinates ? { latitude: 50.941346, longitude: 6.958238 } : coordinates,
      address,
    },
    onSubmit: (values) => {
      onSave(unflatten(values));
    },
    enableReinitialize: !isSaving && !hasErrors,
    validateOnChange: false,
    validateOnBlur: false,
  });
  const formProps = { ...props, ...formik, saveErrors: { name: [] } };

  return (
    <Form onSubmit={formik.handleSubmit}>
      <FormField
        formProps={formProps}
        name="address.countryCode"
        label={<T>Country</T>}
        component={<CountrySelect />}
        required
      />
    </Form>
  );
};

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <CountrySelectTestForm />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
