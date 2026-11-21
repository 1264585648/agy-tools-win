/**
 * [INPUT]
 * - components/AccountRow::AccountRow (POS: 账号行)
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Icon::Icon (POS: 图标)
 * - domain/format::ageLabel (POS: 文案格式化)
 * - domain/quota::WINDOW_LABELS, healthOf (POS: 额度读取与自动选号)
 * - domain/types::Account (POS: 领域类型)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/commands::openAccounts (POS: 用户命令)
 * - state/ui::useUi (POS: 界面状态)
 * - state/useNow::useNow (POS: 当前时间钩子)
 * [OUTPUT]
 * - AccountsPanel: 账号概览
 * [POS] 账号概览。侧栏底部：逐个账号列出两个家族的额度详情与数据新鲜度，可刷新额度、进入账号
 *       管理；没有账号时引导添加。
 */

import { ageLabel } from '../domain/format';
import { WINDOW_LABELS, healthOf } from '../domain/quota';
import type { Account } from '../domain/types';
import { useAccounts } from '../state/accounts';
import { openAccounts } from '../state/commands';
import { useNow } from '../state/useNow';
import { useUi } from '../state/ui';
import { AccountRow } from './AccountRow';
import { Button } from './ui/Button';
import { Icon } from './ui/Icon';

/** Names the two windows once for the whole list instead of in every row. */
function WindowHeads() {
  return (
    <div className="quota-grid panel__columns" aria-hidden="true">
      <span />
      {WINDOW_LABELS.map((label) => (
        <span key={label}>{label}</span>
      ))}
    </div>
  );
}

function Freshness({ accounts, now }: { accounts: Account[]; now: number }) {
  const progress = useAccounts((state) => state.refresh);
  if (progress) {
    const detail = progress.total > 0 ? ` ${String(progress.position)}/${String(progress.total)}` : '';
    return <span>正在更新额度{detail}</span>;
  }
  const checked = Math.max(0, ...accounts.map((account) => account.quota.checked_at ?? 0));
  return <span>{checked > 0 ? `额度更新于 ${ageLabel(now / 1000 - checked)}` : '额度尚未更新'}</span>;
}

export function AccountsPanel() {
  const snapshot = useAccounts((state) => state.snapshot);
  const refreshing = useAccounts((state) => state.refresh !== null);
  const refreshQuota = useAccounts((state) => state.refreshQuota);
  const openDialog = useUi((state) => state.open);
  const now = useNow();
  const accounts = snapshot?.accounts ?? [];
  return (
    <section className="panel panel--accounts" aria-label="账号">
      <div className="panel__head">
        <h3 className="panel__title">账号</h3>
        <div className="panel__tools">
          <Button
            variant="ghost"
            small
            aria-label="刷新额度"
            title="刷新额度"
            busy={refreshing}
            icon={<Icon name="refresh" size={13} />}
            onClick={() => void refreshQuota(true)}
          />
          <Button variant="ghost" small onClick={openAccounts}>
            管理
          </Button>
        </div>
      </div>
      {accounts.length === 0 ? (
        <div className="panel__empty">
          <p>还没有账号</p>
          <Button
            small
            icon={<Icon name="plus" size={13} />}
            onClick={() => {
              openDialog({ kind: 'add-account' });
            }}
          >
            添加账号
          </Button>
        </div>
      ) : (
        <>
          <div className="account-scroll">
            {accounts.some((account) => healthOf(account) === 'ok') && <WindowHeads />}
            <ul className="account-list">
              {accounts.map((account) => (
                <AccountRow key={account.email} account={account} now={now} />
              ))}
            </ul>
          </div>
          <p className="panel__foot">
            <Freshness accounts={accounts} now={now} />
          </p>
        </>
      )}
    </section>
  );
}
