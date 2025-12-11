//@flow
import React, { Fragment } from 'react';
import { T } from 'lib/lioness';
import { Table, Button } from 'semantic-ui-react';

import { useDecodedJwtToken } from 'modules/app/components/Root';
import { BackButton } from 'modules/app/components/Button';
import DeleteButton from 'modules/app/components/Button/DeleteButton';
import type { MeasuringInstrumentConfig } from 'modules/measurements/typedefs';

type Props = {
  measuringInstrumentConfig: MeasuringInstrumentConfig,
  onGoBack: Function,
  onDelete: Function,
};

const ArgosConfigDataTable = ({ measuringInstrumentConfig, onGoBack, onDelete }: Props) => {
  const tokenDecoded = useDecodedJwtToken();
  const isSuperuser = tokenDecoded.isSuperuser;
  const isDistributor = tokenDecoded.isDistributor;
  return (
    <Fragment>
      <Table collapsing basic="very">
        <Table.Body>
          <Table.Row>
            <Table.Cell>
              <T>Username</T>
            </Table.Cell>
            <Table.Cell>{measuringInstrumentConfig.guiUsername}</Table.Cell>
          </Table.Row>
          <Table.Row>
            <Table.Cell>
              <T>Password</T>
            </Table.Cell>
            <Table.Cell>{measuringInstrumentConfig.guiPassword}</Table.Cell>
          </Table.Row>
          {isSuperuser && (
            <Fragment>
              <Table.Row>
                <Table.Cell>
                  <T>Admin Username</T>
                </Table.Cell>
                <Table.Cell>{measuringInstrumentConfig.guiAdminUsername}</Table.Cell>
              </Table.Row>
              <Table.Row>
                <Table.Cell>
                  <T>Admin Password</T>
                </Table.Cell>
                <Table.Cell>{measuringInstrumentConfig.guiAdminPassword}</Table.Cell>
              </Table.Row>
            </Fragment>
          )}
          <Table.Row>
            <Table.Cell>
              <T>Name</T>
            </Table.Cell>
            <Table.Cell>{measuringInstrumentConfig.guiCustomerName}</Table.Cell>
          </Table.Row>
          <Table.Row>
            <Table.Cell>
              <T>Description</T>
            </Table.Cell>
            <Table.Cell>{measuringInstrumentConfig.guiCustomerDescription}</Table.Cell>
          </Table.Row>
          <Table.Row>
            <Table.Cell>
              <T>Distance measurement</T>
            </Table.Cell>
            <Table.Cell>
              {measuringInstrumentConfig.distanceMeasurement ? (
                <span>&#x2714;</span>
              ) : (
                <span>&#x2718;</span>
              )}
            </Table.Cell>
          </Table.Row>
          {(isSuperuser || isDistributor) && (
            <Fragment>
              {isSuperuser && (
              <Table.Row>
                <Table.Cell>
                  <T>Debug mode</T>
                </Table.Cell>
                <Table.Cell>
                  {measuringInstrumentConfig.debugMode ? (
                    <span>&#x2714;</span>
                  ) : (
                    <span>&#x2718;</span>
                  )}
                </Table.Cell>
              </Table.Row>
              )}
              <Table.Row>
                <Table.Cell>
                  <T>Record video</T>
                </Table.Cell>
                <Table.Cell>
                  {measuringInstrumentConfig.recordVideo ? (
                    <span>&#x2714;</span>
                  ) : (
                    <span>&#x2718;</span>
                  )}
                </Table.Cell>
              </Table.Row>
              {measuringInstrumentConfig.recordVideo && (
                <Table.Row>
                  <Table.Cell>
                    <T>Video Quality</T>
                  </Table.Cell>
                  <Table.Cell>{measuringInstrumentConfig.videoQuality}</Table.Cell>
                </Table.Row>
              )}
              <Table.Row>
                <Table.Cell>
                  <T>Battery type</T>
                </Table.Cell>
                <Table.Cell>{measuringInstrumentConfig.batteryType}</Table.Cell>
              </Table.Row>
              <Table.Row>
                <Table.Cell>
                  <T>Battery ta hours</T>
                </Table.Cell>
                <Table.Cell>{measuringInstrumentConfig.batteryTaHours}</Table.Cell>
              </Table.Row>
              <Table.Row>
                <Table.Cell>
                  <T>Battery standby hours</T>
                </Table.Cell>
                <Table.Cell>{measuringInstrumentConfig.batteryStandbyHours}</Table.Cell>
              </Table.Row>
              <Table.Row>
                <Table.Cell>
                  <T>Battery count</T>
                </Table.Cell>
                <Table.Cell>{measuringInstrumentConfig.batteryCount}</Table.Cell>
              </Table.Row>
            </Fragment>
          )}
        </Table.Body>
      </Table>
      <Button
        basic
        positive
        content={<T>Download</T>}
        icon="cloud download"
        labelPosition="left"
        as="a"
        href={measuringInstrumentConfig.file}
        download={measuringInstrumentConfig.file}
        type="button"
      />
      <DeleteButton onDelete={onDelete} />
      <BackButton onGoBack={onGoBack} />
    </Fragment>
  );
};

export default ArgosConfigDataTable;
