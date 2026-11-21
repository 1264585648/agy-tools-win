/**
 * [INPUT]
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Icon::Icon (POS: 图标)
 * - domain/catalog::modelName (POS: 账号模型清单判定)
 * - domain/format::localPart, tildePath (POS: 文案格式化)
 * - domain/palette::colorOf (POS: 账号配色)
 * - domain/session::currentAccount, isRotating (POS: 会话状态语义)
 * - domain/types::Session (POS: 领域类型)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/commands::requestCloseSession (POS: 用户命令)
 * - state/ui::useUi (POS: 界面状态)
 * [OUTPUT]
 * - SessionHeader: 会话标题栏
 * [POS] 会话标题栏。当前会话的标题栏：标题、目录、所用账号与模型，以及关闭按钮。
 */

import { modelName } from '../domain/catalog';
import { localPart, tildePath } from '../domain/format';
import { currentAccount, isRotating } from '../domain/session';
import type { Session } from '../domain/types';
import { colorOf } from '../domain/palette';
import { useAccounts } from '../state/accounts';
import { requestCloseSession } from '../state/commands';
import { useUi } from '../state/ui';
import { Button } from './ui/Button';
import { Icon } from './ui/Icon';

function AccountChip({ session }: { session: Session }) {
  const account = currentAccount(session);
  const color = useAccounts((state) => colorOf(state.colors, account));
  const rotating = isRotating(session);
  return (
    <span className="chip" title={account === '' ? undefined : account}>
      {account !== '' && <span className="dot" style={{ background: color }} />}
      {rotating ? (
        <>
          <Icon name="rotate" size={12} />
          自动轮换{account !== '' && ` · ${localPart(account)}`}
        </>
      ) : (
        `固定 · ${localPart(account)}`
      )}
    </span>
  );
}

export function SessionHeader({ session }: { session: Session }) {
  const home = useUi((state) => state.home);
  const modelLabel = useAccounts((state) => modelName(state.snapshot?.accounts ?? [], session.model));
  return (
    <header className="session-header" data-tauri-drag-region>
      <div className="session-header__where">
        <span className="session-header__title">{session.title}</span>
        <span className="session-header__path" title={session.cwd}>
          {tildePath(session.cwd, home)}
        </span>
      </div>
      <div className="session-header__chips">
        <AccountChip session={session} />
        <span className="chip">{session.model === '' ? '默认模型' : (modelLabel ?? session.model)}</span>
        <Button
          variant="ghost"
          small
          aria-label="关闭会话"
          title="关闭会话 ⌘W"
          icon={<Icon name="x" />}
          onClick={() => {
            requestCloseSession(session.id);
          }}
        />
      </div>
    </header>
  );
}
