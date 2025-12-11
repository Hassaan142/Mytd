//@flow
import React, { useCallback, useEffect, useState } from 'react';
import get from 'lodash/get';
import isEmpty from 'lodash/isEmpty';
import { Message, Loader, Header, Segment } from 'semantic-ui-react';
import { T, useTranslators } from 'lib/lioness';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import { useUploadFileHandler } from 'modules/app/hooks';
import { getConfiguration, getUser } from 'modules/auth/actionCreators';
import * as actionCreators from 'modules/measurements/actionCreators';
import { FormSection } from 'modules/app/components/BaseForm';
import Form from './Form';
import DropzonePanel from './DropzonePanel';
import DownloadReport from './DownloadReport';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { getFileFromUrl } from 'modules/app/util';
import { useParams } from 'react-router-dom';
import { useDispatch } from 'react-redux';
import { push } from 'connected-react-router';

const CreateReportScreen = () => {
  const stateTemplate = {
    createResponse: undefined,
    pending: false,
  };
  const { id, instrumentType } = useParams();
  const [createReportState, setCreateReportState] = useState(stateTemplate);
  const tokenDecoded = useDecodedJwtToken();
  const measurementEntity = useGlobalSWR(actionCreators.getMeasurement(id, instrumentType));
  const measuringSitesEntity = useGlobalSWR(actionCreators.getMeasuringSitesForMeasurement(id));
  const userEntity = useGlobalSWR(getUser(tokenDecoded.userId));
  const organizationLogoUrl =
    userEntity.data && userEntity.data.organization.logo
      ? userEntity.data.organization.logo.url
      : null;

  const clearStateStatus = () => {
    setCreateReportState(stateTemplate);
  };

  const configurationEntity = useGlobalSWR(getConfiguration());
  const configuration = configurationEntity.data || {};

  const {
    file,
    uploading,
    uploadError,
    response: uploadResponse,
    onUpload,
    onResetState: onResetUploadState,
  } = useUploadFileHandler(true);

  const dispatch = useDispatch();
  const { t } = useTranslators();
  const createReport = useGlobalAction(actionCreators.createReport);
  const onSave = (values: *) => {
    clearStateStatus();
    setCreateReportState({ ...createReportState, pending: true });
    createReport(id, instrumentType, {
      ...values,
      ...(uploadResponse ? { authorLogoKey: uploadResponse.key } : {}),
    })
      .then((response) => {
        setCreateReportState({
          ...createReportState,
          pending: false,
          createResponse: response,
          createError: isEmpty(response)
            ? {
                code: 'empty',
                message: t(
                  'No data available to generate the report. Please make sure the measurement has data and that your filter settings are correct.'
                ),
              }
            : {},
        });
      })
      .catch((response) => {
        setCreateReportState({ ...createReportState, pending: false, createError: response });
      });
  };

  const uploadLogo = useCallback(
    (acceptedFiles: Array<*>) => {
      onUpload(acceptedFiles, '/reporting/reports/upload/logo/', 'put');
    },
    [onUpload]
  );

  useEffect(() => {
    if (!organizationLogoUrl) return;
    getFileFromUrl(organizationLogoUrl).then((f) => {
      uploadLogo([f]);
    });
  }, [organizationLogoUrl, uploadLogo]);

  const onCloseModal = () => clearStateStatus();

  const pdfUrl = get(createReportState, 'createResponse.reportFile');

  const onGoBack = () => dispatch(push(`/measurements/${instrumentType}/${id}`));

  return (
    <LoadingOrErrorWrapper swrEntity={configurationEntity} showLoading={false}>
      <Segment basic>
        <div style={{ marginBottom: 24 }}>
          <LoadingOrErrorWrapper swrEntity={measuringSitesEntity} showLoading={false}>
            <Header style={{ marginBottom: 4 }}>
              <span>
                <T>Create report</T>:{' '}
                {measuringSitesEntity.isLoading ? (
                  <Loader active size="tiny" inline />
                ) : measuringSitesEntity.data && measuringSitesEntity.data[0] ? (
                  measuringSitesEntity.data[0].name
                ) : (
                  <T>No measuring site available</T>
                )}
              </span>
            </Header>
          </LoadingOrErrorWrapper>
        </div>

        <DownloadReport
          isOpen={!!createReportState.createResponse && !isEmpty(createReportState.createResponse)}
          onClose={onCloseModal}
          url={pdfUrl}
        />

        {uploadError && (
          <Message
            color="red"
            content={<T>Could not upload file. Please ensure it is a valid image file.</T>}
          />
        )}
        <FormSection icon="file image outline" title={<T>Logo image</T>} leadingDivider={false} />
        <DropzonePanel
          disabled={uploading || createReportState.pending}
          isUploading={uploading}
          previewUri={file && file.preview}
          onUpload={uploadLogo}
          onRemoveLogo={onResetUploadState}
        />

        <LoadingOrErrorWrapper swrEntity={measurementEntity} showLoading={false}>
          <LoadingOrErrorWrapper swrEntity={userEntity} showLoading={false}>
            <Form
              isLoading={measurementEntity.isLoading || userEntity.isLoading}
              isSaving={createReportState.pending}
              hasErrors={Object.keys(createReportState.createError || {}).length > 0}
              saveErrors={createReportState.createError || {}}
              user={userEntity.data}
              configuration={configuration}
              isLoadingConfiguration={configurationEntity.isLoading}
              measuringSite={measuringSitesEntity.data}
              measurement={measurementEntity.data}
              onGoBack={onGoBack}
              onSave={onSave}
            />
          </LoadingOrErrorWrapper>
        </LoadingOrErrorWrapper>
      </Segment>
    </LoadingOrErrorWrapper>
  );
};

export default CreateReportScreen;
