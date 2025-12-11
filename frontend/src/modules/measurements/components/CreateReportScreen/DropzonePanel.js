//@flow
import React, { Fragment } from 'react';
import { T, useTranslators } from 'lib/lioness';
import { useDropzone } from 'react-dropzone';
import { Button } from 'semantic-ui-react';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';
import 'modules/app/components/Dropzone/styles.css';
import { DropzoneWrapper, DropzoneLeft, DropzoneRight, Preview } from './Styled';

type Props = {
  isUploading: boolean,
  disabled: boolean,
  previewUri?: string,
  onUpload: Function,
  onRemoveLogo: Function,
};

export const DropzonePanel = (props: Props) => {
  const { isUploading, onUpload, onRemoveLogo, previewUri, disabled } = props;
  const { getRootProps, getInputProps } = useDropzone({
    accept: {
      'image/*': ['.jpeg', '.jpg', '.png'],
    },
    onDrop: onUpload,
    disabled,
  });
  const { t } = useTranslators();

  return (
    <DropzoneWrapper>
      <DropzoneLeft>{t('Upload logo file')}</DropzoneLeft>
      <DropzoneRight>
        {isUploading ? (
          <LoadingSpinner />
        ) : (
          <Fragment>
            <div {...getRootProps({ className: 'dropzone' })}>
              <input {...getInputProps()} />
              <T>Drop file or click to select</T>
            </div>
            {previewUri && (
              <Fragment>
                <Preview>
                  <img height="100" alt={t('Logo')} src={previewUri} />
                </Preview>
                {!disabled && (
                  <Button
                    basic
                    negative
                    icon="trash"
                    content={t('Remove logo')}
                    onClick={onRemoveLogo}
                  />
                )}
              </Fragment>
            )}
          </Fragment>
        )}
      </DropzoneRight>
    </DropzoneWrapper>
  );
};

export default DropzonePanel;
