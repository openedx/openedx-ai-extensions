/**
 * What the app puts in the hosts' slots.
 *
 * Each widget receives its slot's props and names its `uiSlotSelectorId`
 * itself: unlike the legacy plugin framework, frontend-base does not pass a
 * widget its own id. The selectors are the legacy widget ids, so existing
 * AIWorkflowScope rows keep matching.
 *
 * `ConfigurableAIAssistance` resolves its profile once, on mount. The slots
 * stay mounted while the user moves between units, so the widgets are keyed by
 * unit.
 */
import { useState } from 'react';
import { Stack } from '@openedx/paragon';
import { useIntl } from '../platform';
import ConfigurableAIAssistance from '../ConfigurableAIAssistance';
import messages from '../messages';
import { DEFAULT_UNIT_SIDEBAR_BOXES } from '../unitSidebarBoxes';

const UNIT_ASSISTANT_SELECTOR_ID = 'ai-assist-button';

interface UnitTitleSlotProps {
  courseId: string;
  unitId: string;
}

/** The learner's assistant, below the unit title. */
export const UnitAssistant = ({ courseId, unitId }: UnitTitleSlotProps) => (
  <ConfigurableAIAssistance
    key={unitId}
    uiSlotSelectorId={UNIT_ASSISTANT_SELECTOR_ID}
    courseId={courseId}
    locationId={unitId}
  />
);

interface UnitSidebarSlotProps {
  courseId: string;
  blockId: string;
  unitTitle?: string;
  readOnly?: boolean;
}

interface UnitSidebarBoxesProps extends UnitSidebarSlotProps {
  onNoConfig?: (selectorId: string) => void;
}

const UnitSidebarBoxes = ({
  courseId, blockId, unitTitle, readOnly, onNoConfig,
}: UnitSidebarBoxesProps) => (
  <>
    {DEFAULT_UNIT_SIDEBAR_BOXES.map(({ selectorId }) => (
      <ConfigurableAIAssistance
        key={selectorId}
        uiSlotSelectorId={selectorId}
        courseId={courseId}
        locationId={blockId}
        unitTitle={unitTitle}
        readOnly={readOnly}
        onNoConfig={() => onNoConfig?.(selectorId)}
      />
    ))}
  </>
);

/**
 * The AI boxes in the sidebar of Studio's old unit design, which hide when
 * unconfigured. "Legacy" is Authoring's name for that design: this is not about
 * legacy MFEs, and stays when support for those is dropped.
 */
export const LegacyUnitSidebarBoxes = ({ blockId, ...props }: UnitSidebarSlotProps) => (
  <UnitSidebarBoxes key={blockId} blockId={blockId} {...props} />
);

const UnitSidebarPageContent = (props: UnitSidebarSlotProps) => {
  const intl = useIntl();
  const [unconfiguredSelectorIds, setUnconfiguredSelectorIds] = useState<string[]>([]);
  const markUnconfigured = (selectorId: string) => {
    setUnconfiguredSelectorIds((current) => (
      current.includes(selectorId) ? current : [...current, selectorId]
    ));
  };

  return (
    <Stack gap={3} className="pt-3">
      <UnitSidebarBoxes {...props} onNoConfig={markUnconfigured} />
      {unconfiguredSelectorIds.length === DEFAULT_UNIT_SIDEBAR_BOXES.length && (
        <p className="small text-muted">
          {intl.formatMessage(messages['ai.extensions.unit.sidebar.not.configured'])}
        </p>
      )}
    </Stack>
  );
};

/**
 * The AI page of Studio's unit sidebar.
 *
 * Only the unit page itself can grey out a page's icon there, so the page is
 * always reachable and says when nothing is configured for the unit.
 */
export const UnitSidebarPage = ({ blockId, ...props }: UnitSidebarSlotProps) => (
  <UnitSidebarPageContent key={blockId} blockId={blockId} {...props} />
);
