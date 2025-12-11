// @flow
import useSWR from 'swr';
import { SWREntity } from './typeDefs';
import type { CrudAction } from './typeDefs';

export const useGlobalSWR = (action: CrudAction, fallbackData?: any): SWREntity => {
  const { data, error, mutate, isValidating, isLoading } = useSWR(action);

  return {
    data: !data && fallbackData ? fallbackData : data,
    isLoading: (!error && !data) || isValidating || isLoading,
    isError: error,
    mutate: mutate,
    isSWR: true,
  };
};
