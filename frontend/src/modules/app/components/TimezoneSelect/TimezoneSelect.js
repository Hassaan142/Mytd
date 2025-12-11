//@flow
import React, { memo } from 'react';
import { useTranslators } from 'lib/lioness';
import { timezones } from 'fixtures';
import { DropdownFormField } from 'modules/app/components/Dropdown';

type Props = {
  name: string,
  value: string,
};

const TimezoneSelect = ({ name, ...rest }: Props) => {
  const { t } = useTranslators();
  return (
    <DropdownFormField
      {...rest}
      search
      placeholder={t('Timezone')}
      name={name}
      options={timezones.reduce((acc, name) => ({ ...acc, [name]: t(name) }), {})}
    />
  );
};

export default memo(TimezoneSelect, (prevProps, nextProps) => {
  return (
    prevProps.value === nextProps.value &&
    prevProps.error === nextProps.error &&
    prevProps.disabled === nextProps.disabled
  );
});
