import { fireEvent, screen } from '@testing-library/react';
import { renderWrapper as render } from '../setupTest';
import app from './app';
import { LegacyUnitSidebarBoxes, UnitAssistant, UnitSidebarPage } from './widgets';

let mockMounts = 0;

jest.mock('@edx/frontend-platform/logging', () => ({ logError: jest.fn(), logInfo: jest.fn() }));

jest.mock('@openedx/frontend-base', () => ({
  WidgetOperationTypes: {
    APPEND: 'widgetAppend',
    INSERT_AFTER: 'widgetInsertAfter',
    OPTIONS: 'widgetOptions',
  },
  // The original that frontend-base copied.
  ErrorBoundary: jest.requireActual('@edx/frontend-platform/react').ErrorBoundary,
}), { virtual: true });

jest.mock('../ai-extensions-settings', () => ({
  AIExtensionsCard: () => { throw new Error('broken widget'); },
}));

jest.mock('../ConfigurableAIAssistance', () => {
  const { useState } = jest.requireActual('react');
  // Named so that the linter sees a component, which may call hooks.
  const MockAIAssistance = ({
    uiSlotSelectorId, courseId, locationId, onNoConfig,
  }: any) => {
    const [mount] = useState(() => { mockMounts += 1; return mockMounts; });
    return (
      <button
        type="button"
        data-selector={uiSlotSelectorId}
        data-course={courseId}
        data-location={locationId}
        data-mount={mount}
        onClick={onNoConfig}
      >
        box
      </button>
    );
  };
  return { __esModule: true, default: MockAIAssistance };
});

const courseId = 'course-v1:edunext+01+2026';
const box = () => screen.getByRole('button', { name: 'box' });

describe('aiExtensionsApp', () => {
  it('fills the slots of Learning and Authoring', () => {
    expect(app.slots?.map(({ slotId, op }) => [slotId, op])).toEqual([
      ['org.openedx.frontend.slot.learning.unitTitle.v1', 'widgetInsertAfter'],
      ['org.openedx.frontend.slot.authoring.unitSidebar.v1', 'widgetAppend'],
      ['org.openedx.frontend.slot.authoring.unitSidebar.v1', 'widgetOptions'],
      ['org.openedx.frontend.slot.authoring.legacyUnitSidebar.v1', 'widgetAppend'],
      ['org.openedx.frontend.slot.authoring.additionalCoursePlugin.v1', 'widgetAppend'],
    ]);
  });

  it('gives the sidebar page the icon and title that make it a page', () => {
    const [page, options] = app.slots!.filter(({ slotId }) => slotId.endsWith('.unitSidebar.v1')) as any[];
    expect(options.relatedId).toBe(page.id);
    expect(options.options).toEqual({
      pageKey: 'aiExtensions',
      icon: expect.anything(),
      title: expect.objectContaining({ id: 'ai.extensions.unit.sidebar.title' }),
    });
  });
});

describe('widget errors', () => {
  it('stay inside the widget', () => {
    // React reports the caught error on the console.
    const consoleError = jest.spyOn(console, 'error').mockImplementation(() => {});
    const { component: Card } = app.slots!.find(({ slotId }) => slotId.endsWith('.additionalCoursePlugin.v1')) as any;
    render(<><p>the page</p><Card /></>);
    expect(screen.getByText('the page')).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('An unexpected error occurred');
    consoleError.mockRestore();
  });
});

describe('widgets', () => {
  it.each([
    ['UnitAssistant', <UnitAssistant courseId={courseId} unitId="unit-1" />, 'ai-assist-button'],
    ['UnitSidebarPage', <UnitSidebarPage courseId={courseId} blockId="unit-1" />,
      'ai-assist-button-course-outline-sidebar'],
    ['LegacyUnitSidebarBoxes', <LegacyUnitSidebarBoxes courseId={courseId} blockId="unit-1" />,
      'ai-assist-button-course-outline-sidebar'],
  ])('%s sends the legacy selector and its unit', (_name, widget, selector) => {
    render(widget);
    expect(box()).toHaveAttribute('data-selector', selector);
    expect(box()).toHaveAttribute('data-course', courseId);
    expect(box()).toHaveAttribute('data-location', 'unit-1');
  });

  it('starts over when the unit changes', () => {
    const { rerender } = render(<UnitAssistant courseId={courseId} unitId="unit-1" />);
    const before = box().getAttribute('data-mount');
    rerender(<UnitAssistant courseId={courseId} unitId="unit-2" />);
    expect(box().getAttribute('data-mount')).not.toBe(before);
  });

  it('says so on the sidebar page when nothing is configured', () => {
    render(<UnitSidebarPage courseId={courseId} blockId="unit-1" />);
    expect(screen.queryByText(/No AI tools are configured/)).not.toBeInTheDocument();
    fireEvent.click(box());
    expect(screen.getByText(/No AI tools are configured/)).toBeInTheDocument();
  });
});
