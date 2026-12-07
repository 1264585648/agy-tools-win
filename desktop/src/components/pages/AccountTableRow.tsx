/**
 * [INPUT]
 * - bridge::getBridge (POS: 后端桥入口)
 * - components/SwitchControl::SwitchControl (POS: 切换按钮)
 * - components/ui/* (POS: 头像、按钮、徽标、图标、菜单、额度条)
 * - domain/format::compactResetLabel, resetLabel (POS: 文案格式化)
 * - domain/gemini4::hasGemini4 (POS: Gemini 4 支持判定)
 * - domain/quota::bucketPct, FAMILIES, FAMILY_SHORT_LABEL, familyKeys, HEALTH_TEXT, healthOf,
 *   staleReason, toneOf, WINDOW_LABELS (POS: 额度读取)
 * - domain/region::RESTRICTED_NOTE (POS: 账号地区)
 * - domain/types::Account, ClientsStatus, Family (POS: 领域类型)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/ide::CLIENT_SHORT_LABELS, installedTargets (POS: 客户端与 IDE 启动)
 * - state/ui::useUi (POS: 界面状态)
 * [OUTPUT]
 * - AccountTableRow: 账号表格中的一行
 * [POS] 账号行。勾选框、账号与所在客户端、标签备注、两个家族的 5 小时 / 每周额度、状态（当前账号高亮），以及「切换」、刷新、
 *       查看 RT 与更多操作（标签备注、所属国家、验证、重新登录、移除）。
 */

import { useState } from 'react';
import { getBridge } from '../../bridge';
import { compactResetLabel, resetLabel } from '../../domain/format';
import { hasGemini4 } from '../../domain/gemini4';
import {
  FAMILIES,
  FAMILY_SHORT_LABEL,
  HEALTH_TEXT,
  WINDOW_LABELS,
  bucketPct,
  familyKeys,
  healthOf,
  staleReason,
  toneOf,
} from '../../domain/quota';
import { RESTRICTED_NOTE, accountRegionDisplay } from '../../domain/region';
import type { Account, ClientsStatus, Family } from '../../domain/types';
import { useAccounts } from '../../state/accounts';
import { CLIENT_SHORT_LABELS, installedTargets } from '../../state/ide';
import { useUi } from '../../state/ui';
import { SwitchControl } from '../SwitchControl';
import { Avatar } from '../ui/Avatar';
import { Button } from '../ui/Button';
import { Gemini4Badge } from '../ui/Gemini4Badge';
import { Icon } from '../ui/Icon';
import { Menu } from '../ui/Menu';
import type { MenuItem } from '../ui/Menu';
import { QuotaBar } from '../ui/QuotaBar';
import { TierBadge } from '../ui/TierBadge';

function FamilyCell({ account, family, now }: { account: Account; family: Family; now: number }) {
  if (healthOf(account) !== 'ok') return <td className="acct-table__quota is-empty">—</td>;
  return (
    <td className="acct-table__quota">
      {familyKeys(family).map((key, index) => {
        const bucket = account.quota.buckets?.[key];
        const pct = bucketPct(bucket, now);
        const tone = toneOf(pct);
        return (
          <div key={key} className="mini-quota" title={bucket ? resetLabel(bucket.reset, now) : undefined}>
            <span className="mini-quota__window">{WINDOW_LABELS[index]}</span>
            <QuotaBar pct={pct} tone={tone} label={`${FAMILY_SHORT_LABEL[family]} ${WINDOW_LABELS[index]}额度`} />
            <span className={`mini-quota__pct tone-${tone}`}>{pct === null ? '—' : `${String(pct)}%`}</span>
            <span className="mini-quota__reset">{bucket ? compactResetLabel(bucket.reset, now) : ''}</span>
          </div>
        );
      })}
    </td>
  );
}

function RegionCell({ account, onOpenCountry }: { account: Account; onOpenCountry: () => void }) {
  const view = accountRegionDisplay(account);
  const toneClass = view.tone === 'muted' ? 'muted' : `tone-${view.tone}`;
  return (
    <td className="acct-table__region">
      <button
        type="button"
        className={`region-pill ${toneClass}`}
        title={view.title}
        aria-label={`查看 ${account.email} 所属地区（${view.text}）`}
        onClick={onOpenCountry}
      >
        <span>{view.text}</span>
        <Icon name="external" size={11} />
      </button>
    </td>
  );
}

function StatusCell({ account }: { account: Account }) {
  const health = healthOf(account);
  const stale = staleReason(account.quota);
  if (health === 'ok' && stale === null) return <td className="acct-table__status tone-good">正常</td>;
  const text = health === 'ok' ? (stale?.badge ?? '') : HEALTH_TEXT[health];
  const hint =
    health === 'region'
      ? RESTRICTED_NOTE
      : health === 'banned'
        ? '该账号已被 Google 封禁或停用 Antigravity 服务。'
        : stale?.detail;
  const urgent =
    health === 'login' ||
    health === 'banned' ||
    health === 'region' ||
    stale?.suggestRelogin === true;
  return (
    <td className={`acct-table__status ${urgent ? 'tone-low' : 'tone-warn'}`} title={hint}>
      {text}
    </td>
  );
}

/** Which clients are signed in as the account right now. */
function WhereBadges({ account, clients }: { account: Account; clients?: ClientsStatus }) {
  const here = installedTargets(clients).filter(({ status }) => status.email === account.email);
  return (
    <>
      {here.map(({ target, status }) => (
        <span
          key={target}
          className={`where-badge${status.running ? ' is-running' : ''}`}
          title={`${CLIENT_SHORT_LABELS[target]}${status.running ? '运行中，' : ''}当前登录这个账号`}
        >
          {CLIENT_SHORT_LABELS[target]}
        </span>
      ))}
    </>
  );
}

function Labels({ account }: { account: Account }) {
  const tags = account.tags ?? [];
  if (tags.length === 0 && !account.note) return null;
  return (
    <span className="acct-table__labels">
      {tags.map((tag) => (
        <span key={tag} className="tag-chip">
          {tag}
        </span>
      ))}
      {account.note && (
        <span className="acct-table__note" title={account.note}>
          {account.note}
        </span>
      )}
    </span>
  );
}

interface RowProps {
  account: Account;
  now: number;
  selected: boolean;
  /** The account the switch target is signed in as right now. */
  current: boolean;
  onSelect: (selected: boolean) => void;
}

export function AccountTableRow({ account, now, selected, current, onSelect }: RowProps) {
  const clients = useAccounts((state) => state.snapshot?.clients);
  const refreshState = useAccounts((state) => state.refresh);
  const refreshQuota = useAccounts((state) => state.refreshQuota);
  const remove = useAccounts((state) => state.remove);
  const openCountryPage = useAccounts((state) => state.openCountryPage);
  const checkCountry = useAccounts((state) => state.checkCountry);
  const openDialog = useUi((state) => state.open);
  const [confirming, setConfirming] = useState(false);
  const health = healthOf(account);
  const verifyUrl = health === 'unavailable' ? account.quota.verify_url : undefined;
  const refreshingThis =
    refreshState !== null &&
    (refreshState.targetEmail === undefined || refreshState.targetEmail === account.email);
  const needsLogin =
    health === 'login' || account.quota.failure === 'auth_failed' || staleReason(account.quota)?.suggestRelogin === true;

  const more: MenuItem[] = [
    {
      key: 'meta',
      label: '编辑标签与备注',
      run: () => {
        openDialog({ kind: 'account-meta', email: account.email });
      },
    },
    {
      key: 'country',
      label: '查看所属国家',
      hint: '浏览器',
      run: () => void openCountryPage(account.email),
    },
    ...(verifyUrl
      ? [{ key: 'verify', label: '去 Google 验证账号', run: () => void getBridge().openUrl(verifyUrl) }]
      : []),
    {
      key: 'relogin',
      label: '重新登录',
      hint: needsLogin ? '需要' : undefined,
      run: () => {
        openDialog({ kind: 'add-account' });
      },
    },
    {
      key: 'remove',
      label: '移除账号',
      danger: true,
      run: () => {
        setConfirming(true);
      },
    },
  ];

  return (
    <tr
      className={[
        'acct-table__row',
        health === 'ok' ? '' : 'is-muted',
        selected ? 'is-selected' : '',
        current ? 'is-current' : '',
      ]
        .filter(Boolean)
        .join(' ')}
      aria-current={current ? 'true' : undefined}
    >
      <td className="acct-table__check">
        <input
          type="checkbox"
          checked={selected}
          aria-label={`选择 ${account.email}`}
          onChange={(event) => {
            onSelect(event.target.checked);
          }}
        />
      </td>
      <td className="acct-table__who">
        <div className="acct-table__person">
          <Avatar email={account.email} size={26} />
          <div className="acct-table__id">
            <span className="acct-table__email" title={account.email}>
              {account.email}
            </span>
            <span className="acct-table__tags">
              <TierBadge tier={account.tier} />
              <Gemini4Badge support={hasGemini4(account)} compact />
              <WhereBadges account={account} clients={clients} />
            </span>
            <Labels account={account} />
          </div>
        </div>
      </td>
      <RegionCell
        account={account}
        onOpenCountry={() => {
          void checkCountry(account.email);
        }}
      />
      {FAMILIES.map((family) => (
        <FamilyCell key={family} account={account} family={family} now={now} />
      ))}
      <StatusCell account={account} />
      <td className="acct-table__actions">
        {confirming ? (
          <span className="acct-table__confirm">
            <span>移除？</span>
            <Button
              small
              onClick={() => {
                setConfirming(false);
              }}
            >
              取消
            </Button>
            <Button small variant="danger" onClick={() => void remove(account.email)}>
              移除
            </Button>
          </span>
        ) : (
          <>
            <SwitchControl account={account} clients={clients} />
            <Button
              small
              variant="ghost"
              aria-label={`刷新 ${account.email} 的额度`}
              title="刷新额度"
              disabled={refreshState !== null}
              icon={<Icon name="refresh" size={13} spin={refreshingThis} />}
              onClick={() => void refreshQuota(true, account.email)}
            />
            <Button
              small
              variant="ghost"
              title="查看 / 复制 / 导出刷新令牌"
              onClick={() => {
                openDialog({ kind: 'account-token', email: account.email });
              }}
            >
              RT
            </Button>
            <Menu
              label={<Icon name="more" size={14} />}
              ariaLabel={`${account.email} 的更多操作`}
              title="更多操作"
              items={more}
            />
          </>
        )}
      </td>
    </tr>
  );
}
