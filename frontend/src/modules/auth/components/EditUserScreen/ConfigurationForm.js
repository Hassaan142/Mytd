//@flow
import React, { Fragment, useEffect } from 'react';
import { T } from 'lib/lioness';
import { VEHICLE_GROUPS } from 'lib/constants';
import { Divider, Form } from 'semantic-ui-react';

import { useSemanticUIFormik } from 'modules/app/hooks/forms';
import {
  FormErrorMessage,
  FormField,
  FormSaveButton,
  FormSection,
  FormSuccessMessage,
} from 'modules/app/components/BaseForm';
import type { Configuration } from 'modules/auth/typedefs';
import { BiggerThanMobile, SmallerThanTablet } from 'modules/app/components/MediaQuery';
import { DropdownFormField } from 'modules/app/components/Dropdown';
import VehicleClassesDropdownFormField from 'modules/measurements/components/MeasurementScreen/VehicleClassesDropdownFormField';

type Props = {
  entity: Configuration,
  isSaving: boolean,
  isSuccess: boolean,
  hasErrors: boolean,
  saveErrors: any,
  onSave: (*) => void,
};

const ConfigurationForm = (props: Props) => {
  const defaultVehicleGroups = VEHICLE_GROUPS.reduce(
    (acc, vg) => ({
      ...acc,
      [vg]: { name: '', classes: [] },
    }),
    {}
  );
  const {
    onSave,
    entity: { dayTimes = {}, speedMetric = 'km/h', vehicleGroups = defaultVehicleGroups } = {},
    isSaving,
    hasErrors,
    saveErrors = {},
    isSuccess,
  } = props;

  const formik = useSemanticUIFormik({
    initialValues: {
      ...dayTimes,
      speedMetric,
      vehicleGroups: Object.assign({}, defaultVehicleGroups, vehicleGroups),
    },
    onSubmit: values => {
      const { speedMetric, vehicleGroups, ...dayTimes } = values;
      onSave({
        dayTimes: dayTimes,
        speedMetric,
        vehicleGroups,
      });
    },
    enableReinitialize: !isSaving && !hasErrors,
    validateOnChange: false,
    validateOnBlur: false,
  });
  const formProps = { ...props, ...formik, saveErrors: saveErrors.dayTimes || {} };
  const { resetForm, handleSubmit } = formik;

  // Reset form when save succeeded. Values like "13:00:aaa" are accepted by the backend,
  // as it just ignores the 'aaa' and parses "13:00" as "13:00:00". Unfortunately sometimes the
  // GUI does not update the field to the correctly returned value "13:00:00" and sticks to
  // "13:00:aaa". This is the case when the parsed value did not change, for example when changing
  // "13:00:00" to "13:00:aaa" the actual parsed value that is returned is still "13:00:00". The
  // reason therefor is that formiks `enableReinitialize` only resets the form when the initial
  // values change.
  useEffect(() => {
    isSuccess && resetForm();
  }, [resetForm, isSuccess]);

  const vehicleGroupSegment = () => {
    const ret = [];
    VEHICLE_GROUPS.forEach(vg => {
      ret.push(
        <div className="ui segment" key={vg}>
          <FormField
            formProps={formProps}
            name={`vehicleGroups.${vg}.name`}
            label={<T>Group name</T>}
          />
          <Divider />
          <FormField
            formProps={formProps}
            name={`vehicleGroups.${vg}.classes`}
            value={(vehicleGroups[vg] && vehicleGroups[vg].classes) || []}
            label={<T>Vehicle classes</T>}
            component={<VehicleClassesDropdownFormField />}
          />
        </div>
      );
    });
    return ret;
  };

  return (
    <Form onSubmit={handleSubmit}>
      <FormErrorMessage formProps={formProps} />
      <FormSuccessMessage formProps={formProps} />

      <Fragment>
        <FormSection icon="clock outline" title={<T>Day times</T>} />
        <Form.Group inline>
          <FormField
            formProps={formProps}
            name="morning.0"
            label={<T>Morning from</T>}
            labelPointing="below"
          />
          <FormField
            formProps={formProps}
            name="morning.1"
            label={<T>Morning to</T>}
            labelPointing="below"
          />
        </Form.Group>
        <Form.Group inline>
          <FormField
            formProps={formProps}
            name="afternoon.0"
            label={<T>Afternoon from</T>}
            labelPointing="below"
          />
          <FormField
            formProps={formProps}
            name="afternoon.1"
            label={<T>Afternoon to</T>}
            labelPointing="below"
          />
        </Form.Group>
        <Form.Group inline>
          <FormField
            formProps={formProps}
            name="evening.0"
            label={<T>Evening from</T>}
            labelPointing="below"
          />
          <FormField
            formProps={formProps}
            name="evening.1"
            label={<T>Evening to</T>}
            labelPointing="below"
          />
        </Form.Group>
        <Form.Group inline>
          <FormField
            formProps={formProps}
            name="night.0"
            label={<T>Night from</T>}
            labelPointing="below"
          />
          <FormField
            formProps={formProps}
            name="night.1"
            label={<T>Night to</T>}
            labelPointing="below"
          />
        </Form.Group>
      </Fragment>

      <Fragment>
        <FormSection icon="dashboard" title={<T>Speed measurements</T>} />
        <Form.Group inline>
          <FormField
            formProps={formProps}
            name="speedMetric"
            label={<T>Speed metric</T>}
            labelPointing="below"
            component={
              <DropdownFormField
                label={<T>Speed metric</T>}
                value={speedMetric}
                multiple={false}
                options={{ 'km/h': <T>Kilometers per hour</T>, mph: <T>Miles per hour</T> }}
              />
            }
          />
        </Form.Group>
      </Fragment>

      <Fragment>
        <FormSection icon="sitemap" title={<T>Vehicle Groups</T>} />
        <SmallerThanTablet>
          <div className="ui vertical segments">{vehicleGroupSegment()}</div>
        </SmallerThanTablet>
        <BiggerThanMobile>
          <div className="ui horizontal segments">{vehicleGroupSegment()}</div>
        </BiggerThanMobile>
      </Fragment>

      <Divider />
      <Form.Field>
        <FormSaveButton formProps={formProps} />
      </Form.Field>
    </Form>
  );
};

export default ConfigurationForm;
