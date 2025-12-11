//@flow
import { bindActionCreators, Dispatch } from 'redux';
import { useMemo } from 'react';
import { goBack, push, routerActions } from 'connected-react-router';
import { useLastLocation } from '../components/Root/lastLocationContext';

export const useRouter = (dispatch: Dispatch) => {
  return useMemo(() => {
    return bindActionCreators(routerActions, dispatch);
  }, [dispatch]);
};

export const useGoBack = (dispatch: Dispatch) => {
  const lastLocation = useLastLocation();
  return () => dispatch(lastLocation ? goBack() : push('/'));
};
