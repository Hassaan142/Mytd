//@flow
import React, { useEffect, useState } from 'react';
import {
  Checkbox,
  Form,
  Header,
  Modal,
  Segment,
  SemanticShorthandContent,
  Table,
} from 'semantic-ui-react';
import { T, useTranslators } from 'lib/lioness';
import * as i18nUtil from 'i18n/util';
import get from 'lodash/get';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import { FormBackButton, FormField, FormSaveButton } from 'modules/app/components/BaseForm';
import { useSemanticUIFormik } from 'modules/app/hooks/forms';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { updateInvoices as updatedInvoicesAction } from 'modules/billing/actionCreators';
import { useToasts } from 'react-toast-notifications';
import { useCrudResponseToasts } from 'modules/app/hooks/crud';
import sortBy from 'lodash/sortBy';
import './styles.css';

type Props = {
  data: Array,
  selectedRows: Array<number>,
  onChangeCheckboxFunctionGenerator: number => void,
  updateModalActive: boolean,
  setUpdateModalActive: boolean => void,
  setForceUpdate: Function,
};

const columnSort = {
  serial: obj => parseInt(get(obj, 'serial', '').replace(/\D/g, '')),
  totalHours: obj => parseInt(get(obj, 'totalHours', '')),
  price: obj => parseInt(get(obj, 'price', '')),
  createdAt: obj => new Date(get(obj, 'createdAt', '')),
  dataStart: obj => new Date(get(obj, 'dataStart', '')),
  dataEnd: obj => new Date(get(obj, 'dataEnd', '')),
};

const InvoicesTable = (props: Props) => {
  const {
    data,
    selectedRows = [],
    onChangeCheckboxFunctionGenerator,
    updateModalActive = false,
    setUpdateModalActive,
  } = props;
  const updateInvoices = useGlobalAction(updatedInvoicesAction);
  const { t, locale } = useTranslators();
  const tokenDecoded = useDecodedJwtToken();
  const isSuperuser = tokenDecoded.isSuperuser;
  const addToast = useToasts().addToast;
  const [addCrudSuccessToast, addCrudErrorToast] = useCrudResponseToasts(addToast);

  const [sortConfig, setSortConfig] = useState({
    column: 'organization',
    data: data,
    direction: 'ascending',
  });

  useEffect(() => {
    const initialSortColumn = isSuperuser
      ? 'measurementOwnerParentDistributorName'
      : 'measurementOwnerName';
    setSortConfig({
      column: initialSortColumn,
      data: sortBy(data, get(columnSort, initialSortColumn, [initialSortColumn])),
      direction: 'ascending',
    });
  }, [isSuperuser, data]);

  const handleSort = (clickedColumn: string) => () => {
    if (sortConfig.column !== clickedColumn) {
      setSortConfig({
        column: clickedColumn,
        data: sortBy(sortConfig.data, get(columnSort, clickedColumn, [clickedColumn])),
        direction: 'ascending',
      });

      return;
    }

    setSortConfig({
      ...sortConfig,
      data: sortConfig.data.reverse(),
      direction: sortConfig.direction === 'ascending' ? 'descending' : 'ascending',
    });
  };

  const getHeaderCell = (
    label: SemanticShorthandContent,
    fieldName: string,
    column?: string,
    direction: 'ascending' | 'descending'
  ) => {
    return (
      <Table.HeaderCell
        sorted={column === fieldName ? direction : null}
        onClick={handleSort(fieldName)}
      >
        {label}
      </Table.HeaderCell>
    );
  };

  const onSave = values => {
    setIsSaving(true);
    setHasErrors(false);
    setSaveErrors({});
    updateInvoices(selectedRows, values.externalInvoiceNumber)
      .then(() => {
        setUpdateModalActive(false);
        // eslint-disable-next-line react/no-unescaped-entities
        addCrudSuccessToast(<T>'Selected invoices updated successfully'</T>);
        props.setForceUpdate(prev => prev + 1);
      })
      .catch(error => {
        // eslint-disable-next-line react/no-unescaped-entities
        addCrudErrorToast(error, <T>'Could not update selected invoices.'</T>);
        setHasErrors(true);
        setSaveErrors(error);
      })
      .finally(() => {
        setIsSaving(false);
      });
  };

  // Form Handling
  const [isSaving, setIsSaving] = useState(false);
  const [hasErrors, setHasErrors] = useState(false);
  const [saveErrors, setSaveErrors] = useState({});
  const formik = useSemanticUIFormik({
    initialValues: { externalInvoiceNumber: undefined },
    onSubmit: values => onSave(values),
    enableReinitialize: !isSaving && !hasErrors,
    validateOnChange: false,
    validateOnBlur: false,
  });
  const onGoBack = () => setUpdateModalActive(false);
  const formProps = { ...formik, saveErrors, onGoBack };

  // TODO: In datacollect account, show the distributor as well for each customer who imported the measurement
  return (
    <>
      <div>
        <Table sortable textAlign={'center'}>
          <Table.Header>
            <Table.Row>
              {isSuperuser &&
                getHeaderCell(
                  <T>Distributor</T>,
                  'measurementOwnerParentDistributorName',
                  sortConfig.column,
                  sortConfig.direction
                )}
              {getHeaderCell(
                <T>Organization</T>,
                'measurementOwnerName',
                sortConfig.column,
                sortConfig.direction
              )}
              {getHeaderCell(
                <T>ERP-ID</T>,
                'measurementOwnerMasterDataId',
                sortConfig.column,
                sortConfig.direction
              )}
              {getHeaderCell(
                <T>Serial</T>,
                'measuringInstrumentSerials',
                sortConfig.column,
                sortConfig.direction
              )}
              {getHeaderCell(
                <T>Measuring Site</T>,
                'measuringSiteName',
                sortConfig.column,
                sortConfig.direction
              )}
              {getHeaderCell(
                <T>Created At</T>,
                'createdAt',
                sortConfig.column,
                sortConfig.direction
              )}
              {getHeaderCell(<T>From</T>, 'dataStart', sortConfig.column, sortConfig.direction)}
              {getHeaderCell(<T>To</T>, 'dataEnd', sortConfig.column, sortConfig.direction)}
              {getHeaderCell(
                <T>Total Hours</T>,
                'totalHours',
                sortConfig.column,
                sortConfig.direction
              )}
              {getHeaderCell(<T>Price</T>, 'price', sortConfig.column, sortConfig.direction)}
              {getHeaderCell(
                <T>Currency</T>,
                'currencyCode',
                sortConfig.column,
                sortConfig.direction
              )}
              {getHeaderCell(
                <T>External Invoice Number</T>,
                'externalInvoiceNumber',
                sortConfig.column,
                sortConfig.direction
              )}
              <Table.HeaderCell>
                <T>Select</T>
              </Table.HeaderCell>
            </Table.Row>
          </Table.Header>

          <Table.Body>
            {sortConfig.data.length > 0 ? (
              sortConfig.data.map(
                (
                  {
                    id,
                    createdAt,
                    dataEnd,
                    dataStart,
                    externalInvoiceNumber,
                    measurementOwnerName,
                    measurementOwnerMasterDataId,
                    measurementOwnerParentDistributorName,
                    measuringInstrumentSerials,
                    measuringSiteName,
                    totalHours,
                    currencyCode,
                    price,
                  },
                  index
                ) => {
                  return (
                    <Table.Row key={id}>
                      {isSuperuser && (
                        <Table.Cell>{measurementOwnerParentDistributorName}</Table.Cell>
                      )}
                      <Table.Cell>{measurementOwnerName}</Table.Cell>
                      <Table.Cell>{measurementOwnerMasterDataId}</Table.Cell>
                      <Table.Cell>{measuringInstrumentSerials}</Table.Cell>
                      <Table.Cell>{measuringSiteName}</Table.Cell>
                      <Table.Cell>
                        {i18nUtil.formatDateReadable(
                          createdAt,
                          locale,
                          true,
                          tokenDecoded.timezone,
                          null,
                          { month: 'numeric' }
                        )}
                      </Table.Cell>
                      <Table.Cell>
                        {i18nUtil.formatDateReadable(
                          dataStart,
                          locale,
                          true,
                          tokenDecoded.timezone,
                          null,
                          { month: 'numeric' }
                        )}
                      </Table.Cell>
                      <Table.Cell>
                        {i18nUtil.formatDateReadable(
                          dataEnd,
                          locale,
                          true,
                          tokenDecoded.timezone,
                          null,
                          { month: 'numeric' }
                        )}
                      </Table.Cell>
                      <Table.Cell>{totalHours}</Table.Cell>
                      <Table.Cell>{price}</Table.Cell>
                      <Table.Cell>{currencyCode}</Table.Cell>
                      <Table.Cell>{externalInvoiceNumber ? externalInvoiceNumber : '-'}</Table.Cell>
                      <Table.Cell>
                        <Checkbox
                          onChange={onChangeCheckboxFunctionGenerator(id)}
                          checked={selectedRows.includes(id)}
                        />
                      </Table.Cell>
                    </Table.Row>
                  );
                }
              )
            ) : (
              <Table.Row>
                <Table.Cell colSpan={isSuperuser ? 12 : 11}>No data available</Table.Cell>
              </Table.Row>
            )}
          </Table.Body>
        </Table>
      </div>
      <Modal open={updateModalActive} basic size="large" className="modal">
        <Modal.Content>
          <Segment>
            <Header size={'medium'}>
              <T>Updated selected invoices</T>
            </Header>
            <Header size={'tiny'}>{t(`Will update ${selectedRows.length} invoices`)}</Header>
            <Form onSubmit={formik.handleSubmit}>
              <FormField
                formProps={formProps}
                name="externalInvoiceNumber"
                label={<T>External Invoice Number</T>}
                required
              />
              <div style={{ display: 'flex', justifyContent: 'end' }}>
                <Form.Field>
                  <FormSaveButton formProps={formProps} />
                  <FormBackButton formProps={formProps} />
                </Form.Field>
              </div>
            </Form>
          </Segment>
        </Modal.Content>
      </Modal>
    </>
  );
};

export default InvoicesTable;
