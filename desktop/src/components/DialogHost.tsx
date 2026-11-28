/**
 * [INPUT]
 * - components/dialogs/AboutDialog::AboutDialog (POS: 关于应用对话框)
 * - components/dialogs/AccountMetaDialog::AccountMetaDialog (POS: 标签与备注)
 * - components/dialogs/AddAccountDialog::AddAccountDialog (POS: 添加账号对话框)
 * - components/dialogs/RemoveAccountsDialog::RemoveAccountsDialog (POS: 批量移除确认)
 * - components/dialogs/ImportTokensDialog::ImportTokensDialog (POS: RT 导入)
 * - components/dialogs/TokenDialog::TokenDialog (POS: 查看 RT)
 * - state/ui::Dialog, useUi (POS: 界面状态)
 * [OUTPUT]
 * - DialogHost: 对话框宿主
 * [POS] 对话框宿主。把对话框栈渲染成叠放的对话框，只有最上面一个可用。
 */

import { useUi } from '../state/ui';
import type { Dialog } from '../state/ui';
import { AboutDialog } from './dialogs/AboutDialog';
import { AccountMetaDialog } from './dialogs/AccountMetaDialog';
import { AddAccountDialog } from './dialogs/AddAccountDialog';
import { RemoveAccountsDialog } from './dialogs/RemoveAccountsDialog';
import { ImportTokensDialog } from './dialogs/ImportTokensDialog';
import { TokenDialog } from './dialogs/TokenDialog';

function Entry({ dialog, inert }: { dialog: Dialog; inert: boolean }) {
  switch (dialog.kind) {
    case 'account-token':
      return <TokenDialog email={dialog.email} inert={inert} />;
    case 'import-tokens':
      return <ImportTokensDialog inert={inert} />;
    case 'account-meta':
      return <AccountMetaDialog email={dialog.email} inert={inert} />;
    case 'remove-accounts':
      return <RemoveAccountsDialog emails={dialog.emails} inert={inert} />;
    case 'add-account':
      return <AddAccountDialog inert={inert} />;
    case 'about':
      return <AboutDialog inert={inert} />;
  }
}

/** The open dialogs, stacked; only the top one can be used. */
export function DialogHost() {
  const dialogs = useUi((state) => state.dialogs);
  return (
    <>
      {dialogs.map((dialog, index) => (
        <Entry
          key={`${String(index)}-${dialog.kind}`}
          dialog={dialog}
          inert={index < dialogs.length - 1}
        />
      ))}
    </>
  );
}
