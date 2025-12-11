//@flow
import { useEffect, useReducer, useCallback } from 'react';
import { apiClient } from 'store';

export type FileUploadState = {
  file: *,
  uploading: boolean,
  uploadError: boolean,
  response: {},
  url: string,
  uploaded: boolean,
  aborted: boolean,
  method: string,
  resetting: boolean,
  reset: boolean,
  resetError: boolean,
};

const initialState: FileUploadState = {
  file: null,
  uploading: false,
  uploadError: false,
  response: {},
  url: '',
  uploaded: false,
  aborted: false,
  method: 'post',
  resetting: false,
  reset: false,
  resetError: false,
};

const reducer = (state: FileUploadState, action: *) => {
  switch (action.type) {
    case 'upload':
    case 'resetting':
      return {
        ...state,
        file: action.type === 'upload' ? action.files[0] : null,
        url: action.url,
        uploading: action.type === 'upload',
        uploaded: false,
        reset: false,
        resetting: action.type === 'resetting',
        uploadError: false,
        resetError: false,
        aborted: false,
        method: action.method || 'post',
      };
    case 'error':
      return {
        ...state,
        uploading: false,
        resetting: false,
        uploadError: state.uploading,
        resetError: state.resetting,
        response: action.response,
      };
    case 'uploaded':
      return { ...state, uploading: false, uploaded: true, response: action.response };
    case 'reset':
      return { ...initialState, reset: true, response: action.response };
    case 'aborted':
      return { ...state, uploading: false, aborted: true };
    default:
      return state;
  }
};

const useUploadFileHandler = (addPreview: boolean = false) => {
  const [state, dispatch] = useReducer(reducer, initialState);

  const onUpload = useCallback(
    (acceptedFiles: Array<*>, url: string, method: string = 'post') => {
      if (!acceptedFiles.length) {
        return;
      }
      const files = addPreview
        ? acceptedFiles.map(file =>
            Object.assign(file, {
              preview: URL.createObjectURL(file),
            })
          )
        : acceptedFiles;
      dispatch({ type: 'upload', files, url, method });
    },
    [addPreview]
  );

  const onResetState = useCallback((url: string, method: string = 'delete') => {
    dispatch({ type: 'resetting', url: typeof url === 'string' ? url : null, method });
  }, []);

  useEffect(() => {
    if (state.resetting) {
      state.method && state.url
        ? apiClient
            .delete(state.url, state.method)
            .then(response => {
              dispatch({ type: 'reset', response });
            })
            .catch(response => {
              response.name === 'AbortError'
                ? dispatch({ type: 'aborted' })
                : dispatch({ type: 'error', response });
            })
        : dispatch({ type: 'reset', response: null });
      return;
    }

    if (!state.uploading || !state.file || !state.url) {
      return;
    }
    const measurementUploadFileAbortController = new window.AbortController();
    apiClient
      .upload(state.file, state.url, state.method, {
        signal: measurementUploadFileAbortController.signal,
      })
      .then(response => {
        dispatch({ type: 'uploaded', response });
      })
      .catch(response => {
        response.name === 'AbortError'
          ? dispatch({ type: 'aborted' })
          : dispatch({ type: 'error', response });
      });

    return () => {
      measurementUploadFileAbortController.abort();
      addPreview && URL.revokeObjectURL(state.file.preview);
    };
  }, [state.uploading, state.file, state.url, state.method, state.resetting, addPreview]);

  return {
    ...state,
    onUpload,
    onResetState,
  };
};

export default useUploadFileHandler;
