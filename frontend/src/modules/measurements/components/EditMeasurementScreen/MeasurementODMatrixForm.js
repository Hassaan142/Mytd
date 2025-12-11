//@flow
import React, { Fragment, memo, useState } from 'react';
import { Divider, Dropdown, Form, Table } from 'semantic-ui-react';
import { T, useTranslators } from 'lib/lioness';
import { DIRECTIONS, DIRECTIONS_READABLE } from 'lib/constants';
import get from 'lodash/get';
import flatten from 'lodash/flatten';
import uniq from 'lodash/uniq';
import includes from 'lodash/includes';
import isEqual from 'lodash/isEqual';

import { ErrorMessage } from 'modules/app/components/StatusMessages';
import {
  FormErrorMessage,
  FormSaveButton,
  FormSuccessMessage,
} from 'modules/app/components/BaseForm';

import type { Measurement, MeasurementDataSet } from 'modules/measurements/typedefs';

type Props = {
  entity: Measurement,
  dataSets: MeasurementDataSet[],
  isLoading: boolean,
  isSaving: boolean,
  isSuccess: boolean,
  hasErrors: boolean,
  saveErrors: any,
  deleteErrors: any,
  onSave: Function,
  onDelete: Function,
  onGoBack: Function,
};

const getOdMatrixErrorMessageContent = (odMatrixError: *) => {
  const errorDirections = DIRECTIONS.map((direction) => direction.toLowerCase()).filter(
    (direction) => !!odMatrixError[direction]
  );
  const error = errorDirections.length ? odMatrixError[errorDirections[0]] : odMatrixError;
  return error[0].message;
};

const MeasurementODMatrixForm = (props: Props) => {
  const { entity = {}, dataSets = [], onSave, isLoading, isSaving, saveErrors } = props;
  const { t } = useTranslators();
  const directions = uniq(flatten(dataSets.map((dataSet) => dataSet.directions || [])));
  const directionsValid = entity.directionsValid;
  const directionNames = entity.directionNames || {};
  const initialOdMatrix = entity.odMatrix || {};
  const initialOdMatrixPedestrian = entity.odMatrixPedestrian || {};
  const directionsPedestrians: string[] = dataSets
    .map((dataSet) => dataSet?.directionsPedestriansCls ?? [])
    .reduce((commonPedestrianDirections, currentPedestrianDirections) => {
      return commonPedestrianDirections.filter((direction) =>
        currentPedestrianDirections?.includes(direction)
      );
    });
  const directionNamesPedestrians = entity.directionNamesPedestriansCls;
  const [odMatrix, setOdMatrix] = useState(initialOdMatrix);
  const [odMatrixPedestrian, setOdMatrixPedestrian] = useState(initialOdMatrixPedestrian);

  return (
    <Form onSubmit={() => onSave({ odMatrix, odMatrixPedestrian })}>
      <FormErrorMessage formProps={props} />
      {saveErrors.odMatrix && (
        <ErrorMessage content={<T>{getOdMatrixErrorMessageContent(saveErrors.odMatrix)}</T>} />
      )}
      <FormSuccessMessage formProps={props} />

      <Fragment>
        <Table basic="very">
          <Table.Header>
            <Table.Row>
              <Table.HeaderCell>
                <T>From</T>
              </Table.HeaderCell>
              <Table.HeaderCell>
                <T>To</T>
              </Table.HeaderCell>
              <Table.HeaderCell>
                #<T>Serial</T>
              </Table.HeaderCell>
              <Table.HeaderCell />
            </Table.Row>
          </Table.Header>
          <Table.Body>
            {(!directions.length || !directionsValid) && (
              <Table.Row>
                <Table.Cell textAlign="center" colSpan="3">
                  <T>No directions available.</T>
                </Table.Cell>
              </Table.Row>
            )}
            {!!directions.length &&
              directionsValid &&
              directions.map((origin, i) => {
                return directions.map((destination, i) => {
                  return (
                    <Table.Row key={`od-${origin}-${destination}`}>
                      <Table.Cell>
                        {directionNames[origin] || DIRECTIONS_READABLE[origin] || origin}
                      </Table.Cell>
                      <Table.Cell>
                        {directionNames[destination] ||
                          DIRECTIONS_READABLE[destination] ||
                          destination}
                      </Table.Cell>
                      <Table.Cell>
                        <Dropdown
                          placeholder={t('Serial')}
                          name="measuringInstrument"
                          options={dataSets
                            .filter(
                              (dataSet) =>
                                includes(dataSet.directions, origin) &&
                                includes(dataSet.directions, destination)
                            )
                            .map((dataSet) => ({
                              key: dataSet.id,
                              text: dataSet.measuringInstrumentSerial,
                              value: dataSet.id,
                            }))}
                          disabled={isLoading || isSaving}
                          value={get(odMatrix, `${origin}.${destination}`, null)}
                          onChange={(e, { value }) =>
                            setOdMatrix({
                              ...odMatrix,
                              [origin]: {
                                ...odMatrix[origin],
                                [destination]: value,
                              },
                            })
                          }
                        />
                      </Table.Cell>
                    </Table.Row>
                  );
                });
              })}

            {!!directionsPedestrians.length &&
              directionsValid &&
              directionsPedestrians.map((origin, i) => {
                return directionsPedestrians.map((destination, i) => {
                  if (
                    !directionNamesPedestrians[origin] ||
                    !directionNamesPedestrians[destination]
                  ) {
                    return null;
                  }

                  return (
                    <Table.Row key={`od-${origin}-${destination}`}>
                      <Table.Cell>{directionNamesPedestrians[origin]}</Table.Cell>
                      <Table.Cell>{directionNamesPedestrians[destination]}</Table.Cell>
                      <Table.Cell>
                        <Dropdown
                          placeholder={t('Serial')}
                          name="measuringInstrument"
                          options={dataSets
                            .filter(
                              (dataSet) =>
                                includes(dataSet.directionsPedestriansCls, origin) &&
                                includes(dataSet.directionsPedestriansCls, destination)
                            )
                            .map((dataSet) => ({
                              key: dataSet.id,
                              text: dataSet.measuringInstrumentSerial,
                              value: dataSet.id,
                            }))}
                          disabled={isLoading || isSaving}
                          value={get(odMatrixPedestrian, `${origin}.${destination}`, null)}
                          onChange={(e, { value }) =>
                            setOdMatrixPedestrian({
                              ...odMatrixPedestrian,
                              [origin]: {
                                ...odMatrixPedestrian[origin],
                                [destination]: value,
                              },
                            })
                          }
                        />
                      </Table.Cell>
                    </Table.Row>
                  );
                });
              })}
          </Table.Body>
        </Table>
      </Fragment>

      <Divider />
      <Form.Field>
        <FormSaveButton
          disabled={
            entity.isMergeValid &&
            isEqual(initialOdMatrixPedestrian, odMatrixPedestrian) &&
            isEqual(initialOdMatrix, odMatrix)
          }
          formProps={props}
          icon={entity.isMergeValid ? 'checkmark' : 'exclamation'}
          negative={!entity.isMergeValid}
        />
      </Form.Field>
    </Form>
  );
};

export default memo(MeasurementODMatrixForm);
