//@flow
import React, { type Node, useState } from 'react';
import { useDispatch } from 'react-redux';
import { useToasts } from 'react-toast-notifications';
import { Segment } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import EditEntityHeader from 'modules/app/components/EditEntityHeader';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { useCrudResponseToasts } from 'modules/app/hooks/crud';
import type { CrudAction } from 'lib/comms_v2/typeDefs';
import { isEmpty } from 'lodash';

export type Props = {
  model: string,
  modelName: Node,
  FormComponent: *,
  createAction: ({}) => CrudAction<*>,
  getOnCreateToastContent?: ({}, {}, boolean) => Node,
  onGetCreateRedirectUrl?: ({}) => string,
  backUrl: string,
};

const CreateEntityScreen = (props: Props) => {
  const {
    model,
    modelName,
    FormComponent,
    createAction,
    getOnCreateToastContent,
    onGetCreateRedirectUrl,
    backUrl,
    ...rest
  } = props;

  const [state, setState] = useState({
    isSaveSuccess: false,
    isSaving: false,
    saveErrors: {},
  });

  const dispatch = useDispatch();
  const addToast = useToasts().addToast;
  const [addCrudSuccessToast, addCrudErrorToast] = useCrudResponseToasts(addToast);

  const create = useGlobalAction(createAction);

  const onSave = (values: *) => {
    // Update state variables before starting save
    setState({ ...state, isSaving: true });
    create(values)
      .then(response => {
        addCrudSuccessToast(getOnCreateToastContent(values, response, false));
        // Update component state after save complete
        setState({ ...state, isSaving: false, isSaveSuccess: true, saveErrors: {} });
        return response;
      })
      .then(response => dispatch(push(onGetCreateRedirectUrl(response))))
      .catch(response => {
        addCrudErrorToast(getOnCreateToastContent(values, response, true));
        setState({
          ...state,
          isSaving: false,
          isSaveSuccess: false,
          saveErrors: isEmpty(response) ? [response] : response,
        });
      });
  };
  const onGoBack = () => dispatch(push(backUrl));
  const hasErrors = Object.keys(state.saveErrors).length > 0;

  return (
    <Segment basic>
      <EditEntityHeader modelName={modelName} />
      <FormComponent
        {...rest}
        isSaving={state.isSaving}
        isSuccess={state.isSaveSuccess}
        hasErrors={hasErrors}
        saveErrors={state.saveErrors}
        onSave={onSave}
        onGoBack={onGoBack}
      />
    </Segment>
  );
};

export default CreateEntityScreen;
