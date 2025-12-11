// @flow
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import '@testing-library/jest-dom';
import CheckboxFormField from './CheckboxFormField'; // Adjust the import path as necessary

const mockSetFieldValue = jest.fn();
const mockOnChange = jest.fn();

describe('CheckboxFormField', () => {
  beforeEach(() => {
    mockSetFieldValue.mockClear();
    mockOnChange.mockClear();
  });

  it('renders correctly', () => {
    const { asFragment } = render(
      <CheckboxFormField
        formProps={{ setFieldValue: mockSetFieldValue }}
        name="testCheckbox"
        disabled={true}
        value="true"
        label="Test Label"
        toggle={true}
      />
    );
    
    expect(asFragment()).toMatchSnapshot();
  });

  it('calls setFieldValue when checkbox is changed and formProps is provided', () => {
    render(
      <CheckboxFormField
        formProps={{ setFieldValue: mockSetFieldValue }}
        name="testCheckbox"
      />
    );

    const checkbox = screen.getByRole('checkbox');
    fireEvent.click(checkbox);
    expect(mockSetFieldValue).toHaveBeenCalledWith('testCheckbox', true);
  });

  it('calls onChange when checkbox is changed and formProps is not provided', () => {
    render(
      <CheckboxFormField
        onChange={mockOnChange}
      />
    );

    const checkbox = screen.getByRole('checkbox');
    fireEvent.click(checkbox);
    expect(mockOnChange).toHaveBeenCalledTimes(1);
  });
});
