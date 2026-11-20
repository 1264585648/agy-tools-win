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
