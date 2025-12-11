//@flow
import React, { type Node } from 'react';
import { Header, Loader } from 'semantic-ui-react';
import type { SemanticShorthandContent } from 'semantic-ui-react';
import { T } from 'lib/lioness';

export type Props = {
  modelName: Node,
  title?: SemanticShorthandContent,
  isLoading?: boolean,
};

const EditEntityHeader = ({ modelName, title, isLoading = false }: Props) => (
  <div style={{ marginBottom: 24 }}>
    <Header style={{ marginBottom: 4 }}>
      {isLoading ? (
        <Loader active size="tiny" inline />
      ) : title ? (
        title
      ) : (
        <span>
          <T>Create new</T>
        </span>
      )}
    </Header>
    {modelName}
  </div>
);

export default EditEntityHeader;
