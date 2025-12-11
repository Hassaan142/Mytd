//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { Button, Header } from 'semantic-ui-react';

type Props = {
  onGoBack: Function,
};

const Navigation = (props: Props) => {
  const { onGoBack } = props;
  return (
    <Header>
      <Button basic icon="arrow left" content={<T>Back to the map</T>} onClick={onGoBack} />
    </Header>
  );
};

export default Navigation;
