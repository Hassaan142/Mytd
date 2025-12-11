//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { Link } from 'react-router-dom';
import { Message } from 'semantic-ui-react';

const NotFound = () => {
  return (
    <Message style={{ margin: 20 }}>
      <h1>
        <T>Page not found</T>
      </h1>
      <T>The desired page does not exist</T>
      <p>
        <Link to="/">
          <T>Back to start page</T>
        </Link>
      </p>
    </Message>
  );
};

export default NotFound;
