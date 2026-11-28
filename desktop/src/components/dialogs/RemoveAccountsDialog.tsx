/**
 * [INPUT]
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Dialog::Dialog (POS: 对话框外壳)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/ui::useUi (POS: 界面状态)
 * [OUTPUT]
 * - RemoveAccountsDialog: 批量移除账号的确认对话框
 * [POS] 批量移除确认。列出要移除的账号，说明会一并删掉保存的登录与备注，确认后一次移除。
 */

import { useState } from 'react';
import { useAccounts } from '../../state/accounts';
import { useUi } from '../../state/ui';
import { Button } from '../ui/Button';
import { Dialog } from '../ui/Dialog';

export function RemoveAccountsDialog({ emails, inert }: { emails: readonly string[]; inert: boolean }) {
  const close = useUi((state) => state.close);
  const notify = useUi((state) => state.notify);
  const removeMany = useAccounts((state) => state.removeMany);
  const [busy, setBusy] = useState(false);

  const confirm = async () => {
    setBusy(true);
    const done = await removeMany(emails);
    setBusy(false);
    if (!done) return;
    notify(`已移除 ${String(emails.length)} 个账号`, 'success');
    close();
  };

  return (
    <Dialog
      title={`移除 ${String(emails.length)} 个账号？`}
      inert={inert}
      onClose={close}
      dismissible={!busy}
      width={460}
      footer={
        <>
          <Button disabled={busy} onClick={close}>
            取消
          </Button>
          <Button variant="danger" busy={busy} onClick={() => void confirm()}>
            移除
          </Button>
        </>
      }
    >
      <p className="muted">
        会从 Agy 管家里删除这些账号保存的登录、标签与备注。Google 账号本身不受影响，之后可以重新添加。
        需要的话先导出它们的 RT。
      </p>
      <ul className="remove-list">
        {emails.map((email) => (
          <li key={email}>{email}</li>
        ))}
      </ul>
    </Dialog>
  );
}
