//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { Segment } from 'semantic-ui-react';
import { VEHICLE_CLASSES, VEHICLE_CLASSES_READABLE, VEHICLE_CLASSES_COLORS } from 'lib/constants';

const Legend = () => {
  return (
    <Segment inverted>
      {VEHICLE_CLASSES.map((vc, index) => (
        <div
          key={index}
          style={{
            display: 'inline-block',
            verticalAlign: 'middle',
            marginRight: 8,
          }}
        >
          <div
            style={{
              display: 'inline-block',
              marginRight: 8,
              width: 16,
              height: 16,
              backgroundColor: VEHICLE_CLASSES_COLORS[vc],
            }}
          />
          <span style={{ marginTop: -4 }}>
            <T>{VEHICLE_CLASSES_READABLE[vc]}</T>
          </span>
        </div>
      ))}
    </Segment>
  );
};

export default Legend;
