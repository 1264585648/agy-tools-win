/**
 * [INPUT]
 * - components/ui/Avatar::Avatar (POS: 账号头像)
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Gemini4Badge::Gemini4Badge (POS: Gemini 4 徽标)
 * - components/ui/Icon::Icon (POS: 图标)
 * - components/ui/QuotaBar::QuotaBar (POS: 额度条)
 * - components/ui/Switch::Switch (POS: 开关)
 * - components/ui/TierBadge::TierBadge (POS: 会员等级徽标)
 * - domain/format::localPart, resetLabel (POS: 文案格式化)
 * - domain/gemini4::hasGemini4, isGemini4, modelsOf (POS: Gemini 4 支持判定)
 * - domain/quota::bucketPct, FAMILIES, FAMILY_LABEL, familyKeys, HEALTH_TEXT, healthOf, remaining,
 *   selectable, staleReason, toneOf, WINDOW_LABELS (POS: 额度读取与自动选号)
 * - domain/region::REGION_MARK, regionOf, RESTRICTED_NOTE (POS: 账号地区)
 * - domain/types::Account, Family (POS: 领域类型)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/ide::useIde (POS: 桌面客户端状态)
 * - state/ui::useUi (POS: 界面状态)
 * [OUTPUT]
 * - AccountCard: 账号卡片
 * [POS] 账号卡片。一个账号的卡片：会员类型与地区受限提示、Gemini 4 Neon/Carbon 标记、各家族额度、轮换开关、
 *       重新登录与移除。
 */

import { Fragment, useEffect, useRef, useState } from 'react';
import { getBridge } from '../../bridge';
import { resetLabel, localPart } from '../../domain/format';
import { hasGemini4, isGemini4, modelsOf } from '../../domain/gemini4';
import {
  FAMILIES,
  FAMILY_LABEL,
  HEALTH_TEXT,
  WINDOW_LABELS,
  bucketPct,
  familyKeys,
  healthOf,
  remaining,
  selectable,
  staleReason,
  toneOf,
} from '../../domain/quota';
import { REGION_MARK, RESTRICTED_NOTE, regionOf } from '../../domain/region';
import type { Account, ClientTarget, Family } from '../../domain/types';
import { useAccounts } from '../../state/accounts';
import {
  CLIENT_LABELS,
  CLIENT_SHORT_LABELS,
  installedTargets,
  useIde,
} from '../../state/ide';
import type { InstalledTarget } from '../../state/ide';
import { useUi } from '../../state/ui';
import { Avatar } from '../ui/Avatar';
import { Button } from '../ui/Button';
import { Gemini4Badge } from '../ui/Gemini4Badge';
import { Icon } from '../ui/Icon';
import { QuotaBar } from '../ui/QuotaBar';
import { Switch } from '../ui/Switch';
import { TierBadge } from '../ui/TierBadge';

function QuotaRow({
  account,
  family,
  index,
  now,
}: {
  account: Account;
  family: Family;
  index: 0 | 1;
  now: number;
}) {
  const bucket = account.quota.buckets?.[familyKeys(family)[index]];
  const pct = bucketPct(bucket, now);
  const tone = toneOf(pct);
  return (
    <div className="quota-row">
      <span className="quota-row__window">{WINDOW_LABELS[index]}</span>
      <QuotaBar pct={pct} tone={tone} label={`${FAMILY_LABEL[family]} ${WINDOW_LABELS[index]}额度`} />
      <span className={`quota-row__pct tone-${tone}`}>{pct === null ? '—' : `${String(pct)}%`}</span>
      <span className="quota-row__reset">{bucket ? resetLabel(bucket.reset, now) : ''}</span>
    </div>
  );
}

/** The account's own models of a family; Gemini 4 Neon and Carbon stand out. Always one grid row. */
function Models({ names }: { names: readonly string[] }) {
  return (
    <span className="quotas__members">
      {names.map((name, index) => (
        <Fragment key={name}>
          {index > 0 && '、'}
          <span className={isGemini4(name) ? 'quotas__model--next' : undefined}>{name}</span>
        </Fragment>
      ))}
    </span>
  );
}

function Quotas({ account, now }: { account: Account; now: number }) {
  return (
    <div className="quotas">
      {FAMILIES.map((family) => (
        <div key={family} className="quotas__family">
          <span className="quotas__name">{FAMILY_LABEL[family]}</span>
          <Models names={modelsOf(account, family)} />
          <QuotaRow account={account} family={family} index={0} now={now} />
          <QuotaRow account={account} family={family} index={1} now={now} />
        </div>
      ))}
    </div>
  );
}

function ClientSwitchControl({
  email,
  targets,
  opening,
  onSelect,
}: {
  email: string;
  targets: readonly InstalledTarget[];
  opening: { target: ClientTarget; email: string } | null;
  onSelect: (target: ClientTarget) => void;
}) {
  const [menuOpen, setMenuOpen] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    const onPointer = (event: MouseEvent) => {
      if (!boxRef.current?.contains(event.target as Node)) setMenuOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMenuOpen(false);
    };
    document.addEventListener('mousedown', onPointer);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onPointer);
      document.removeEventListener('keydown', onKey);
    };
  }, [menuOpen]);

  if (targets.length === 0) return null;

  if (targets.length === 1) {
    const [only] = targets;
    if (!only) return null;
    const { target, status } = only;
    const signedIn = status.email === email;
    const shortName = CLIENT_SHORT_LABELS[target];
    const fullName = CLIENT_LABELS[target];
    const label =
      target === 'acp'
        ? signedIn
          ? '同步到 IDE 插件'
          : '在 IDE 插件中使用'
        : signedIn
          ? `打开${shortName}`
          : `在${shortName}中使用`;
    return (
      <Button
        small
        variant="ghost"
        icon={<Icon name="terminal" size={13} />}
        busy={opening?.target === target && opening.email === email}
        disabled={opening !== null}
        title={
          signedIn
            ? `${fullName}当前登录的就是这个账号`
            : `切换到这个账号并使用 ${fullName}（运行中优先无感热切，不关闭窗口）`
        }
        onClick={() => {
          onSelect(target);
        }}
      >
        {label}
      </Button>
    );
  }

  const busyHere = opening?.email === email;
  return (
    <div ref={boxRef} className="client-switch">
      <Button
        small
        variant="ghost"
        icon={<Icon name="rotate" size={13} />}
        busy={busyHere}
        disabled={opening !== null}
        aria-expanded={menuOpen}
        aria-haspopup="menu"
        title="选择要切换或拉起的目标（Antigravity 客户端 / IDE / 插件）"
        onClick={() => {
          setMenuOpen((prev) => !prev);
        }}
      >
        切换客户端
      </Button>
      {menuOpen && (
        <div className="client-switch__menu" role="menu" aria-label="选择目标客户端">
          {targets.map(({ target, status }) => {
            const signedIn = status.email === email;
            return (
              <button
                key={target}
                type="button"
                role="menuitem"
                className={`client-switch__item${signedIn ? ' is-active' : ''}`}
                onClick={() => {
                  setMenuOpen(false);
                  onSelect(target);
                }}
              >
                <span className="client-switch__label">{CLIENT_LABELS[target]}</span>
                <span className="client-switch__state">
                  {signedIn ? '当前账号' : status.running ? '热切' : target === 'acp' ? '同步' : '拉起'}
                </span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function AccountCard({ account, now }: { account: Account; now: number }) {
  const setRotation = useAccounts((state) => state.setRotation);
  const remove = useAccounts((state) => state.remove);
  const openCountryPage = useAccounts((state) => state.openCountryPage);
  const clients = useAccounts((state) => state.snapshot?.clients);
  const opening = useIde((state) => state.opening);
  const openClient = useIde((state) => state.open);
  const availableClients = installedTargets(clients);
  const activeClients = availableClients.filter(({ status }) => status.email === account.email);
  const refreshQuota = useAccounts((state) => state.refreshQuota);
  const refreshState = useAccounts((state) => state.refresh);
  const refreshBusy = refreshState !== null;
  const refreshingThis =
    refreshState !== null &&
    (refreshState.targetEmail === undefined || refreshState.targetEmail === account.email);
  const openDialog = useUi((state) => state.open);
  const [confirming, setConfirming] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const health = healthOf(account);
  const region = regionOf(account);
  const showQuota = health === 'ok';
  const stale = staleReason(account.quota);
  const verifyUrl = health === 'unavailable' ? account.quota.verify_url : undefined;
  const geminiLeft = showQuota ? remaining(account.quota, 'gemini', now) : null;
  const claudeLeft = showQuota ? remaining(account.quota, 'claude', now) : null;

  return (
    <li className="account-card">
      <div className="account-card__head">
        <Avatar email={account.email} size={32} />
        <div className="account-card__who">
          <span className="account-card__email">{account.email}</span>
          <span className="account-card__meta">
            <TierBadge tier={account.tier} />
            {region === 'restricted' && (
              <span className={`account-card__region tone-${REGION_MARK[region].tone}`}>
                {REGION_MARK[region].label}
              </span>
            )}
            <Gemini4Badge support={hasGemini4(account)} />
            {activeClients.map(({ target }) => (
              <span key={target} className="account-card__client-badge">
                {CLIENT_SHORT_LABELS[target]}当前
              </span>
            ))}
            {collapsed && (
              <span className="account-card__summary">
                {showQuota
                  ? `G ${geminiLeft === null ? '—' : `${String(geminiLeft)}%`} · C ${claudeLeft === null ? '—' : `${String(claudeLeft)}%`}`
                  : HEALTH_TEXT[health]}
              </span>
            )}
          </span>
        </div>
        <label className="account-card__rotation">
          <span className="muted">参与自动轮换</span>
          <Switch
            checked={selectable(account) && account.in_rotation}
            disabled={!selectable(account)}
            label={`${localPart(account.email)} 参与自动轮换`}
            onChange={(enabled) => {
              void setRotation(account.email, enabled);
            }}
          />
        </label>
        <Button
          variant="ghost"
          small
          aria-label={collapsed ? `展开 ${localPart(account.email)}` : `收起 ${localPart(account.email)}`}
          aria-expanded={!collapsed}
          title={collapsed ? '展开详情' : '收起详情'}
          icon={
            <span className={`account-card__chevron${collapsed ? ' is-collapsed' : ''}`}>
              <Icon name="chevron" size={14} />
            </span>
          }
          onClick={() => {
            setCollapsed((prev) => !prev);
          }}
        />
      </div>

      {!collapsed && (
        <>
          {showQuota ? (
            <Quotas account={account} now={now} />
          ) : (
            <p className="account-card__note">
              <Icon name="alert" size={14} />
              {health === 'region'
                ? RESTRICTED_NOTE
                : health === 'unreachable'
                  ? '网络或代理不可用，无法连接 Google'
                  : verifyUrl
                    ? 'Google 要求先完成账号验证后才能使用，请点击下方「去验证」'
                    : HEALTH_TEXT[health]}
            </p>
          )}
          {stale && (
            <p className={`account-card__stale${stale.suggestRelogin ? ' is-urgent' : ''}`}>
              <Icon name="alert" size={13} />
              <span>{stale.detail}</span>
            </p>
          )}

          <div className="account-card__actions">
            {confirming ? (
              <>
                <span className="muted">从管家中移除这个账号？</span>
                <Button
                  small
                  onClick={() => {
                    setConfirming(false);
                  }}
                >
                  取消
                </Button>
                <Button
                  small
                  variant="danger"
                  onClick={() => {
                    void remove(account.email);
                  }}
                >
                  移除
                </Button>
              </>
            ) : (
              <>
                <Button
                  small
                  variant="ghost"
                  icon={<Icon name="external" size={13} />}
                  title="在 Google 官方页面查看账号所属国家（需要在浏览器里登录这个账号）"
                  onClick={() => {
                    void openCountryPage(account.email);
                  }}
                >
                  查看所属国家
                </Button>
                <Button
                  small
                  variant="ghost"
                  icon={<Icon name="refresh" size={13} spin={refreshingThis} />}
                  disabled={refreshBusy}
                  onClick={() => {
                    void refreshQuota(true, account.email);
                  }}
                >
                  刷新
                </Button>
                <ClientSwitchControl
                  email={account.email}
                  targets={availableClients}
                  opening={opening}
                  onSelect={(target) => {
                    void openClient(target, account.email);
                  }}
                />
                {verifyUrl && (
                  <Button
                    small
                    variant="primary"
                    icon={<Icon name="external" size={13} />}
                    onClick={() => {
                      void getBridge().openUrl(verifyUrl);
                    }}
                  >
                    去验证
                  </Button>
                )}
                {(health === 'login' ||
                  health === 'unreachable' ||
                  account.quota.failure === 'auth_failed' ||
                  stale?.suggestRelogin) && (
                  <Button
                    small
                    variant={
                      health === 'login' || account.quota.failure === 'auth_failed' || stale?.suggestRelogin
                        ? 'primary'
                        : undefined
                    }
                    onClick={() => {
                      openDialog({ kind: 'add-account' });
                    }}
                  >
                    重新登录
                  </Button>
                )}
                <Button
                  small
                  variant="ghost"
                  icon={<Icon name="trash" size={13} />}
                  onClick={() => {
                    setConfirming(true);
                  }}
                >
                  移除
                </Button>
              </>
            )}
          </div>
        </>
      )}
    </li>
  );
}
