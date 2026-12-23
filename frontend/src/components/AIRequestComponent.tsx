import React from 'react';
import { useIntl } from '@edx/frontend-platform/i18n';
import { Button, Spinner } from '@openedx/paragon';
import { Send } from '@openedx/paragon/icons';
import messages from '../messages';

/**
 * AI Request Component
 * Handles the initial request interface and loading state
 */

interface AIRequestComponentProps {
  isLoading: boolean;
  hasAsked: boolean;
  onAskAI: () => void | Promise<void>;
  onOpenSidebar?: () => void;
  customMessage?: string;
  buttonText?: string;
  disabled: boolean;
}

const AIRequestComponent = ({
  isLoading,
  hasAsked,
  onAskAI,
  onOpenSidebar,
  customMessage,
  buttonText,
  disabled = false,
}: AIRequestComponentProps) => {
  const intl = useIntl();

  const handleClick = async () => {
    try {
      await onAskAI();
    } catch {
      // ConfigurableAIAssistance has already logged the error and shows it. It
      // rethrows so that request components from other plugins can react.
    }
  };

  const displayMessage = customMessage || intl.formatMessage(messages['ai.extensions.request.default.message']);
  const displayButtonText = buttonText || intl.formatMessage(messages['ai.extensions.request.default.button']);

  const shouldShowOpenButton = hasAsked && !isLoading && typeof onOpenSidebar === 'function';

  return (
    <div className="ai-request-container">
      {/* Loading state */}
      {isLoading && (
        <div className="d-flex align-items-center justify-content-center py-3">
          <Spinner
            animation="border"
            variant="primary"
            size="sm"
            className="mr-2"
          />
          <small className="text-muted">
            {intl.formatMessage(messages['ai.extensions.request.analyzing'])}
          </small>
        </div>
      )}

      {/* Initial request state */}
      {!hasAsked && !isLoading && (
        <div className="d-flex align-items-center justify-content-end py-2">
          <span className="text-muted mr-3 small">
            {displayMessage}
          </span>
          <Button
            variant="primary"
            size="sm"
            onClick={handleClick}
            disabled={disabled || isLoading}
            iconBefore={Send}
            className="rounded-pill"
          >
            {displayButtonText}
          </Button>
        </div>
      )}

      {/* Re-open sidebar state (keep original button available) */}
      {shouldShowOpenButton && (
        <div className="d-flex align-items-center justify-content-end py-2">
          <span className="text-muted mr-3 small">
            {displayMessage}
          </span>
          <Button
            variant="primary"
            size="sm"
            onClick={onOpenSidebar}
            disabled={disabled || isLoading}
            iconBefore={Send}
            className="rounded-pill"
          >
            {displayButtonText}
          </Button>
        </div>
      )}
    </div>
  );
};

export default AIRequestComponent;
