/** Adapter for legacy MFEs, which are built on `@edx/frontend-platform`. */
import { getConfig } from '@edx/frontend-platform';

export { camelCaseObject, snakeCaseObject } from '@edx/frontend-platform';
export { getAuthenticatedHttpClient } from '@edx/frontend-platform/auth';
export { defineMessages, useIntl } from '@edx/frontend-platform/i18n';
export { logError, logInfo } from '@edx/frontend-platform/logging';

export const getLmsBaseUrl = (): string => getConfig().LMS_BASE_URL as string;

export const getStudioBaseUrl = (): string => getConfig().STUDIO_BASE_URL as string;

/** Whether the code is running in Studio: each legacy MFE is an app of its own. */
export const isStudio = (): boolean => getConfig().APP_ID === 'authoring';
