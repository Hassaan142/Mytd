//@flow
import React, { Fragment, useEffect, useState, useRef } from 'react';
import { T, useTranslators } from 'lib/lioness';
import { Button, Form, Label, Message } from 'semantic-ui-react';
import { FormLabel, FormSection } from 'modules/app/components/BaseForm';
import type {
  MeasuringInstrument,
  MeasuringInstrumentArgosStatus,
} from 'modules/measurements/typedefs';
import type { JwtToken } from 'typedefs';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import {
  createRMSConnection,
  deprovisionMeasuringInstrument,
} from 'modules/measurements/actionCreators';
import { useToasts } from 'react-toast-notifications';
import { useCrudResponseToasts } from 'modules/app/hooks/crud';
import DeleteButton from 'modules/app/components/Button/DeleteButton';
import CopyPasswordField from 'modules/app/components/CopyPasswordField';
import { RMSConnectInfoType } from 'modules/measurements/typedefs';
import { formatDateReadable } from 'i18n/util';

type Props = {
  measuringInstrument: MeasuringInstrument,
  measuringInstrumentMutate: () => void,
  status: MeasuringInstrumentArgosStatus,
  tokenDecoded: JwtToken,
};

const MeasuringInstrumentArgosStatusInfo = (props: Props) => {
  const { status, tokenDecoded, measuringInstrument, measuringInstrumentMutate } = props;
  const { locale } = useTranslators();
  const isSuperuser = tokenDecoded.isSuperuser;
  const deProvisionAction = useGlobalAction(deprovisionMeasuringInstrument);

  const createRMSConnectionAction = useGlobalAction(createRMSConnection);
  const [creatingRMSConnection, setCreatingRMSConnection] = useState(false);
  const [rmsConnectInfo: RMSConnectInfoType, setRmsConnectInfo] = useState(
    status?.teltonika && status.teltonika
  );
  const [, setRmsConnectExpiryTimeout] = useState(undefined);
  const timeoutRef = useRef(null);

  const addToast = useToasts().addToast;
  const [addCrudSuccessToast, addCrudErrorToast] = useCrudResponseToasts(addToast);

  const onDeProvision = () => {
    deProvisionAction(measuringInstrument.serial, measuringInstrument.instrumentType)
      .then(() => {
        addCrudSuccessToast(<T message={'De-Provision successful.'} />);
        measuringInstrumentMutate();
      })
      .catch(() => {
        addCrudErrorToast(<T message={'De-Provision failed.'} />);
      });
  };
  const onConnectToRMS = () => {
    setCreatingRMSConnection(true);
    createRMSConnectionAction(measuringInstrument.serial)
      .then((response) => {
        console.log(response);
        if (!response.teltonikaRmsConnectUrl) throw new Error('Did not get correct URL');
        setRmsConnectInfo(response);
        window.open(response.teltonikaRmsConnectUrl, '_blank');
      })
      .catch((error) => {
        addCrudErrorToast(error);
      })
      .finally(() => setCreatingRMSConnection(false));
  };

  // Create timeout to re-enable connect button when the expiry of current URL is reached
  useEffect(() => {
    if (!rmsConnectInfo?.teltonikaRmsConnectUrl) return;

    if (timeoutRef.current) {
      clearTimeout(timeoutRef.current);
    }

    const timeUntilExpiry =
      new Date(rmsConnectInfo.teltonikaRmsConnectExpiry).getTime() -
      new Date().getTime() -
      60 * 1000;

    timeoutRef.current = setTimeout(() => {
      setRmsConnectInfo(undefined);
    }, timeUntilExpiry);

    setRmsConnectExpiryTimeout(timeoutRef.current);

    return () => {
      clearTimeout(timeoutRef.current);
    };
  }, [rmsConnectInfo]);

  return (
    <Fragment>
      <FormSection icon="setting" title={<T>Status</T>} />
      {!status ? (
        <Message color="yellow">{<T>The device has not been provisioned yet.</T>}</Message>
      ) : (
        <Fragment>
          <Form.Field inline>
            <FormLabel display={<T>Operation mode</T>} disableMargin />
            <Label color="grey" key="operation_mode">
              {status.operationMode}
            </Label>
          </Form.Field>
          <Form.Field inline>
            <FormLabel display={<T>WiFi SSID</T>} />
            {status.wifiSsid}
          </Form.Field>
          <Form.Field inline>
            <FormLabel display={<T>WiFi password</T>} />
            <CopyPasswordField password={status.wifiPassword} codeStyle={{ marginLeft: '-11px' }} />
          </Form.Field>
          {tokenDecoded.isSuperuser && (
            <Fragment>
              <Form.Field inline>
                <FormLabel display={<T>Jetson version</T>} />
                {status.jetsonVersion}
              </Form.Field>
              <Form.Field inline>
                <FormLabel display={<T>Jetpack version</T>} />
                {status.jetpackVersion}
              </Form.Field>
              {status.systemUserPassword && (
                <Form.Field inline>
                  <FormLabel display={<T>System User Password</T>} />
                  <CopyPasswordField
                    password={status.systemUserPassword}
                    codeStyle={{ marginLeft: '-11px' }}
                  />
                </Form.Field>
              )}
            </Fragment>
          )}
          {status.externalWifiIpAddress && (
            <Fragment>
              <FormSection icon="signal" title={<T>External Wi-Fi Connection</T>} />
              <Form.Field inline>
                <FormLabel display={<T>Connected to WiFi</T>} />
                {status.externalWifiSsid}
              </Form.Field>
              <Form.Field inline>
                <FormLabel display={<T>IP Address</T>} />
                {status.externalWifiIpAddress}
              </Form.Field>
            </Fragment>
          )}
          {status.hasTeltonikaRmsSupport && (
            <>
              <FormSection icon="signal" title={<T>Teltonika RMS</T>} />
              {tokenDecoded.isSuperuser && (
                <Form.Field inline>
                  <FormLabel display={<T>RMS Password</T>} />
                  <CopyPasswordField
                    password={status.teltonika?.teltonikaRmsPassword}
                    codeStyle={{ marginLeft: '-11px' }}
                  />
                </Form.Field>
              )}

              <Form.Field inline>
                <FormLabel display={<T>Connection To RMS</T>} />
                {rmsConnectInfo?.teltonikaRmsConnectUrl ? (
                  <>
                    <T>Connected</T>
                    <Button
                      icon={'external'}
                      type={'button'}
                      positive
                      as={'a'}
                      href={rmsConnectInfo.teltonikaRmsConnectUrl}
                      target={'_blank'}
                      style={{ marginLeft: 4, padding: 8 }}
                    />
                  </>
                ) : (
                  <T>Not Connected</T>
                )}
              </Form.Field>
              <Form.Field inline>
                <FormLabel display={<T>Connection Open Until</T>} />
                {rmsConnectInfo?.teltonikaRmsConnectUrl ? (
                  <>
                    <T>
                      {formatDateReadable(
                        new Date(rmsConnectInfo.teltonikaRmsConnectExpiry),
                        locale,
                        true
                      )}
                    </T>
                  </>
                ) : (
                  <T>Not Connected</T>
                )}
              </Form.Field>
              <Button
                icon="tv"
                type={'button'}
                color={rmsConnectInfo?.teltonikaRmsConnectUrl ? 'grey' : 'green'}
                labelPosition="left"
                content={<T>Connect</T>}
                loading={creatingRMSConnection}
                disabled={!!rmsConnectInfo?.teltonikaRmsConnectUrl}
                onClick={onConnectToRMS}
              />
            </>
          )}

          {isSuperuser && (
            <Fragment>
              <FormSection icon="user plus" title={<T>Provisioning Details</T>} />
              {status.defaultGuiAdminPassword && (
                <Fragment>
                  <Form.Field inline>
                    <FormLabel display={<T>Initial GUI Admin User</T>} minWidth={175} />
                    {status.defaultGuiAdminUsername}
                  </Form.Field>
                  <Form.Field inline>
                    <FormLabel display={<T>Initial GUI Admin Password</T>} minWidth={175} />
                    <CopyPasswordField
                      password={status.defaultGuiAdminPassword}
                      codeStyle={{ marginLeft: '-11px' }}
                    />
                  </Form.Field>
                  <DeleteButton onDelete={onDeProvision} content={<T>De-Provision</T>} />
                </Fragment>
              )}
            </Fragment>
          )}
        </Fragment>
      )}
    </Fragment>
  );
};

export default MeasuringInstrumentArgosStatusInfo;
