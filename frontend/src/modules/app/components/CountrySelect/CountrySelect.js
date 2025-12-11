//@flow
import React, { memo } from 'react';
import { useTranslators } from 'lib/lioness';
import { countries } from 'fixtures';
import { DropdownFormField } from 'modules/app/components/Dropdown';

type Props = {
  name: string,
  value: string,
};

const CountrySelect = ({ name, ...rest }: Props) => {
  const { t } = useTranslators();
  return (
    <DropdownFormField
      {...rest}
      search
      placeholder={t('Country')}
      name={name}
      options={countries.reduce((acc, [key, name]) => ({ ...acc, [key]: t(name) }), {})}
    />
  );
};

export default memo(CountrySelect, (prevProps, nextProps) => {
  return (
    prevProps.value === nextProps.value &&
    prevProps.error === nextProps.error &&
    prevProps.disabled === nextProps.disabled
  );
});
