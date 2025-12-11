//@flow
import React, { useState } from 'react';
import { useDispatch } from 'react-redux';
import { T } from 'lib/lioness';
import { Header, Segment, Button } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import * as actionCreators from 'modules/measurements/actionCreators';
import MeasuringInstrumentsTable from 'modules/measurements/components/MeasuringInstrumentsTable';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import { apiClient } from '../../../../store';
import storageService from '../../../../lib/storageService';

const MeasuringInstrumentListScreen = () => {
  const tokenDecoded = useDecodedJwtToken();
  const dispatch = useDispatch();
  const instrumentCollectionEntity = useGlobalSWR(actionCreators.getMeasuringInstruments());

  const onGotoMeasuringInstrument = (serial: string, instrumentType: string) =>
    dispatch(push(`/measuring-instruments/${instrumentType}/edit/${serial}`));
  const onGoToCreateMeasuringInstrument = () => dispatch(push(`/measuring-instruments/new`));

  const [isLoadingCsv, setIsLoadingCsv] = useState(false);
  apiClient.setAccessToken(storageService.get('token'));

  const onCsvExport = async () => {
    setIsLoadingCsv(true);

    const url = '/measuring/measuring-instruments/csv-export/';
    try {
      const response = await apiClient.get(url, { headers: { Accept: 'text/csv' } });

      if (response.fileUrl) {
        window.location.href = response.fileUrl;
      } else {
        console.error('File URL not found in the response');
      }
    } catch (error) {
      console.error('Error downloading CSV:', error);
    } finally {
      setIsLoadingCsv(false);
    }
  };

  return (
    <Segment basic>
      <Header>
        <T>Measuring instruments</T>
      </Header>
      {tokenDecoded.isSuperuser && (
        <>
          <Button
            basic
            icon="plus"
            content={<T>Create new instrument</T>}
            onClick={onGoToCreateMeasuringInstrument}
          />
          <Button
            basic
            icon="download"
            content={<T>Download as CSV</T>}
            onClick={onCsvExport}
            loading={isLoadingCsv}
            disabled={isLoadingCsv}
          />
        </>
      )}
      <LoadingOrErrorWrapper swrEntity={instrumentCollectionEntity}>
        <MeasuringInstrumentsTable
          measuringInstruments={instrumentCollectionEntity.data}
          onGotoMeasuringInstrument={onGotoMeasuringInstrument}
          tokenDecoded={tokenDecoded}
        />
      </LoadingOrErrorWrapper>
    </Segment>
  );
};

export default MeasuringInstrumentListScreen;
