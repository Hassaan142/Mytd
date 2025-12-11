//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { Button, SemanticShorthandContent } from 'semantic-ui-react';

type Props = {
  content?: SemanticShorthandContent,
  onSave?: Function,
};

const SaveButton = (props: Props) => {
  const { content, onSave, ...rest } = props;
  return (
    <Button
      basic
      positive
      content={content || <T>Save</T>}
      icon="checkmark"
      labelPosition="left"
      {...rest}
    />
  );
};

export default SaveButton;
