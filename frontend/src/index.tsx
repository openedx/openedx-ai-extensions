/**
 * Entry point for legacy MFEs, configured through `env.config.jsx`.
 * Sites built on frontend-base use `./frontend-base` instead.
 */
import AIUnitSidebarPanel, { DEFAULT_UNIT_SIDEBAR_BOXES } from './AIUnitSidebarPanel';
import type { AISidebarBox } from './AIUnitSidebarPanel';

export * from './common';

/* AIUnitSidebarPanel: Wraps Studio's unit sidebar to add an AI page to it */
export { AIUnitSidebarPanel, DEFAULT_UNIT_SIDEBAR_BOXES };
export type { AISidebarBox };
