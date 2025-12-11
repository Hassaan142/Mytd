//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { Button, Card, Icon } from 'semantic-ui-react';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';
import type { SWREntity } from 'lib/comms_v2/typeDefs';

type Props = {
  children: React$Node,
  swrEntity: SWREntity,
  errorFallback?: React$Node,
  showLoading?: boolean,
};

const LoadingOrErrorWrapper = (props: Props) => {
  const { children, swrEntity, errorFallback, showLoading = true } = props;

  if (showLoading && swrEntity.isLoading) {
    return <LoadingSpinner />;
  }

  if (swrEntity.isError) {
    if (errorFallback) {
      return errorFallback;
    }
    return (
      <Card>
        <Card.Content>
          <Card.Header>
            <T>There was a problem loading the requested data.</T>
          </Card.Header>
        </Card.Content>
        <Card.Content>
          <T>Do you want to try again?</T>
        </Card.Content>
        <Card.Content>
          <Button fluid primary icon onClick={swrEntity.mutate} labelPosition="left">
            <Icon name="refresh" />
            <T>Try again</T>
          </Button>
        </Card.Content>
      </Card>
    );
  }
  return children || null;
};

export default LoadingOrErrorWrapper;
