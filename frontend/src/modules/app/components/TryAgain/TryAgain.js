//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { Button, Card, Icon } from 'semantic-ui-react';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';

type Props = {
  children: React$Node,
  isLoading: boolean,
  isError: boolean,
  onTryAgain: Function,
  errorFallback?: React$Node,
};

const TryAgain = (props: Props) => {
  const { children, isError, isLoading, onTryAgain, errorFallback } = props;

  if (isLoading) {
    return <LoadingSpinner />;
  }

  if (isError) {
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
          <Button fluid primary icon onClick={onTryAgain} labelPosition="left">
            <Icon name="refresh" />
            <T>Try again</T>
          </Button>
        </Card.Content>
      </Card>
    );
  }
  return children || null;
};

export default TryAgain;
