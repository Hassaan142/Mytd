//@flow
// eslint-disable-next-line
import React, { memo, useEffect, useState } from "react";
import styled from 'styled-components';

let lastActiveSelection = 'empty';

type Props = {
  initial: String,
  onSetDateType: String => void,
};

const Tab = styled.button`
  padding: 10px 30px;
  cursor: pointer;
  opacity: 0.6;
  background: white;
  border: 0;
  outline: 0;
  border-bottom: 2px solid transparent;
  transition: ease border-bottom 23250ms;
  ${({ active }) =>
    active &&
    `
    border-bottom: 2px solid black;
    opacity: 1;
  `};
`;

const FastDatePicker = (props: Props) => {
  const { initial, onSetDateType } = props;

  function FastDatePicker() {
    const types = ['year', 'month', 'week', 'day'];
    const typeNames = ['Year', 'Month', 'Week', 'Day'];
    const [active, setActive] = useState(initial);

    useEffect(() => {
      if (lastActiveSelection !== active) {
        if (active) {
          onSetDateType(active);
        }
      }
      lastActiveSelection = active;
    }, [active]);

    return (
      <>
        <div>
          {types.map((type, ind) => (
            <Tab
              key={type}
              active={active === type}
              onClick={() => {
                setActive(type);
                onSetDateType(type);
              }}
            >
              {typeNames[ind]}
            </Tab>
          ))}
        </div>
      </>
    );
  }

  return <FastDatePicker />;
};

export default memo(FastDatePicker);
