/**
 * [INPUT]
 * - components/ui/Avatar::Avatar (POS: 账号头像)
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Gemini4Badge::Gemini4Badge (POS: Gemini 4 徽标)
 * - components/ui/Icon::Icon (POS: 图标)
 * - components/ui/QuotaBar::QuotaBar (POS: 额度条)
 * - domain/format::ageLabel, localPart (POS: 文案格式化)
 * - domain/gemini4::hasGemini4 (POS: Gemini 4 支持判定)
 * - domain/quota::FAMILY_LABEL, HEALTH_TEXT, healthOf, remaining, toneOf (POS: 额度读取与自动选号)
 * - domain/types::Account, Family (POS: 领域类型)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/commands::openAccounts (POS: 用户命令)
 * - state/ui::useUi (POS: 界面状态)
 * - state/useNow::useNow (POS: 当前时间钩子)
 * [OUTPUT]
 * - AccountsPanel: 账号概览
 * [POS] 账号概览。侧栏底部：按家族显示各账号的额度与数据新鲜度，可刷新额度、进入账号管理；
 *       没有账号时引导添加。
 */

import { HEALTH_TEXT, FAMILY_LABEL, healthOf, remaining, toneOf } from '../domain/quota';
import { ageLabel, localPart } from '../domain/format';
import { hasGemini4 } from '../domain/gemini4';
import type { Account, Family } from '../domain/types';
import { useAccounts } from '../state/accounts';
import { openAccounts } from '../state/commands';
import { useNow } from '../state/useNow';
import { useUi } from '../state/ui';
import { Avatar } from './ui/Avatar';
import { Button } from './ui/Button';
import { Gemini4Badge } from './ui/Gemini4Badge';
import { Icon } from './ui/Icon';
import { QuotaBar } from './ui/QuotaBar';

const FAMILIES: Family[] = ['gemini', 'claude'];

function AccountRow({ account, family, now }: { account: Account; family: Family; now: number }) {
  const health = healthOf(account);
  const pct = remaining(account.quota, family, now);
  const tone = toneOf(pct);
  const label = `${localPart(account.email)} 的 ${FAMILY_LABEL[family]} 额度`;
  return (
    <li>
      <button className="account-row" onClick={openAccounts} title={account.email}>
        <Avatar email={account.email} size={20} />
        <span className="account-row__body">
          <span className="account-row__line">
            <span className="account-row__name">{localPart(account.email)}</span>
            <Gemini4Badge support={hasGemini4(account)} compact />
            {account.in_rotation && health !== 'login' && (
              <span className="account-row__rotation" title="参与自动轮换">
                <Icon name="rotate" size={11} />
              </span>
            )}
            {health === 'ok' || health === 'unreachable' ? (
              <span className={`account-row__pct tone-${tone}`}>
                {pct === null ? '—' : `${String(pct)}%`}
              </span>
            ) : (
              <span className="account-row__note">{HEALTH_TEXT[health]}</span>
            )}
          </span>
          {(health === 'ok' || health === 'unreachable') && (
            <QuotaBar pct={pct} tone={tone} label={label} />
          )}
        </span>
      </button>
    </li>
  );
}

function FamilyToggle() {
  const family = useUi((state) => state.family);
  const setFamily = useUi((state) => state.setFamily);
  return (
    <div className="segmented" role="group" aria-label="查看哪类模型的额度">
      {FAMILIES.map((item) => (
        <button
          key={item}
          className={item === family ? 'is-selected' : ''}
          aria-pressed={item === family}
          onClick={() => {
            setFamily(item);
          }}
        >
          {FAMILY_LABEL[item]}
        </button>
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
  const family = useUi((state) => state.family);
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
          <FamilyToggle />
          <ul className="account-list">
            {accounts.map((account) => (
              <AccountRow key={account.email} account={account} family={family} now={now} />
            ))}
          </ul>
          <p className="panel__foot">
            <Freshness accounts={accounts} now={now} />
          </p>
        </>
      )}
    </section>
  );
}
