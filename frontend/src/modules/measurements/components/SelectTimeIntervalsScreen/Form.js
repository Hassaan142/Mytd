//@flow
import React from 'react';
import { T, useTranslators } from 'lib/lioness';
import { Header } from 'semantic-ui-react';

import { useDecodedJwtToken } from 'modules/app/components/Root';
import DateTimePicker from 'modules/app/components/DateTimePicker';

type Props = {
  type: 'from' | 'to',
  selectedDate: Date,
  onChangeTime: string => void,
  onChangeDate: Date => void,
};

const typeProps = {
  from: {
    label: 'Begin',
    topLabel: 'Earliest begin',
  },
  to: {
    label: 'End',
    topLabel: 'Latest end',
  },
};

const Form = (props: Props) => {
  const { type, onChangeDate, onChangeTime } = props;
  const { t, locale } = useTranslators();
  const tokenDecoded = useDecodedJwtToken();
  return (
    <div>
      <Header size="medium">
        <T>{typeProps[type].label}</T>
      </Header>
      <DateTimePicker
        t={t}
        locale={locale}
        tz={tokenDecoded.timezone}
        onChangeDate={onChangeDate}
        onChangeTime={onChangeTime}
      />
    </div>
  );
};

export default Form;
