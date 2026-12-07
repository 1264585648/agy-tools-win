/**
 * [INPUT]
 * - components/dialogs/DiscoveredAccounts::DiscoveredAccounts (POS: 账号发现)
 * - components/pages/AccountTableRow::AccountTableRow (POS: 账号行)
 * - components/pages/PageHeader::PageHeader (POS: 页面标题栏)
 * - components/ui/Button::Button, Icon::Icon, Menu::Menu (POS: 按钮、图标、下拉菜单)
 * - domain/format::ageLabel (POS: 文案格式化)
 * - domain/overview::AccountFilter, AccountSort, filterAccounts, FILTER_LABELS, SORT_LABELS,
 *   sortAccounts (POS: 账号总览)
 * - domain/quota::FAMILIES, FAMILY_LABEL (POS: 额度读取)
 * - domain/region::latestEgressRegion (POS: 账号地区)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/ide::currentEmailOf (POS: 客户端与 IDE 启动)
 * - state/settings::useSettings (POS: 用户设置)
 * - state/tokens::exportTokens (POS: 刷新令牌操作)
 * - state/ui::useUi (POS: 界面状态)
 * - state/useNow::useNow (POS: 当前时间钩子)
 * [OUTPUT]
 * - AccountsPage: 账号页
 * [POS] 账号页。全部账号的表格：搜索（邮箱、标签、备注）、筛选与排序，当前账号高亮、一键切换；勾选后批量
 *       导出 RT 或移除；刷新额度，添加账号（浏览器登录、本机发现、粘贴 RT）。
 */

import { useEffect, useMemo, useState } from 'react';
import { ageLabel } from '../../domain/format';
import {
  FILTER_LABELS,
  SORT_LABELS,
  TIER_FILTER_LABELS,
  filterAccounts,
  sortAccounts,
} from '../../domain/overview';
import type { AccountFilter, AccountSort, TierFilter } from '../../domain/overview';
import { FAMILIES, FAMILY_LABEL } from '../../domain/quota';
import { latestEgressRegion } from '../../domain/region';
import { useAccounts } from '../../state/accounts';
import { currentEmailOf } from '../../state/ide';
import { useSettings } from '../../state/settings';
import { copyTokens, exportTokens } from '../../state/tokens';
import { useUi } from '../../state/ui';
import { useNow } from '../../state/useNow';
import { DiscoveredAccounts } from '../dialogs/DiscoveredAccounts';
import { Button } from '../ui/Button';
import { Icon } from '../ui/Icon';
import { Menu } from '../ui/Menu';
import { AccountTableRow } from './AccountTableRow';
import { PageHeader } from './PageHeader';

const FILTERS: readonly AccountFilter[] = ['all', 'usable', 'low', 'problem'];

function Freshness({ now }: { now: number }) {
  const progress = useAccounts((state) => state.refresh);
  const accounts = useAccounts((state) => state.snapshot?.accounts ?? []);
  if (progress) {
    const detail = progress.total > 0 ? ` ${String(progress.position)}/${String(progress.total)}` : '';
    return <span className="muted">正在更新额度{detail}</span>;
  }
  const checked = Math.max(0, ...accounts.map((account) => account.quota.checked_at ?? 0));
  return (
    <span className="muted">{checked > 0 ? `额度更新于 ${ageLabel(now / 1000 - checked)}` : '额度尚未更新'}</span>
  );
}

export function AccountsPage() {
  const accounts = useAccounts((state) => state.snapshot?.accounts ?? []);
  const refreshing = useAccounts((state) => state.refresh !== null);
  const refreshQuota = useAccounts((state) => state.refreshQuota);
  const discover = useAccounts((state) => state.discover);
  const openDialog = useUi((state) => state.open);
  const now = useNow(30_000);
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<AccountFilter>('all');
  const [tierFilter, setTierFilter] = useState<TierFilter>('all');
  const [sort, setSort] = useState<AccountSort>('list');
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const clients = useAccounts((state) => state.snapshot?.clients);
  const preferred = useSettings((state) => state.switchTarget);
  const current = currentEmailOf(clients, preferred);
  const shown = useMemo(
    () => sortAccounts(filterAccounts(accounts, query, filter, now, tierFilter), sort, now),
    [accounts, query, filter, tierFilter, sort, now],
  );
  const egress = latestEgressRegion(accounts);

  useEffect(() => {
    void discover();
  }, [discover]);

  // Only what is on screen counts: a search or filter hides the rest of the selection, and
  // tokens of accounts the user cannot see must not end up in an export.
  const chosen = shown.map((account) => account.email).filter((email) => selected.has(email));
  const allShownSelected = shown.length > 0 && shown.every((account) => selected.has(account.email));

  const toggle = (email: string, on: boolean) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (on) next.add(email);
      else next.delete(email);
      return next;
    });
  };
  const toggleShown = (on: boolean) => {
    setSelected((prev) => {
      const next = new Set(prev);
      for (const account of shown) {
        if (on) next.add(account.email);
        else next.delete(account.email);
      }
      return next;
    });
  };

  return (
    <section className="page" aria-label="账号">
      <PageHeader
        title="账号"
        subtitle={
          <>
            共 {accounts.length} 个账号 · <Freshness now={now} />
            {egress && (
              <span className="accounts-intro__ip" title="最近一次探测到的出口 IP 所在地区，非账号所属国家">
                出口 IP: {egress}
              </span>
            )}
          </>
        }
      >
        <Button busy={refreshing} icon={<Icon name="refresh" />} onClick={() => void refreshQuota(true)}>
          刷新全部
        </Button>
        <Menu
          label="导入"
          ariaLabel="导入账号"
          icon={<Icon name="arrowUp" />}
          variant="secondary"
          small={false}
          items={[
            {
              key: 'rt',
              label: '批量导入 RT（粘贴 / 文件）',
              run: () => {
                openDialog({ kind: 'import-tokens' });
              },
            },
            { key: 'discover', label: '重新扫描本机账号', run: () => void discover() },
          ]}
        />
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

      <div className="page__body">
        <DiscoveredAccounts />
        <div className="acct-toolbar">
          <label className="acct-toolbar__search">
            <Icon name="search" size={14} />
            <input
              type="search"
              placeholder="搜索邮箱、地区、标签、备注"
              aria-label="搜索邮箱"
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
              }}
            />
          </label>
          <div className="segmented" role="group" aria-label="筛选账号">
            {FILTERS.map((item) => (
              <button
                key={item}
                type="button"
                className={item === filter ? 'is-active' : undefined}
                aria-pressed={item === filter}
                onClick={() => {
                  setFilter(item);
                }}
              >
                {FILTER_LABELS[item]}
              </button>
            ))}
          </div>
          <label className="acct-toolbar__sort">
            <span className="muted">会员</span>
            <select
              className="select"
              aria-label="筛选会员等级"
              value={tierFilter}
              onChange={(event) => {
                setTierFilter(event.target.value as TierFilter);
              }}
            >
              {(Object.keys(TIER_FILTER_LABELS) as TierFilter[]).map((key) => (
                <option key={key} value={key}>
                  {TIER_FILTER_LABELS[key]}
                </option>
              ))}
            </select>
          </label>
          <label className="acct-toolbar__sort">
            <span className="muted">排序</span>
            <select
              className="select"
              aria-label="排序"
              value={sort}
              onChange={(event) => {
                setSort(event.target.value as AccountSort);
              }}
            >
              {(Object.keys(SORT_LABELS) as AccountSort[]).map((key) => (
                <option key={key} value={key}>
                  {SORT_LABELS[key]}
                </option>
              ))}
            </select>
          </label>
          <span className="acct-toolbar__spacer" />
          {chosen.length > 0 && <span className="muted">已选 {chosen.length} 个</span>}
          {chosen.length > 0 && (
            <Button
              variant="danger"
              icon={<Icon name="trash" />}
              onClick={() => {
                openDialog({ kind: 'remove-accounts', emails: chosen });
              }}
            >
              移除所选
            </Button>
          )}
          <Menu
            label={chosen.length > 0 ? '复制所选 RT' : '复制全部 RT'}
            ariaLabel={chosen.length > 0 ? '复制所选 RT' : '复制全部 RT'}
            icon={<Icon name="copy" />}
            variant="secondary"
            small={false}
            disabled={accounts.length === 0}
            items={[
              {
                key: 'copy-lines',
                label: '复制 RT（每行一个）',
                run: () => void copyTokens(chosen, 'lines'),
              },
              {
                key: 'copy-json',
                label: '复制完整 JSON',
                run: () => void copyTokens(chosen, 'json'),
              },
            ]}
          />
          <Button
            disabled={accounts.length === 0}
            icon={<Icon name="arrowDown" />}
            title={chosen.length > 0 ? '导出所选账号的刷新令牌' : '导出全部账号的刷新令牌'}
            onClick={() => void exportTokens(chosen)}
          >
            {chosen.length > 0 ? `导出所选 RT` : '导出全部 RT'}
          </Button>
        </div>

        {accounts.length === 0 ? (
          <p className="notice">还没有账号。点「添加账号」用浏览器登录 Google，或「导入」粘贴 RT。</p>
        ) : shown.length === 0 ? (
          <p className="notice">没有符合条件的账号。</p>
        ) : (
          <div className="acct-table__wrap">
            <table className="acct-table">
              <thead>
                <tr>
                  <th className="acct-table__check">
                    <input
                      type="checkbox"
                      aria-label="全选"
                      checked={allShownSelected}
                      onChange={(event) => {
                        toggleShown(event.target.checked);
                      }}
                    />
                  </th>
                  <th>账号</th>
                  <th>地区</th>
                  {FAMILIES.map((family) => (
                    <th key={family}>{FAMILY_LABEL[family]}</th>
                  ))}
                  <th>状态</th>
                  <th className="acct-table__actions">操作</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((account) => (
                  <AccountTableRow
                    key={account.email}
                    account={account}
                    now={now}
                    selected={selected.has(account.email)}
                    current={account.email === current}
                    onSelect={(on) => {
                      toggle(account.email, on);
                    }}
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
