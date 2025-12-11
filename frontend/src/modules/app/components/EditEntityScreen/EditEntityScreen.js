//@flow
import React, { type Node, useState } from 'react';
import { useDispatch } from 'react-redux';
import { useToasts } from 'react-toast-notifications';
import { Segment } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import EditEntityHeader from 'modules/app/components/EditEntityHeader';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { useCrudResponseToasts } from 'modules/app/hooks/crud';
import LoadingOrErrorWrapper from '../LoadingOrErrorWrapper';
import type { CrudAction } from 'lib/comms_v2/typeDefs';
import { isEmpty } from 'lodash';

export type Props = {
  id: any,
  model: string,
  modelName: Node,
  getSubTitle?: (*) => string,
  FormComponent: *,
  getAction: any => CrudAction<*>,
  updateAction: (any, any) => CrudAction<*>,
  deleteAction: any => CrudAction<*>,
  getOnDeleteToastContent?: (any, any, boolean) => Node,
  onGetDeleteRedirectUrl?: ({}) => string,
  onUpdateResponse?: (*, boolean) => void,
  backUrl: string,
  showHeader?: boolean,
  afterDeleteSuccessful?: number => void,
};

const EditEntityScreen = (props: Props) => {
  const {
    id,
    model,
    modelName,
    getSubTitle,
    FormComponent,
    getAction,
    updateAction,
    deleteAction,
    getOnDeleteToastContent,
    onGetDeleteRedirectUrl,
    onUpdateResponse,
    backUrl,
    showHeader = true,
    afterDeleteSuccessful,
    ...rest
  } = props;

  const [state, setState] = useState({
    isSaveSuccess: false,
    isSaving: false,
    saveErrors: {},
    deleteErrors: {},
  });

  const dispatch = useDispatch();
  const addToast = useToasts().addToast;
  const [addCrudSuccessToast, addCrudErrorToast] = useCrudResponseToasts(addToast);

  const entity = useGlobalSWR(getAction(id));
  const crudUpdate = useGlobalAction(updateAction);
  const crudDelete = useGlobalAction(deleteAction);

  const onSave = (values: *) => {
    // Update state variables before starting save
    setState({ ...state, isSaving: true });
    crudUpdate(id, values)
      .then(response => {
        onUpdateResponse && onUpdateResponse(response);
        // Revalidate swr entity
        entity.mutate();
        // Update component state after save complete
        setState({ ...state, isSaveSuccess: true, isSaving: false, saveErrors: {} });
      })
      .catch(response => {
        setState({
          ...state,
          isSaveSuccess: false,
          isSaving: false,
          saveErrors: isEmpty(response) ? [response] : response,
        });
        addCrudErrorToast(response, 'Could not update.');
      });
  };
  const onDelete = () => {
    // Update state variables before starting save
    setState({ ...state, isSaving: true });
    crudDelete(id)
      .then(response => {
        addCrudSuccessToast(getOnDeleteToastContent(entity.data, response, false));
        // Update component state after save complete
        setState({ ...state, isSaving: false, deleteErrors: {} });
        afterDeleteSuccessful && afterDeleteSuccessful(id);
      })
      .then(response => {
        dispatch(push(onGetDeleteRedirectUrl(response)));
      })
      .catch(response => {
        addCrudErrorToast(getOnDeleteToastContent(entity.data, response, true));
        setState({
          ...state,
          isSaving: false,
          deleteErrors: isEmpty(response) ? [response] : response,
        });
      });
  };
  const onGoBack = () => dispatch(push(backUrl));
  const subTitle = showHeader ? getSubTitle(entity.data) : null;
  const isLoading = entity.isLoading;
  const hasErrors = Object.keys(state.saveErrors).length > 0;

  return (
    <Segment basic>
      <LoadingOrErrorWrapper swrEntity={entity} showLoading={false}>
        {showHeader && (
          <EditEntityHeader modelName={modelName} title={subTitle} isLoading={!subTitle} />
        )}
        <FormComponent
          {...rest}
          id={id}
          isSaving={state.isSaving}
          isLoading={isLoading}
          isSuccess={state.isSaveSuccess}
          hasErrors={hasErrors}
          saveErrors={state.saveErrors}
          deleteErrors={state.deleteErrors}
          entity={entity.data}
          entityMutate={entity.mutate}
          onSave={onSave}
          onDelete={onDelete}
          onGoBack={onGoBack}
        />
      </LoadingOrErrorWrapper>
    </Segment>
  );
};

export default EditEntityScreen;
