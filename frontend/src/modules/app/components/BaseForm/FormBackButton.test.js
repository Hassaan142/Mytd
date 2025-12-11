//@flow
import messages from 'i18n/messages.json';
import { LionessProvider } from 'lib/lioness';
import '@testing-library/jest-dom'
import { Provider } from 'react-redux';
import store from '../../../../store';
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import FormBackButton from './FormBackButton'; 

describe('FormBackButton', () => {
  it('renders correctly', () => {
    const formProps = {
      isSaving: false,
      onGoBack: jest.fn(),
    };

    const { asFragment } = render(
      <Provider store={store}>
        <LionessProvider messages={messages} locale={'en'}>
          <FormBackButton formProps={formProps} />
        </LionessProvider>
      </Provider>
    );

    expect(asFragment()).toMatchSnapshot();
  });

  it('calls onGoBack when button is clicked', () => {
    const mockOnGoBack = jest.fn();
    const formProps = {
      isSaving: false,
      onGoBack: mockOnGoBack,
    };

    render(
      <Provider store={store}>
        <LionessProvider messages={messages} locale={'en'}>
          <FormBackButton formProps={formProps} />
        </LionessProvider>
      </Provider>
    );
    const button = screen.getByRole('button');

    fireEvent.click(button);
    expect(mockOnGoBack).toHaveBeenCalledTimes(1);
  });

  it('disables button when isSaving is true', () => {
    const formProps = {
      isSaving: true,
      onGoBack: jest.fn(),
    };

    render(
      <Provider store={store}>
        <LionessProvider messages={messages} locale={'en'}>
          <FormBackButton formProps={formProps} />
        </LionessProvider>
      </Provider>
    );
    const button = screen.getByRole('button');
    expect(button).toBeDisabled();
  });
});
