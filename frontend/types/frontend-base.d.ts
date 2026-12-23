/**
 * The part of `@openedx/frontend-base` this package uses.
 *
 * The real package cannot be a dev dependency while the legacy toolchain is
 * here: it needs TypeScript 5 and its own build tools. It is an optional peer,
 * and consumers type-check against the real one. Delete this file when legacy
 * MFE support is dropped.
 */
declare module '@openedx/frontend-base' {
  import type { ComponentType, ReactNode } from 'react';

  export {
    camelCaseObject, snakeCaseObject,
  } from '@edx/frontend-platform';
  export { getAuthenticatedHttpClient } from '@edx/frontend-platform/auth';
  export { defineMessages, useIntl } from '@edx/frontend-platform/i18n';
  export { logError, logInfo } from '@edx/frontend-platform/logging';

  export function getBasename(): string | undefined;
  export function getSiteConfig(): { lmsBaseUrl: string; cmsBaseUrl: string };
  export function getUrlByRouteRole(role: string): string | null;

  /** Shows a full error page unless given a `fallbackComponent`. */
  export const ErrorBoundary: ComponentType<{ children?: ReactNode; fallbackComponent?: ReactNode }>;

  export enum WidgetOperationTypes {
    APPEND = 'widgetAppend',
    INSERT_AFTER = 'widgetInsertAfter',
    OPTIONS = 'widgetOptions',
  }

  export type SlotOperation = { slotId: string } & (
    | { op: WidgetOperationTypes.APPEND; id: string; component: ComponentType<any> }
    | { op: WidgetOperationTypes.INSERT_AFTER; id: string; relatedId: string; component: ComponentType<any> }
    | { op: WidgetOperationTypes.OPTIONS; relatedId: string; options: Record<string, unknown> }
  );

  export interface App {
    appId: string;
    slots?: SlotOperation[];
  }
}
