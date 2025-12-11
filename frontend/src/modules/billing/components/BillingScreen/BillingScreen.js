//@flow
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { T, useTranslators } from 'lib/lioness';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { CurrencyCodeSymbols } from 'lib/constants';
import { Button, Container, Dropdown, Header, Segment } from 'semantic-ui-react';
import InvoicesTable from '../../InvoicesTable';
import { utils, writeFile } from 'xlsx';
import type { SWREntity } from 'lib/comms_v2/typeDefs';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import { getInvoices } from '../../actionCreators';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import DatePickerFragment from 'modules/app/components/DatePicker/DatePickerFragment';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import { Invoice } from '../../typedefs';
import { FormField, Form } from 'semantic-ui-react';

type Props = {
  organizationId: number,
  customerOrganization: boolean,
};

const getExportFileName = (ext: string) => {
  const currentDate = new Date();
  const formattedDate =
    currentDate.getFullYear().toString().padStart(4, '0') +
    (currentDate.getMonth() + 1).toString().padStart(2, '0') +
    currentDate.getDate().toString().padStart(2, '0') +
    currentDate.getHours().toString().padStart(2, '0') +
    currentDate.getMinutes().toString().padStart(2, '0') +
    currentDate.getSeconds().toString().padStart(2, '0');
  return `mytrafficdata2_billing_export_${formattedDate}.${ext}`;
};

const writeWorkBook = (refTable: HTMLInputElement, ext: string, sheetName: string) => {
  const tbl = refTable.getElementsByTagName('TABLE')[0];
  Array.from(tbl.rows).forEach((row) => {
    row.deleteCell(-1); // Remove `Select` column
  });
  /*
  TODO: We are interpreting everything as raw string to avoid date parsing.
        Whilst actually a good idea to use date parsing it does not properly work for specific dates
        and language formats. sheetjs's date parsing depends on `new Date(...)` and can for example not parse
        31/07/2023 (british date format).
        The only solution to support date parsing would be to not use the HTML table as an input for the
        workbook generation, since the values in the table are always in language specific date format.
        Ofc this requires building the workbook `manually` from the data source (in addition to the HTML table)!
   */
  const ws = utils.table_to_sheet(tbl, { raw: true });
  const wb = utils.book_new();
  utils.book_append_sheet(wb, ws, sheetName);
  writeFile(wb, getExportFileName(ext), { bookType: ext });
};

const BillingScreen = (props: Props) => {
  const { organizationId, customerOrganization } = props;

  const owner = customerOrganization && organizationId;
  const invoicesEntity: SWREntity = useGlobalSWR(getInvoices(owner));
  const [rawData: Invoice[], setRawData] = useState(undefined);
  const [preparedData, setPreparedData] = useState(undefined);
  const [filteredData, setFilteredData] = useState(undefined);

  const [organizationOptions, setOrganizationOptions] = useState([]);
  const [dateRange, setDateRange] = useState(undefined);

  const [startDateSelected, setStartDateSelected] = useState(undefined);
  const [endDateSelected, setEndDateSelected] = useState(undefined);
  const [organizationsSelected, setOrganizationsSelected] = useState([]);
  const [includeInvoicedItems, setIncludeInvoicedItems] = useState(false);

  const invoicesTableDivRef = useRef(null);
  const { t, locale } = useTranslators();
  const tokenDecoded = useDecodedJwtToken();
  const [forceUpdate, setForceUpdate] = useState(0);
  const updateInvoices = useGlobalAction(getInvoices);
  useEffect(() => {
    updateInvoices(owner)
      .then((data) => {
        setRawData(data);
      })
      .catch((error) => {
        setRawData([]);
      });
  }, [forceUpdate, owner, updateInvoices]);

  // Set MultipleSelect options
  const setOrganizationSelectorOptions = useCallback(() => {
    const options = [];
    rawData &&
      rawData.forEach((invoice) => {
        const data = {
          key: invoice.measurementOwnerMasterDataId,
          text: invoice.measurementOwnerName,
          value: invoice.measurementOwnerMasterDataId,
        };
        if (!options.find((entry) => entry.key === data.key)) options.push(data);
      });

    setOrganizationOptions(options);
    !tokenDecoded.isDistributor && options.length && setOrganizationsSelected([options[0].key]);
  }, [rawData, tokenDecoded.isDistributor]);

  // Set Date Ranges
  const setDateRanges = useCallback(() => {
    if (!rawData) return;
    const createdAtDates = rawData.map((invoice) => invoice.createdAt);
    const maxDate = new Date(Math.max.apply(null, createdAtDates));
    const minDate = new Date(Math.min.apply(null, createdAtDates));
    setDateRange([minDate, maxDate]);
  }, [rawData]);

  const prepareData = useCallback(
    (data) => {
      if (!filteredData && !data) return;

      const dataToUse = data || filteredData;
      const dataPrepared = dataToUse.map((item) => ({
        ...item,
        price: `${(item.totalHours * item.ratePerHour).toFixed(2)}${
          CurrencyCodeSymbols[item.currencyCode]
        }`,
        measuringInstrumentSerials: item.measuringInstrumentSerials.join(', '),
      }));
      setPreparedData(dataPrepared);
    },
    [filteredData]
  );

  // Filter data
  const filterData = useCallback(() => {
    if (!rawData) return;

    const filteredData = rawData.filter((invoice) => {
      const organizationFilterPassed =
        !organizationsSelected.length ||
        organizationsSelected.includes(invoice.measurementOwnerMasterDataId);
      const createdAt = new Date(invoice.createdAt);
      const startDateFilterPassed = !startDateSelected || createdAt >= new Date(startDateSelected); // Parse startDateSelected as a Date object

      const endDateFilterPassed = !endDateSelected || createdAt <= new Date(new Date(endDateSelected).setHours(23, 59, 59, 999)); // Parse endDateSelected as a Date object
      const includeInvoicedItemsFilterPassed =
        includeInvoicedItems || !invoice.externalInvoiceNumber;

      return (
        organizationFilterPassed &&
        startDateFilterPassed &&
        endDateFilterPassed &&
        includeInvoicedItemsFilterPassed
      );
    });
    setFilteredData(filteredData);

    prepareData(filteredData);
    // eslint-disable-next-line 
    // react-hooks/exhaustive-deps
  }, [endDateSelected, organizationsSelected, rawData, startDateSelected, includeInvoicedItems]);

  // Set prepared data for table printing
  useEffect(() => {
    filterData();
    setOrganizationSelectorOptions();
    setDateRanges();
    // eslint-disable-next-line 
    // react-hooks/exhaustive-deps
  }, [rawData]);

  useEffect(() => {
    filterData();
    // eslint-disable-next-line 
    // react-hooks/exhaustive-deps
  }, [startDateSelected, endDateSelected, organizationsSelected, includeInvoicedItems]);

  const exportToExcel = useCallback(() => {
    writeWorkBook(invoicesTableDivRef.current, 'xlsx', t('Billing'));
  }, [invoicesTableDivRef, t]);

  // External invoice number handling
  const [updateModalActive, setUpdateModalActive] = useState(false);
  const [selectedRows, setSelectedRows] = useState([]);
  const selectRow = (id) => setSelectedRows([...selectedRows, id]);
  const unselectRow = (id) => setSelectedRows(selectedRows.filter((rowId) => rowId !== id));
  const onChangeCheckboxFunctionGenerator = (id) => (e, data) =>
    data.checked ? selectRow(id) : unselectRow(id);
  const openUpdateModal = () => setUpdateModalActive(true);

  return (
    <Segment basic>
      <Header>
        <T>Billing Dashboard</T>
      </Header>

      <Container style={{ width: '100%', display: 'grid', marginBottom: 14 }}>
        {!organizationId && (
          <Dropdown
            placeholder={t('Select Organization')}
            fluid
            multiple
            search
            selection
            options={organizationOptions}
            value={organizationsSelected}
            disabled={!tokenDecoded.isDistributor}
            onChange={(e, dropDownData) => {
              setOrganizationsSelected(dropDownData.value);
            }}
            style={{ justifySelf: 'start', gridRow: 1 }}
          />
        )}
        <div style={{ marginTop: 14, gridRow: 2, display: 'flex', gap: 16 }}>
          <Form>
            <Form.Group>
              <FormField>
                <DatePickerFragment
                  minDate={dateRange && dateRange[0]}
                  maxDate={dateRange && dateRange[1]}
                  locale={locale}
                  t={t}
                  value={startDateSelected}
                  onChangeDate={(date) => setStartDateSelected(date)}
                  tz={tokenDecoded.timezone}
                  style={{ gridRow: 1 }}
                />
              </FormField>
              <FormField>
                <DatePickerFragment
                  minDate={startDateSelected}
                  maxDate={dateRange && dateRange[1]}
                  locale={locale}
                  t={t}
                  value={endDateSelected}
                  onChangeDate={(date) => setEndDateSelected(date)}
                  tz={tokenDecoded.timezone}
                  style={{ gridRow: 1 }}
                />
              </FormField>
              <FormField>
                <Button
                  toggle
                  onClick={() => setIncludeInvoicedItems(!includeInvoicedItems)}
                  active={includeInvoicedItems}
                >
                  <T>Include invoiced records</T>
                </Button>
              </FormField>
            </Form.Group>
          </Form>
        </div>
        <div style={{ marginTop: 14, gridRow: 3, display: 'inline-grid' }}>
          <div style={{ textAlign: 'end' }}>
            <Button
              size={'small'}
              style={{ marginRight: 16 }}
              primary
              onClick={openUpdateModal}
              disabled={selectedRows.length === 0}
            >
              <T>Update Selected Invoices</T>
            </Button>
            <Dropdown
              button
              simple
              className="icon button positive"
              labeled
              icon="file outline"
              text={t('Export')}
              style={{ justifySelf: 'end', gridRow: 1 }}
              disabled={invoicesEntity.isLoading}
              loading={invoicesEntity.isLoading}
            >
              <Dropdown.Menu>
                <Dropdown.Item
                  text={t('Excel')}
                  icon="file excel outline"
                  onClick={exportToExcel}
                />
                <Dropdown.Item
                  text={t('CSV')}
                  icon="file alternate outline"
                  onClick={() => {
                    writeWorkBook(invoicesTableDivRef.current, 'csv', t('Billing'));
                  }}
                />
              </Dropdown.Menu>
            </Dropdown>
          </div>
        </div>
      </Container>
      <div ref={invoicesTableDivRef}>
        <LoadingOrErrorWrapper swrEntity={invoicesEntity} showLoading={true}>
          {typeof preparedData !== 'undefined' && (
            <InvoicesTable
              startDate={startDateSelected}
              endDate={endDateSelected}
              data={preparedData}
              selectedRows={selectedRows}
              onChangeCheckboxFunctionGenerator={onChangeCheckboxFunctionGenerator}
              updateModalActive={updateModalActive}
              setUpdateModalActive={setUpdateModalActive}
              setForceUpdate={setForceUpdate}
            />
          )}
        </LoadingOrErrorWrapper>
      </div>
    </Segment>
  );
};

export default BillingScreen;
