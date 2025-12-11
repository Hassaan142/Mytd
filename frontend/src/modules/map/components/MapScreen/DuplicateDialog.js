//@flow
import React, { Fragment } from 'react';
import { T } from 'lib/lioness';
import { Button, Icon, Modal, Header, Form } from 'semantic-ui-react';
import { FormErrorMessage, FormField, FormSuccessMessage } from '../../../app/components/BaseForm';
import OrganizationSelect from 'modules/customers/components/OrganizationSelect';
import { useSemanticUIFormik } from 'modules/app/hooks/forms';

type Props = {
  record: Object,
  onClose: Function,
  onDuplicate: Function,
};

const DuplicateDialog = (props: Props) => {
  const { record, onClose, onDuplicate } = props;

  const formik = useSemanticUIFormik({
    initialValues: {},
    enableReinitialize: false,
    validateOnChange: false,
    validateOnBlur: false,
  });

  const formProps = { ...props, ...formik, saveErrors: {} };

  return (
    <Modal open={true} onClose={onClose}>
      <Modal.Header>
        <T>Duplicate</T>
      </Modal.Header>
      <Modal.Content>
        <Header size="small">
          <T>Choose organization</T>
        </Header>
        <Form onSubmit={formik.handleSubmit}>
          <FormErrorMessage formProps={formProps} />
          <FormSuccessMessage formProps={formProps} />
          <Fragment>
            <FormField
              required
              formProps={formProps}
              name="organization"
              label={<T>Organization</T>}
              component={
                <OrganizationSelect search modelType="customerAndDistributor" name="organization" />
              }
            />
          </Fragment>
        </Form>
      </Modal.Content>
      <Modal.Actions>
        <Button onClick={onClose}>
          <T>Cancel</T>
        </Button>
        <Button
          primary
          disabled={!formik.values.organization}
          onClick={() =>
            formik.values.organization && onDuplicate(record.id, formik.values.organization)
          }
        >
          <T>Continue</T> <Icon name="arrow right" />
        </Button>
      </Modal.Actions>
    </Modal>
  );
};

export default DuplicateDialog;
