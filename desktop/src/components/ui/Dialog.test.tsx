import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { Dialog } from './Dialog';

function Page({ dismissible = true, onClose }: { dismissible?: boolean; onClose?: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        onClick={() => {
          setOpen(true);
        }}
      >
        打开
      </button>
      <button>别处</button>
      {open && (
        <Dialog
          title="设置"
          dismissible={dismissible}
          onClose={() => {
            onClose?.();
            setOpen(false);
          }}
          footer={<button>确定</button>}
        >
          <input aria-label="名称" />
        </Dialog>
      )}
    </>
  );
}

describe('Dialog', () => {
  it('moves focus to its first field and gives it back to the opener when closed', async () => {
    const user = userEvent.setup();
    render(<Page />);
    const opener = screen.getByRole('button', { name: '打开' });

    await user.click(opener);
    expect(screen.getByRole('textbox', { name: '名称' })).toHaveFocus();

    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });

  it('does not take focus back from something that claimed it while the dialog was closing', async () => {
    const user = userEvent.setup();
    render(
      <Page
        onClose={() => {
          screen.getByRole('button', { name: '别处' }).focus();
        }}
      />,
    );
    await user.click(screen.getByRole('button', { name: '打开' }));

    await user.keyboard('{Escape}');

    expect(screen.getByRole('button', { name: '别处' })).toHaveFocus();
  });

  it('keeps Tab inside, wrapping from the last control to the first', async () => {
    const user = userEvent.setup();
    render(<Page />);
    await user.click(screen.getByRole('button', { name: '打开' }));
    const confirm = screen.getByRole('button', { name: '确定' });
    const close = screen.getByRole('button', { name: '关闭' });

    await user.tab();
    expect(confirm).toHaveFocus();
    await user.tab();
    expect(close).toHaveFocus();
    await user.tab({ shift: true });
    expect(confirm).toHaveFocus();
  });

  it('closes when the dimmed area around it is clicked', async () => {
    const onClose = vi.fn();
    const user = userEvent.setup();
    render(<Page onClose={onClose} />);
    await user.click(screen.getByRole('button', { name: '打开' }));

    const scrim = screen.getByRole('dialog').parentElement as HTMLElement;
    await user.pointer({ keys: '[MouseLeft]', target: scrim });

    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('cannot be dismissed while something must finish first', async () => {
    const onClose = vi.fn();
    const user = userEvent.setup();
    render(<Page dismissible={false} onClose={onClose} />);
    await user.click(screen.getByRole('button', { name: '打开' }));

    await user.keyboard('{Escape}');

    expect(onClose).not.toHaveBeenCalled();
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: '关闭' })).not.toBeInTheDocument();
  });
});
