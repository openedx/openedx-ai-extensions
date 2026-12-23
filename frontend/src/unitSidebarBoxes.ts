/**
 * A single AI box rendered inside the Studio unit sidebar.
 *
 * `selectorId` is the `ui_slot_selector_id` the backend resolves a workflow
 * profile against. A box whose selector has no configured scope resolves to a
 * 404 and hides itself, so listing a box is always safe.
 */
export interface AISidebarBox {
  selectorId: string;
}

/**
 * Kept as the default so existing AIWorkflowScope rows, which were written
 * against the widget id of the old `Insert` contribution, keep matching.
 */
export const DEFAULT_UNIT_SIDEBAR_BOXES: AISidebarBox[] = [
  { selectorId: 'ai-assist-button-course-outline-sidebar' },
];
