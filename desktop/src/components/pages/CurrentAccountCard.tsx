/**
 * [INPUT]
 * - components/ui/* (POS: 头像、按钮、图标、额度条、徽标)
 * - domain/format::localPart (POS: 文案格式化)
 * - domain/lowQuota::bestReplacement (POS: 低额度判定)
 * - domain/quota::FAMILIES, FAMILY_LABEL, HEALTH_TEXT, healthOf, remaining, toneOf (POS: 额度读取)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/commands::openAccounts (POS: 用户命令)
 * - state/ide::CLIENT_LABELS, switchTargetOf, useIde (POS: 客户端与 IDE 启动)
 * - state/settings::useSettings (POS: 用户设置)
 * - state/useNow::useNow (POS: 当前时间钩子)
 * [OUTPUT]
 * - CurrentAccountCard: 当前账号卡片
 * [POS] 当前账号。仪表盘顶部：「切换」作用的客户端正在用哪个账号、它的两族额度，以及一键切换到
 *       剩余最多的账号、去账号页挑一个。
 */

import { localPart } from '../../domain/format';
import { bestReplacement } from '../../domain/lowQuota';
import { FAMILIES, FAMILY_LABEL, HEALTH_TEXT, healthOf, remaining, toneOf } from '../../domain/quota';
import { accountRegionDisplay } from '../../domain/region';
import { useAccounts } from '../../state/accounts';
import { openAccounts } from '../../state/commands';
import { CLIENT_LABELS, switchTargetOf, useIde } from '../../state/ide';
import { useSettings } from '../../state/settings';
import { useNow } from '../../state/useNow';
import { Avatar } from '../ui/Avatar';
import { Button } from '../ui/Button';
import { Icon } from '../ui/Icon';
import { QuotaBar } from '../ui/QuotaBar';
import { TierBadge } from '../ui/TierBadge';

export function CurrentAccountCard() {
  const snapshot = useAccounts((state) => state.snapshot);
  const preferred = useSettings((state) => state.switchTarget);
  const watch = useSettings((state) => state.watchFamily);
  const opening = useIde((state) => state.opening);
  const switchTo = useIde((state) => state.switchTo);
  const openCountryPage = useAccounts((state) => state.openCountryPage);
  const now = useNow(30_000);
  const clients = snapshot?.clients;
  const accounts = snapshot?.accounts ?? [];
  const target = switchTargetOf(clients, preferred);
  const status = target && clients ? clients[target] : null;
  const current = accounts.find((account) => account.email === status?.email);
  const best = bestReplacement(accounts, current?.email ?? '', watch, 0, now);
  const health = current ? healthOf(current) : null;

  if (!target || !status) {
    return (
      <div className="card current-card">
        <p className="muted">本机没有找到 Antigravity 客户端或 IDE。安装后即可在这里一键切换账号。</p>
      </div>
    );
  }

  return (
    <div className="card current-card" aria-label="当前账号">
      <div className="current-card__who">
        <span className="current-card__label">
          {CLIENT_LABELS[target]} · {status.running ? '运行中' : '未运行'} · 当前账号
        </span>
        {current ? (
          <div className="current-card__identity">
            <Avatar email={current.email} size={36} />
            <span className="current-card__email">{current.email}</span>
            <TierBadge tier={current.tier} />
            {(current.region_code || current.quota.state === 'unsupported_region') && (() => {
              const region = accountRegionDisplay(current);
              const toneClass = region.tone === 'muted' ? 'muted' : `tone-${region.tone}`;
              return (
                <button
                  type="button"
                  className={`region-pill ${toneClass}`}
                  title={region.title}
                  onClick={() => void openCountryPage(current.email)}
                >
                  <span>{region.text}</span>
                  <Icon name="external" size={11} />
                </button>
              );
            })()}
          </div>
        ) : (
          <div className="current-card__identity">
            <span className="current-card__email muted">
              {status.email ? `${status.email}（不在账号列表中）` : '未识别当前账号'}
            </span>
          </div>
        )}
      </div>
      <div className="current-card__quota">
        {current && health === 'ok'
          ? FAMILIES.map((family) => {
              const pct = remaining(current.quota, family, now);
              return (
                <div key={family} className="current-card__family">
                  <span>{FAMILY_LABEL[family]}</span>
                  <QuotaBar pct={pct} tone={toneOf(pct)} label={`当前账号 ${FAMILY_LABEL[family]} 剩余`} />
                  <span className={`current-card__pct tone-${toneOf(pct)}`}>
                    {pct === null ? '—' : `${String(pct)}%`}
                  </span>
                </div>
              );
            })
          : current && health !== 'ok' && health !== null && <span className="muted">{HEALTH_TEXT[health]}</span>}
      </div>
      <div className="current-card__actions">
        {best && (
          <Button
            variant="primary"
            busy={opening?.email === best.account.email}
            disabled={opening !== null}
            icon={<Icon name="rotate" size={14} />}
            title={`切换到剩余最多的账号 ${best.account.email}`}
            onClick={() => void switchTo(best.account.email)}
          >
            切换到 {localPart(best.account.email)}（{best.pct}%）
          </Button>
        )}
        <Button onClick={openAccounts}>选择其它账号</Button>
      </div>
    </div>
  );
}
