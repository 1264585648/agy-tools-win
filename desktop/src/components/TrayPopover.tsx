/**
 * [INPUT]
 * - bridge::getBridge, loadBridge (POS: 后端桥入口)
 * - components/ui/Avatar::Avatar (POS: 账号头像)
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Gemini4Badge::Gemini4Badge (POS: Gemini 4 徽标)
 * - components/ui/Icon::Icon (POS: 图标)
 * - components/ui/QuotaBar::QuotaBar (POS: 额度条)
 * - components/ui/TierBadge::TierBadge (POS: 会员等级徽标)
 * - domain/format::ageLabel, localPart, resetLabel (POS: 文案格式化)
 * - domain/gemini4::hasGemini4 (POS: Gemini 4 支持判定)
 * - domain/quota::bucketPct, FAMILIES, FAMILY_LABEL, familyKeys, HEALTH_TEXT, healthOf, toneOf,
 *   WINDOW_LABELS (POS: 额度读取与自动选号)
 * - domain/region::REGION_MARK, regionOf (POS: 账号地区)
 * - domain/types::Account, Family (POS: 领域类型)
 * - domain/updateCheck::checkLatestRelease (POS: 更新检查)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/ui::useUi (POS: 界面状态)
 * [OUTPUT]
 * - TrayPopover: 状态栏悬浮卡片视图
 * [POS] 状态栏悬浮卡片。展示当前槽位、各账号会员等级、地区/IP、Gemini 4 标记以及 5 小时/每周双窗口额度进度条与重置倒计时。
 */

import { useEffect, useState } from 'react';
import { getBridge, loadBridge } from '../bridge';
import { ageLabel, localPart, resetLabel } from '../domain/format';
import { hasGemini4 } from '../domain/gemini4';
import {
  FAMILIES,
  FAMILY_LABEL,
  HEALTH_TEXT,
  WINDOW_LABELS,
  bucketPct,
  familyKeys,
  healthOf,
  toneOf,
} from '../domain/quota';
import { REGION_MARK, regionOf } from '../domain/region';
import type { Account, Family } from '../domain/types';
import { checkLatestRelease, type ReleaseUpdate } from '../domain/updateCheck';
import { useAccounts } from '../state/accounts';
import { useUi } from '../state/ui';
import { Avatar } from './ui/Avatar';
import { Button } from './ui/Button';
import { Gemini4Badge } from './ui/Gemini4Badge';
import { Icon } from './ui/Icon';
import { QuotaBar } from './ui/QuotaBar';
import { TierBadge } from './ui/TierBadge';

const TICK_MS = 30_000;

function PopoverFamilyRow({ account, family, now }: { account: Account; family: Family; now: number }) {
  const keys = familyKeys(family);
  const buckets = [account.quota.buckets?.[keys[0]], account.quota.buckets?.[keys[1]]] as const;

  return (
    <div className="tray-family">
      <div className="tray-family__head">{FAMILY_LABEL[family]}</div>
      <div className="tray-family__windows">
        {([0, 1] as const).map((index) => {
          const bucket = buckets[index];
          const pct = bucketPct(bucket, now);
          const tone = toneOf(pct);
          return (
            <div key={keys[index]} className="tray-window">
              <div className="tray-window__meta">
                <span className="tray-window__label">{WINDOW_LABELS[index]}</span>
                <span className={`tray-window__pct tone-${tone}`}>
                  {pct === null ? '—' : `${String(pct)}%`}
                </span>
              </div>
              <QuotaBar pct={pct} tone={tone} label={`${FAMILY_LABEL[family]} ${WINDOW_LABELS[index]}额度`} />
              <div className="tray-window__reset">{bucket ? resetLabel(bucket.reset, now) : ''}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function PopoverAccountCard({
  account,
  isSlot,
  now,
}: {
  account: Account;
  isSlot: boolean;
  now: number;
}) {
  const health = healthOf(account);
  const region = regionOf(account);
  const showQuota = health === 'ok' || (health === 'unreachable' && account.quota.buckets !== undefined);

  return (
    <div className={`tray-card ${isSlot ? 'tray-card--active' : ''}`}>
      <div className="tray-card__head">
        <Avatar email={account.email} size={24} />
        <div className="tray-card__identity">
          <div className="tray-card__top">
            <span className="tray-card__name" title={account.email}>
              {localPart(account.email)}
            </span>
            {isSlot && <span className="tray-pill tray-pill--active">当前槽位</span>}
            {account.in_rotation && health !== 'login' && health !== 'region' && health !== 'unavailable' && (
              <span className="tray-rot" title="参与自动轮换">
                <Icon name="rotate" size={11} />
              </span>
            )}
          </div>
          <div className="tray-card__badges">
            <TierBadge tier={account.tier} />
            {region !== 'unknown' && (
              <span className={`badge badge--${REGION_MARK[region].tone}`}>
                {REGION_MARK[region].label}
              </span>
            )}
            {account.region_code && <span className="tray-ip">IP: {account.region_code}</span>}
            <Gemini4Badge support={hasGemini4(account)} />
          </div>
        </div>
      </div>

      {showQuota ? (
        <div className="tray-card__quotas">
          {FAMILIES.map((family) => (
            <PopoverFamilyRow key={family} account={account} family={family} now={now} />
          ))}
        </div>
      ) : (
        <div className={`tray-card__note ${health === 'pending' ? '' : 'tray-card__note--warn'}`}>
          <Icon name={health === 'pending' ? 'refresh' : 'alert'} size={13} />
          <span>{HEALTH_TEXT[health]}</span>
        </div>
      )}
    </div>
  );
}

export function TrayPopover() {
  const snapshot = useAccounts((state) => state.snapshot);
  const refresh = useAccounts((state) => state.refresh);
  const refreshedAt = useAccounts((state) => state.refreshedAt);
  const [ready, setReady] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [update, setUpdate] = useState<ReleaseUpdate | null>(null);

  useEffect(() => {
    let stopRefresh: (() => void) | undefined;
    let stopSync: (() => void) | undefined;
    const alive = { current: true };

    void loadBridge().then(async (bridge) => {
      stopRefresh = bridge.onRefresh((event) => {
        useAccounts.getState().handleRefresh(event);
      });
      stopSync = bridge.onTraySync?.(() => {
        void useAccounts.getState().reload();
      });
      await useAccounts.getState().reload();
      if (!alive.current) return;
      setReady(true);
      if (!import.meta.env.VITEST) {
        void checkLatestRelease().then((next) => {
          if (alive.current && next) setUpdate(next);
        });
      }
    });

    const timer = setInterval(() => {
      setNow(Date.now());
    }, TICK_MS);

    return () => {
      alive.current = false;
      clearInterval(timer);
      stopRefresh?.();
      stopSync?.();
    };
  }, []);

  const accounts = snapshot?.accounts ?? [];
  const slotEmail = snapshot?.slot_email ?? null;
  const busy = refresh !== null;
  const freshLabel =
    busy && refresh.total > 0
      ? `正在刷新 ${String(refresh.position)}/${String(refresh.total)}…`
      : busy
        ? '正在刷新额度…'
        : refreshedAt > 0
          ? `额度更新于 ${ageLabel(refreshedAt)}`
          : '等待刷新';

  return (
    <div className="tray-popover">
      <header className="tray-header" data-tauri-drag-region>
        <div className="tray-header__title">
          <span className="tray-header__brand">Agy 管家</span>
          <span className="tray-header__slot">
            {slotEmail ? `槽位：${localPart(slotEmail)}` : '未登录'}
          </span>
        </div>
        <div className="tray-header__actions">
          <Button
            variant="ghost"
            small
            title="刷新全部额度"
            aria-label="刷新额度"
            disabled={busy}
            icon={
              <span className={busy ? 'spin' : undefined}>
                <Icon name="refresh" size={14} />
              </span>
            }
            onClick={() => {
              void useAccounts.getState().refreshQuota(true);
            }}
          />
          <Button
            variant="ghost"
            small
            title="打开主窗口"
            aria-label="打开主窗口"
            icon={<Icon name="external" size={14} />}
            onClick={() => {
              void (getBridge().showMain?.() ?? Promise.resolve());
            }}
          />
        </div>
      </header>

      <div className="tray-list">
        {!ready ? (
          <div className="tray-empty">正在读取账号信息…</div>
        ) : accounts.length === 0 ? (
          <div className="tray-empty">还没有添加任何账号，请打开主窗口添加。</div>
        ) : (
          accounts.map((account) => (
            <PopoverAccountCard
              key={account.email}
              account={account}
              isSlot={account.email === slotEmail}
              now={now}
            />
          ))
        )}
      </div>

      {update && (
        <button
          type="button"
          className="tray-update"
          onClick={() => {
            void getBridge().openUrl(update.url);
          }}
        >
          <Icon name="spark" size={13} />
          <span>发现新版本 v{update.version} · 点击查看</span>
        </button>
      )}

      <footer className="tray-footer">
        <span className="tray-footer__meta">{freshLabel}</span>
        <div className="tray-footer__actions">
          <Button
            small
            onClick={() => {
              void (getBridge().showMain?.() ?? Promise.resolve());
            }}
          >
            打开主窗口
          </Button>
          <Button
            variant="ghost"
            small
            onClick={() => {
              const ui = useUi.getState();
              ui.setBoot({ phase: 'ready' });
              void getBridge().quit();
            }}
          >
            退出
          </Button>
        </div>
      </footer>
    </div>
  );
}
