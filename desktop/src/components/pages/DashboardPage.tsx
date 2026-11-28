/**
 * [INPUT]
 * - components/SwitchControl::SwitchControl (POS: 切换按钮)
 * - components/pages/PageHeader::PageHeader (POS: 页面标题栏)
 * - components/ui/* (POS: 头像、按钮、图标、额度条、徽标)
 * - domain/format::localPart (POS: 文案格式化)
 * - domain/overview::overview (POS: 账号总览)
 * - domain/quota::FAMILIES, FAMILY_LABEL, HEALTH_TEXT, healthOf, remaining, toneOf (POS: 额度读取)
 * - domain/types::Account, ClientTarget (POS: 领域类型)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - components/pages/ClientsCard::ClientsCard (POS: 客户端卡片)
 * - components/pages/CurrentAccountCard::CurrentAccountCard (POS: 当前账号)
 * - state/commands::openAccounts (POS: 用户命令)
 * - state/useNow::useNow (POS: 当前时间钩子)
 * [OUTPUT]
 * - DashboardPage: 仪表盘
 * [POS] 仪表盘。顶部是当前账号与一键切换，下面是账号数量统计、两个家族的平均剩余与推荐账号（可一键
 *       切换）、各客户端当前登录的账号（可切换账号打开），以及全部账号的额度速览。
 */

import { localPart } from '../../domain/format';
import { overview } from '../../domain/overview';
import { FAMILIES, FAMILY_LABEL, HEALTH_TEXT, healthOf, remaining, toneOf } from '../../domain/quota';
import type { Account, Family } from '../../domain/types';
import { useAccounts } from '../../state/accounts';
import { openAccounts } from '../../state/commands';
import { useUi } from '../../state/ui';
import { useNow } from '../../state/useNow';
import { SwitchControl } from '../SwitchControl';
import { Avatar } from '../ui/Avatar';
import { Button } from '../ui/Button';
import { Icon } from '../ui/Icon';
import { QuotaBar } from '../ui/QuotaBar';
import { TierBadge } from '../ui/TierBadge';
import { ClientsCard } from './ClientsCard';
import { CurrentAccountCard } from './CurrentAccountCard';
import { PageHeader } from './PageHeader';

function Stat({ label, value, tone }: { label: string; value: number; tone?: string }) {
  return (
    <button type="button" className="stat" onClick={openAccounts}>
      <span className={`stat__value${tone ? ` tone-${tone}` : ''}`}>{value}</span>
      <span className="stat__label">{label}</span>
    </button>
  );
}

function FamilyCard({ family, average, best }: {
  family: Family;
  average: number | null;
  best: { account: Account; pct: number } | null;
}) {
  const clients = useAccounts((state) => state.snapshot?.clients);
  return (
    <div className="card family-card">
      <div className="card__head">
        <h2>{FAMILY_LABEL[family]}</h2>
        <span className={`family-card__avg tone-${toneOf(average)}`}>
          {average === null ? '—' : `平均剩余 ${String(average)}%`}
        </span>
      </div>
      <QuotaBar pct={average} tone={toneOf(average)} label={`${FAMILY_LABEL[family]} 平均剩余额度`} />
      {best ? (
        <div className="family-card__best">
          <Avatar email={best.account.email} size={24} />
          <div className="family-card__who">
            <span className="muted">推荐账号</span>
            <span title={best.account.email}>{localPart(best.account.email)}</span>
          </div>
          <span className={`family-card__pct tone-${toneOf(best.pct)}`}>{best.pct}%</span>
          <SwitchControl account={best.account} clients={clients} />
        </div>
      ) : (
        <p className="muted">暂时没有可用的账号</p>
      )}
    </div>
  );
}

function QuotaGlance({ accounts, now }: { accounts: readonly Account[]; now: number }) {
  const sorted = [...accounts].sort(
    (a, b) => (remaining(b.quota, null, now) ?? -1) - (remaining(a.quota, null, now) ?? -1),
  );
  return (
    <div className="card glance">
      <div className="card__head">
        <h2>额度速览</h2>
        <Button small variant="ghost" onClick={openAccounts}>
          全部账号
          <Icon name="chevron" size={12} />
        </Button>
      </div>
      <ul className="glance__list">
        {sorted.map((account) => {
          const health = healthOf(account);
          return (
            <li key={account.email} className={health === 'ok' ? undefined : 'is-muted'}>
              <Avatar email={account.email} size={20} />
              <span className="glance__name" title={account.email}>
                {localPart(account.email)}
              </span>
              <TierBadge tier={account.tier} />
              {health === 'ok' ? (
                FAMILIES.map((family) => {
                  const pct = remaining(account.quota, family, now);
                  return (
                    <span key={family} className="glance__family">
                      <span className="glance__label">{family === 'gemini' ? 'G' : 'C'}</span>
                      <QuotaBar pct={pct} tone={toneOf(pct)} label={`${account.email} ${FAMILY_LABEL[family]}`} />
                      <span className={`glance__pct tone-${toneOf(pct)}`}>{pct === null ? '—' : `${String(pct)}%`}</span>
                    </span>
                  );
                })
              ) : (
                <span className="glance__note">{HEALTH_TEXT[health]}</span>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function DashboardPage() {
  const accounts = useAccounts((state) => state.snapshot?.accounts ?? []);
  const refreshing = useAccounts((state) => state.refresh !== null);
  const refreshQuota = useAccounts((state) => state.refreshQuota);
  const openDialog = useUi((state) => state.open);
  const now = useNow(30_000);
  const stats = overview(accounts, now);

  return (
    <section className="page" aria-label="仪表盘">
      <PageHeader title="仪表盘" subtitle="账号额度与各客户端的登录状态">
        <Button busy={refreshing} icon={<Icon name="refresh" />} onClick={() => void refreshQuota(true)}>
          刷新额度
        </Button>
        <Button
          variant="primary"
          icon={<Icon name="plus" />}
          onClick={() => {
            openDialog({ kind: 'add-account' });
          }}
        >
          添加账号
        </Button>
      </PageHeader>
      <div className="page__body dashboard">
        <CurrentAccountCard />
        <div className="stats">
          <Stat label="账号" value={stats.total} />
          <Stat label="可用" value={stats.usable} tone="good" />
          <Stat label="额度低" value={stats.low} tone={stats.low > 0 ? 'warn' : undefined} />
          <Stat label="异常" value={stats.problem} tone={stats.problem > 0 ? 'low' : undefined} />
        </div>
        <div className="dashboard__families">
          {FAMILIES.map((family) => (
            <FamilyCard key={family} family={family} {...stats.families[family]} />
          ))}
        </div>
        <div className="dashboard__split">
          <ClientsCard />
          {accounts.length > 0 && <QuotaGlance accounts={accounts} now={now} />}
        </div>
      </div>
    </section>
  );
}
