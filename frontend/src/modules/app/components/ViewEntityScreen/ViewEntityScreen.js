//@flow
import React, { type Node } from 'react';
import { useDispatch } from 'react-redux';
import { Segment } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import EditEntityHeader from 'modules/app/components/EditEntityHeader';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import type { CrudAction } from 'lib/comms_v2/typeDefs';

export type Props = {
  id: any,
  model: string,
  modelName: Node,
  getSubTitle: (*) => string,
  DisplayComponent: *,
  getAction: any => CrudAction<*>,
  backUrl: string,
};

const ViewEntityScreen = (props: Props) => {
  const {
    id,
    model,
    modelName,
    getSubTitle,
    DisplayComponent,
    getAction,
    backUrl,
    ...rest
  } = props;

  const dispatch = useDispatch();
  const swrEntity = useGlobalSWR(getAction(id));
  const onGoBack = () => dispatch(push(backUrl));
  const subTitle = getSubTitle(swrEntity.data);
  const isLoading = swrEntity.isLoading;

  return (
    <Segment basic>
      <LoadingOrErrorWrapper swrEntity={swrEntity} showLoading={true}>
        <EditEntityHeader modelName={modelName} title={subTitle} isLoading={!subTitle} />
        <DisplayComponent
          {...rest}
          id={id}
          isLoading={isLoading}
          entity={swrEntity.data}
          onGoBack={onGoBack}
        />
      </LoadingOrErrorWrapper>
    </Segment>
  );
};

export default ViewEntityScreen;
