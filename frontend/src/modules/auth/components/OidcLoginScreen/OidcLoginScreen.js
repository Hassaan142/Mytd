//@flow
import { useEffect } from 'react';
import { useLocation, useParams } from 'react-router-dom';
import { useDispatch } from 'react-redux';
import * as authActionCreators from 'modules/auth/actionCreators';
import { apiCaller } from 'lib/comms_v2/apiCaller';
import { retrievedTokenPair } from 'modules/auth/workflow';
import { useSWRConfig } from 'swr';
import { push } from 'connected-react-router';

const OidcLoginScreen = () => {
  const { oidc_provider_id } = useParams();
  const location = useLocation();
  const dispatch = useDispatch();
  const { cache: swrCache } = useSWRConfig();

  useEffect(() => {
    const redirectUri = `${window.location.origin}${location.pathname}${location.search}`;
    const loginOidcAction = authActionCreators.loginOidc(oidc_provider_id, redirectUri);

    const fetchToken = async () => {
      apiCaller(loginOidcAction)
        .then((response) => {
          retrievedTokenPair(response.access, response.refresh, dispatch, swrCache);
        })
        .catch((response) => {
          console.log(response);
          dispatch(push('/auth/login'));
        });
    };

    fetchToken().then((r) => {});
  }, [location.search, location.pathname, dispatch, swrCache, oidc_provider_id]);

  return null;
};

export default OidcLoginScreen;
