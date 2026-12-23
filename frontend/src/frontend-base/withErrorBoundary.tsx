import type { ComponentType } from 'react';
import { ErrorBoundary } from '@openedx/frontend-base';
import { useIntl } from '../platform';
import messages from '../messages';

const WidgetError = () => {
  const intl = useIntl();
  return (
    <p className="small text-danger" role="alert">
      {intl.formatMessage(messages['ai.extensions.error.internal_error'])}
    </p>
  );
};

/**
 * Keep an error thrown while rendering a widget inside that widget.
 *
 * The legacy plugin framework does this for every plugin, but frontend-base
 * slots do not: without it, one failing component, possibly registered by
 * another plugin, replaces the whole unit page. The boundary logs the error.
 */
const withErrorBoundary = (Widget: ComponentType<any>): ComponentType<any> => {
  const IsolatedWidget = (props: any) => (
    <ErrorBoundary fallbackComponent={<WidgetError />}>
      <Widget {...props} />
    </ErrorBoundary>
  );
  return IsolatedWidget;
};

export default withErrorBoundary;
