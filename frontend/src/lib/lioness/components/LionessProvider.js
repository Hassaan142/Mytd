//@flow
import React, { Component, useState, useEffect, useCallback, useContext } from 'react';
import PropTypes from 'prop-types';

import getGettextInstance from '../getGettextInstance.js';
import { subscribe, unsubscribe } from '../pubsub';
import { emit } from '../pubsub.js';
import { t, tn, tp, tnp, tc, tcn, tcp, tcnp } from '../translators.js';

export const LionessContext = React.createContext();
export const useTranslators = () => {
  const [, setLastNotification] = useState(null);
  const handleNotification = useCallback(
    () => setLastNotification(Date.now()),
    [setLastNotification]
  );

  useEffect(() => {
    subscribe(handleNotification);
    return () => unsubscribe(handleNotification);
  }, [handleNotification]);

  return useContext(LionessContext);
};

/**
 * Localization context provider
 */
class LionessProvider extends Component {
  // Prop types
  static propTypes = {
    messages: PropTypes.object.isRequired,
    locale: PropTypes.string.isRequired,
    transformInput: PropTypes.func,
    children: PropTypes.node.isRequired,
    debug: PropTypes.bool,
  };

  static defaultProps = {
    transformInput: (x) => x,
    debug: null,
  };

  constructor(props) {
    super(props);

    const options = props.debug === null ? {} : { debug: props.debug };
    this.gt = getGettextInstance(props.messages, props.locale, options);
  }

  /**
   * Set the locale when receiving new props
   */
  componentDidUpdate(prevProps) {
    if (prevProps.locale !== this.props.locale) {
      this.gt.setLocale(this.props.locale);
      emit();
    }
    if (prevProps.messages !== this.props.messages) {
      emit();
    }
  }

  render() {
    return (
      <LionessContext.Provider
        /**
         * Translator functions are curried, so we return a set of functions
         * which all have been given a translation function.
         */
        value={{
          locale: this.props.locale,
          t: t(this.gt.gettext.bind(this.gt)),
          tn: tn(this.gt.ngettext.bind(this.gt)),
          tp: tp(this.gt.pgettext.bind(this.gt)),
          tnp: tnp(this.gt.npgettext.bind(this.gt)),
          tc: tc(this.gt.gettext.bind(this.gt)),
          tcn: tcn(this.gt.ngettext.bind(this.gt)),
          tcp: tcp(this.gt.pgettext.bind(this.gt)),
          tcnp: tcnp(this.gt.npgettext.bind(this.gt)),
          transformInput: this.props.transformInput,
        }}
      >
        {React.Children.only(this.props.children)}
      </LionessContext.Provider>
    );
  }
}

export default LionessProvider;
