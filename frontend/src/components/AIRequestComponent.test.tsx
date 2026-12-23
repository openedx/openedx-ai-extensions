import { act, fireEvent, screen } from '@testing-library/react';
import { renderWrapper as render } from '../setupTest';
import AIRequestComponent from './AIRequestComponent';

describe('AIRequestComponent', () => {
  it('handles the rejection of a failed request, which its parent displays', async () => {
    // A thenable rather than a promise: it tells whether a rejection handler
    // was attached, without leaving an unhandled rejection behind if not.
    const then = jest.fn((_resolve, reject) => reject?.(new Error('misconfigured')));
    const onAskAI = jest.fn(() => ({ then }) as unknown as Promise<void>);

    render(<AIRequestComponent isLoading={false} hasAsked={false} disabled={false} onAskAI={onAskAI} />);
    await act(async () => { fireEvent.click(screen.getByRole('button')); });

    expect(onAskAI).toHaveBeenCalledTimes(1);
    expect(then).toHaveBeenCalledWith(expect.any(Function), expect.any(Function));
  });
});
