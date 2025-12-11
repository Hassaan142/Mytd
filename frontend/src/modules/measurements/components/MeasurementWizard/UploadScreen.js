//@flow
import React, { useCallback } from 'react';
import './styles.css';
import MeasurementUploadData from './MeasurementUplodData';
import type { Measurement } from 'modules/measurements/typedefs';
import TusUploader from 'modules/measurements/components/TusUploader';

type Props = {
  measurement: Measurement,
  validatedFileResults: Function,
  setValidatedFileResults: Function,
  uploadState: Object,
  setUploadState: Function,
  uploadStateTemplate: Object,
  setError: Function,
  setErrorFiles: Function,
};

const UploadScreen = (props: Props) => {
  const {
    measurement,
    setValidatedFileResults,
    uploadState,
    setUploadState,
    uploadStateTemplate,
    setError,
    setErrorFiles,
  } = props;

  const onUpload = useCallback(
    results => {
      setUploadState(uploadStateTemplate);
      setValidatedFileResults(prev => [...prev, ...results]);
      setError(undefined);
      setErrorFiles([]);
    },
    [setError, setErrorFiles, setUploadState, setValidatedFileResults, uploadStateTemplate]
  );

  const onCancel = useCallback(() => {
    setValidatedFileResults([]);
    setUploadState(s => ({ ...s, cancel: false }));
  }, [setUploadState, setValidatedFileResults]);

  return (
    <div style={{ flexGrow: 1 }}>
      {measurement.id && <MeasurementUploadData measurement={measurement} />}
      <>
        <TusUploader onUpload={onUpload} onCancel={onCancel} status={uploadState} />
      </>
    </div>
  );
};

export default UploadScreen;
