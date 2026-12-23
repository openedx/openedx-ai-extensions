import { WidgetOperationTypes } from '@openedx/frontend-base';
import type { App } from '@openedx/frontend-base';
import { AutoAwesome } from '@openedx/paragon/icons';
import { AIExtensionsCard } from '../ai-extensions-settings';
import messages from '../messages';
import { LegacyUnitSidebarBoxes, UnitAssistant, UnitSidebarPage } from './widgets';
import withErrorBoundary from './withErrorBoundary';

const UNIT_SIDEBAR_SLOT = 'org.openedx.frontend.slot.authoring.unitSidebar.v1';
const UNIT_SIDEBAR_PAGE_WIDGET = 'org.openedx.frontend.widget.aiExtensions.unitSidebarPage.v1';

/**
 * The AI Extensions app: a site adds it to its `apps`. Listed after Authoring,
 * its page comes last on the unit sidebar's rail; the order does not matter
 * otherwise. Operations on the slots of an app the site lacks do nothing.
 */
const app: App = {
  appId: 'org.openedx.frontend.app.aiExtensions',
  slots: [
    {
      slotId: 'org.openedx.frontend.slot.learning.unitTitle.v1',
      id: 'org.openedx.frontend.widget.aiExtensions.unitAssistant.v1',
      op: WidgetOperationTypes.INSERT_AFTER,
      relatedId: 'defaultContent',
      component: withErrorBoundary(UnitAssistant),
    },
    // A sidebar page takes two operations: its widget, and the options that
    // give it a button. Authoring only renders this slot's pages in the new
    // unit design, and the legacy slot below only without it.
    {
      slotId: UNIT_SIDEBAR_SLOT,
      id: UNIT_SIDEBAR_PAGE_WIDGET,
      op: WidgetOperationTypes.APPEND,
      component: withErrorBoundary(UnitSidebarPage),
    },
    {
      slotId: UNIT_SIDEBAR_SLOT,
      op: WidgetOperationTypes.OPTIONS,
      relatedId: UNIT_SIDEBAR_PAGE_WIDGET,
      options: {
        pageKey: 'aiExtensions',
        icon: AutoAwesome,
        title: messages['ai.extensions.unit.sidebar.title'],
      },
    },
    {
      slotId: 'org.openedx.frontend.slot.authoring.legacyUnitSidebar.v1',
      id: 'org.openedx.frontend.widget.aiExtensions.legacyUnitSidebarBoxes.v1',
      op: WidgetOperationTypes.APPEND,
      component: withErrorBoundary(LegacyUnitSidebarBoxes),
    },
    {
      slotId: 'org.openedx.frontend.slot.authoring.additionalCoursePlugin.v1',
      id: 'org.openedx.frontend.widget.aiExtensions.settingsCard.v1',
      op: WidgetOperationTypes.APPEND,
      component: withErrorBoundary(AIExtensionsCard),
    },
  ],
};

export default app;
