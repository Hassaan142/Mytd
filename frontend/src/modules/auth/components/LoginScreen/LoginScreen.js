//@flow
import React, { Fragment, useState } from 'react';
import { useDispatch } from 'react-redux';
import { Link } from 'react-router-dom';
import { T } from 'lib/lioness';
import { Row } from './Styled';
import { Form } from './Form';
import * as authActionCreators from 'modules/auth/actionCreators';
import LanguageChooser from 'modules/app/components/LanguageChooser';
import { apiCaller } from 'lib/comms_v2/apiCaller';
import { retrievedTokenPair } from 'modules/auth/workflow';
import { useSWRConfig } from 'swr';

const LoginScreen = () => {
  const dispatch = useDispatch();
  const [tokenStatus, setTokenStatus] = useState({});
  const { cache: swrCache } = useSWRConfig();

  const onLogin = (username: string, password: string) => {
    const loginAction = authActionCreators.login(username, password);
    setTokenStatus({
      pending: true,
      ...tokenStatus,
    });

    // Make the api call
    apiCaller(loginAction)
      .then(response => {
        return retrievedTokenPair(response.access, response.refresh, dispatch, swrCache);
      })
      .catch(response => {
        // Set error object in status
        setTokenStatus({
          pending: false,
          error: response,
        });
      });
  };

  return (
    <Fragment>
      <Form tokenStatus={tokenStatus} onLogin={onLogin} />
      <Row>
        <Link to="/auth/resetPassword">
          <T>Forgot password?</T>
        </Link>
      </Row>
      <Row>
        <LanguageChooser />
      </Row>
    </Fragment>
  );
};

export default LoginScreen;
