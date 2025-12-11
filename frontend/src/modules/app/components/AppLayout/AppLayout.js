//@flow
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import * as actionCreators from 'modules/auth/actionCreators';
import { setAccessToken } from 'modules/auth/workflow';
import { useDispatch } from 'react-redux';
import { Outlet } from 'react-router-dom';
import { ToastProvider } from 'react-toast-notifications';
import LoadingOrErrorWrapper from '../LoadingOrErrorWrapper';
import LoadingError from './LoadingError';
import { Container } from './Styled';
import Navigation from './Navigation';

export type Props = {
  location: { pathname: string },
  children: React$Node,
};

const AppLayout = (props: Props) => {
  const { children } = props;

  const tokenDecoded = useDecodedJwtToken();

  const res = actionCreators.getUser(tokenDecoded.userId);
  const userEntity = useGlobalSWR(res);
  const dispatch = useDispatch();

  const onReloadApp = () => {
    setAccessToken('', dispatch);
    window.location.reload();
  };

  return (
    <Container>
      <LoadingOrErrorWrapper
        showLoading={false}
        swrEntity={userEntity}
        errorFallback={<LoadingError onReloadApp={onReloadApp} />}
      >
        <Navigation tokenDecoded={tokenDecoded} userEntity={userEntity} />
        <div style={{ position: 'relative' }}>
          <ToastProvider>
            {children}
            <Outlet />
          </ToastProvider>
        </div>
      </LoadingOrErrorWrapper>
    </Container>
  );
};

export default AppLayout;
