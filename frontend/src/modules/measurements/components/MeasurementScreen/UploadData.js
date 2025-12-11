//@flow
import { T, useTranslators } from 'lib/lioness';

import type { ArgosMeasurement } from 'modules/measurements/typedefs';
import React from 'react';
import { Button, Icon, Label, Menu, Popup, Tab, Table } from 'semantic-ui-react';

type Props = {
  measurement: ArgosMeasurement,
  loadingArgos: boolean,
  onArgosExport: Function,
};

const UploadData = (props: Props) => {
  const { t } = useTranslators();
  const { measurement, loadingArgos, onArgosExport } = props;
  const files = {
    argosFile: t('Argos File'),
    modifiedArgosFile: t('Modified Argos File'),
    trackingResultsFile: t('Tracking results'),
    modifiedTrackingResultsFile: t('Modified Tracking results'),
    configurationFile: t('Configuration'),
    modifiedConfigurationFile: t('Modified Configuration'),
    countingResultsFile: t('Track Count Info'),
  };
  const versionFields = {
    uiVersion: t('UI Version'),
    detectorVersion: t('Detector Version'),
    trackingVersion: t('Tracking Version'),
    countingVersion: t('Counting Version'),
  };

  const panes = measurement.dataSets
    .filter((dataSet) => dataSet.upload)
    .map((dataSet) => ({
      menuItem: (
        <Menu.Item key={dataSet.measuringInstrumentSerial}>
          {dataSet.measuringInstrumentSerial}
        </Menu.Item>
      ),
      render: function renderDataSet() {
        return (
          <Tab.Pane>
            <div>
              <Table>
                <Table.Body>
                  <Table.Row>
                    <Table.Cell>
                      <T>Operation mode</T>
                    </Table.Cell>
                    <Table.Cell>
                      <Label color="grey" key="operation_mode">
                        {dataSet.instrumentOperationMode}
                      </Label>
                    </Table.Cell>
                  </Table.Row>
                  {dataSet.uuid && (
                    <Table.Row>
                      <Table.Cell>
                        <T>DataSet UUID</T>
                      </Table.Cell>
                      <Table.Cell>{dataSet.uuid}</Table.Cell>
                    </Table.Row>
                  )}
                  {Object.keys(versionFields).map((fieldKey, i) => {
                    return (
                      <Table.Row key={i}>
                        <Table.Cell>
                          <T>{versionFields[fieldKey]}</T>
                        </Table.Cell>
                        <Table.Cell>
                          {fieldKey in dataSet.upload
                            ? fieldKey === 'countingVersion' && !dataSet.upload[fieldKey]
                              ? dataSet.upload['countingVersionOnUpload']
                              : dataSet.upload[fieldKey]
                            : null}
                        </Table.Cell>
                      </Table.Row>
                    );
                  })}
                  <Table.Row>
                    <Table.Cell>
                      <T>Zip Password</T>
                    </Table.Cell>
                    <Table.Cell>
                      <code>
                        {dataSet.upload.zipPassword.length > 25
                          ? dataSet.upload.zipPassword.substring(0, 25) + '...'
                          : dataSet.upload.zipPassword}
                      </code>
                      {navigator.clipboard && (
                        <Popup
                          content="Copy to clipboard"
                          trigger={
                            <Button
                              style={{ marginLeft: 8 }}
                              icon
                              onClick={() =>
                                navigator.clipboard.writeText(dataSet.upload.zipPassword)
                              }
                            >
                              <Icon name="copy outline" />
                            </Button>
                          }
                        />
                      )}
                    </Table.Cell>
                  </Table.Row>
                  {Object.keys(files).map((key, i) => {
                    return (
                      <Table.Row key={i}>
                        <Table.Cell>
                          <T>{files[key]}</T>
                        </Table.Cell>
                        <Table.Cell>
                          <Button
                            basic
                            positive
                            content={<T>Download</T>}
                            icon="cloud download"
                            labelPosition="left"
                            as="a"
                            href={dataSet.upload[key]}
                            download={dataSet.upload[key]}
                            type="button"
                          />
                        </Table.Cell>
                      </Table.Row>
                    );
                  })}
                </Table.Body>
              </Table>
            </div>
          </Tab.Pane>
        );
      },
    }));

  if (!panes.length) return null;

  return (
    <div style={{ marginTop: 16 }}>
      <h3 style={{ marginLeft: 8 }}>
        <T>Upload data</T>
      </h3>
      <Tab panes={panes} />
    </div>
  );
};

export default UploadData;
