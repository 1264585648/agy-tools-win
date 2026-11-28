/**
 * [INPUT]
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Icon::Icon (POS: 图标)
 * - components/ui/Menu::Menu, MenuItem (POS: 下拉菜单)
 * - domain/format::localPart (POS: 文案格式化)
 * - domain/quota::HEALTH_TEXT, healthOf, remaining (POS: 额度读取)
 * - domain/types::Account, ClientStatus, ClientTarget (POS: 领域类型)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/ide::CLIENT_LABELS, installedTargets, useIde (POS: 客户端与 IDE 启动)
 * - state/useNow::useNow (POS: 当前时间钩子)
 * [OUTPUT]
 * - ClientsCard: 客户端卡片
 * - accountItems: 「切换账号打开」菜单项
 * [POS] 客户端卡片。列出本机已安装的 Antigravity 客户端、是否运行与当前登录的账号；可直接打开，
 *       也可从菜单里选一个账号，切换后打开（运行中的客户端热切换，不关窗口）。
 */

import { localPart } from '../../domain/format';
import { HEALTH_TEXT, healthOf, remaining } from '../../domain/quota';
import type { Account, ClientStatus, ClientTarget } from '../../domain/types';
import { useAccounts } from '../../state/accounts';
import { CLIENT_LABELS, installedTargets, useIde } from '../../state/ide';
import { useNow } from '../../state/useNow';
import { Button } from '../ui/Button';
import { Icon } from '../ui/Icon';
import { Menu } from '../ui/Menu';
import type { MenuItem } from '../ui/Menu';

function quotaHint(account: Account, now: number): string {
  const health = healthOf(account);
  if (health !== 'ok') return HEALTH_TEXT[health];
  const pct = (value: number | null) => (value === null ? '—' : `${String(value)}%`);
  return `G ${pct(remaining(account.quota, 'gemini', now))} · C ${pct(remaining(account.quota, 'claude', now))}`;
}

/** One item per account: choosing it switches the client to that account and opens it. */
export function accountItems(
  accounts: readonly Account[],
  status: ClientStatus,
  now: number,
  busy: boolean,
  onPick: (email: string) => void,
): MenuItem[] {
  return accounts.map((account) => {
    const current = account.email === status.email;
    return {
      key: account.email,
      label: account.email,
      hint: current ? '当前' : quotaHint(account, now),
      active: current,
      // A login Google no longer accepts cannot be switched into a client.
      disabled: busy || !account.has_login || healthOf(account) === 'login',
      run: () => {
        onPick(account.email);
      },
    };
  });
}

function ClientRow({ target, status }: { target: ClientTarget; status: ClientStatus }) {
  const accounts = useAccounts((state) => state.snapshot?.accounts ?? []);
  const opening = useIde((state) => state.opening);
  const openClient = useIde((state) => state.open);
  const now = useNow(60_000);
  const label = CLIENT_LABELS[target];
  const busyHere = opening?.target === target;
  return (
    <li>
      <span className={`client-list__dot${status.running ? ' is-running' : ''}`} aria-hidden="true" />
      <span className="client-list__name">
        {label}
        {status.version && <span className="muted"> {status.version}</span>}
      </span>
      <span className="client-list__who" title={status.email}>
        {status.running ? '运行中 · ' : ''}
        {status.email ? localPart(status.email) : '未识别账号'}
      </span>
      {target !== 'acp' && (
        <Button
          small
          busy={busyHere && opening.email === ''}
          disabled={opening !== null}
          title={`用当前账号打开 ${label}`}
          onClick={() => void openClient(target)}
        >
          打开
        </Button>
      )}
      <Menu
        label={target === 'acp' ? '切换账号' : '切换账号打开'}
        ariaLabel={`选择账号并打开 ${label}`}
        icon={<Icon name="rotate" size={13} />}
        variant="secondary"
        busy={busyHere && opening.email !== ''}
        disabled={opening !== null || accounts.length === 0}
        title={
          status.running
            ? `${label} 运行中：选中的账号会热切换进去，不关窗口`
            : `把 ${label} 切换到选中的账号并打开`
        }
        items={accountItems(accounts, status, now, opening !== null, (email) => {
          void openClient(target, email);
        })}
      />
    </li>
  );
}

export function ClientsCard() {
  const clients = useAccounts((state) => state.snapshot?.clients);
  const targets = installedTargets(clients);
  return (
    <div className="card">
      <div className="card__head">
        <h2>客户端</h2>
        <span className="muted">选择账号即可切换并打开</span>
      </div>
      {targets.length === 0 ? (
        <p className="muted">本机没有找到 Antigravity 客户端或 IDE。</p>
      ) : (
        <ul className="client-list" aria-label="客户端">
          {targets.map(({ target, status }) => (
            <ClientRow key={target} target={target} status={status} />
          ))}
        </ul>
      )}
    </div>
  );
}
