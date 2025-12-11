//@flow
import React, { useEffect } from 'react';
import Uppy from '@uppy/core';
import Tus from '@uppy/tus';
import { Dashboard, useUppy } from '@uppy/react';
import storageService from 'lib/storageService';
import { getDashboardTexts } from './locales';
import config from 'config';
import { apiClient } from 'store';

type Props = {
  status: any,
  onUpload: any => void,
  onCancel: Function,
};

const TusUploader = ({ status, onUpload, onCancel }: Props) => {
  const uppy = useUppy(() => {
    return new Uppy({
      debug: false,
      autoProceed: true,
      allowMultipleUploads: true,
      restrictions: {
        maxFileSize: 2 * 1024 * 1024 * 1024,
        maxNumberOfFiles: 2,
        minNumberOfFiles: 1,
        allowedFileTypes: ['.argos'],
      },
    })
      .use(Tus, { endpoint: config.system.fileUploadRoot, headers: apiClient.getAuthHeaders() })
      .on('complete', result => {
        const promises = result.successful.map(file => {
          return new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onerror = reject;
            reader.onload = event => {
              const isValidFile = validateArgosFileContent(event.target.result);
              resolve({
                file: {
                  fileId: file.uploadURL.split('/').pop(),
                  ...file,
                },
                isValidFile: isValidFile,
              });
            };
            reader.readAsText(file.data.slice(0, 2000));
          });
        });

        Promise.all(promises).then(results => {
          onUpload(results);
        });
      })
      .on('cancel-all', () => onCancel());
  }, []);

  useEffect(() => {
    if (status.cancel) {
      uppy.cancelAll();
    }
  }, [status.cancel, uppy]);

  return (
    <div>
      <Dashboard
        uppy={uppy}
        width="100%"
        inline={true}
        showLinkToFileUploadResult={false}
        proudlyDisplayPoweredByUppy={false}
        showProgressDetails={true}
        locale={{ strings: getDashboardTexts(storageService.get('language')) }}
        doneButtonHandler={null}
        disabled={status.pending}
      />
    </div>
  );
};

const ZIP_FILE_SIGNATURE = 'PK\x03\x04';

const validateArgosFileContent = (content: string): boolean => {
  const argosHdr = content.substr(0, content.indexOf(ZIP_FILE_SIGNATURE));
  if (!argosHdr) {
    return false;
  }
  const keys = new Set(argosHdr.split('\n').map(line => line.split(':')[0]));
  return !(!keys.has('time') || !keys.has('serial') || !keys.has('key'));
};

export default TusUploader;
