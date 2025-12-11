//@flow
import React, { memo, useState, useEffect } from 'react';
import { useTranslators } from 'lib/lioness';
import debounce from 'lodash/debounce';
import { Dropdown } from 'semantic-ui-react';
import {
  Nomatim,
  useSearchProvider,
  addressLatLngToString,
  stringToAddressLatLng,
} from './SearchProviders';

import type { AddressLatLng, DropdownValue } from './typedefs';

const { SyntheticEvent } = global;

type Props = {
  placeholder?: string,
  results: DropdownValue[],
  queryTemplate: string, // must contain {query}, which will be replaced by the actual search query
  onSetResults: (DropdownValue[]) => void,
  onSelectAddress: AddressLatLng => void,
  onCloseDropdown: Function,
};

const DEBOUNCE_TIME = 300;
const Geocoder = memo((props: Props) => {
  const {
    queryTemplate,
    results,
    onSetResults,
    onSelectAddress,
    onCloseDropdown,
    placeholder,
  } = props;
  const { t } = useTranslators();
  const [selected, setSelected] = useState();
  const [loading, setLoading] = useState(false);
  const [address, setAddress] = useState('');
  const searchProvider = useSearchProvider(
    Nomatim,
    queryTemplate,
    false /*process.env.NODE_ENV === 'development'*/
  );

  useEffect(() => {
    if (address.length < 4 || !searchProvider) {
      return;
    }
    const performSearch = debounce(() => {
      setLoading(true);
      searchProvider.performSearch(address).then(results => {
        onSetResults(results);
        setLoading(false);
      });
    }, DEBOUNCE_TIME);
    performSearch();
    return () => performSearch.cancel();
  }, [address, searchProvider, onSetResults]);

  const value = selected ? addressLatLngToString(selected) : address;

  const onSearchChange = (event: SyntheticEvent) => setAddress(event.target.value);

  const selectResult = (_, selected: any) => {
    const decoded = stringToAddressLatLng(selected.value);
    setSelected(decoded);
    onSelectAddress(decoded);
  };

  const clearInput = () => {
    setAddress('');
    setSelected(undefined);
    onCloseDropdown();
  };

  return (
    <Dropdown
      value={value}
      search={f => f}
      fluid
      deburr
      scrolling
      closeOnChange
      closeOnBlur
      selection
      loading={loading}
      placeholder={placeholder || t('Enter address')}
      noResultsMessage={t('No search results')}
      onClose={clearInput}
      onChange={selectResult}
      onSearchChange={onSearchChange}
      options={[...results]}
    />
  );
});

Geocoder.displayName = 'Geocoder';
export default Geocoder;
