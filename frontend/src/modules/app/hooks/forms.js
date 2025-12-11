//@flow
import { useFormik } from 'formik';

export const useSemanticUIFormik = (props: *) =>
  useFormik({
    ...props,
    handleBlur: (e: SyntheticEvent, data: Data) => {
      const { setFieldValue, setFieldTouched } = props;

      if (data && data.name) {
        setFieldValue(data.name, data.value);
        setFieldTouched(data.name);
      }
    },
    handleChange: (e: SyntheticEvent, data: Data) => {
      if (data && data.name) {
        props.setFieldValue(data.name, data.value);
      }
    },
  });
