/**
 * [INPUT]
 * - components/ui/Avatar::Avatar (POS: 头像)
 * - components/ui/Button::Button (POS: 按钮)
 * - domain/types::DiscoveredAccount (POS: 领域类型)
 * - state/accounts::useAccounts (POS: 账号状态)
 * [OUTPUT]
 * - DiscoveredAccounts: 本机发现的可导入账号列表
 * - importableCount: 可导入账号的数量
 * [POS] 账号发现。列出本机其他地方（agy 当前登录、Antigravity Tools 等）已有的账号，可逐个或全部导入。
 */

import type { DiscoveredAccount } from '../../domain/types';
import { useAccounts } from '../../state/accounts';
import { Avatar } from '../ui/Avatar';
import { Button } from '../ui/Button';

export function importableCount(discovered: readonly DiscoveredAccount[]): number {
  return discovered.filter((item) => item.status !== 'in_pool').length;
}

function DiscoveredRow({ item }: { item: DiscoveredAccount }) {
  const importing = useAccounts((state) => state.importing);
  const importDiscovered = useAccounts((state) => state.importDiscovered);
  const blocked = item.status === 'blocked';
  return (
    <li
      className={`discovered__row${blocked ? ' discovered__row--blocked' : ''}`}
      title={item.locations.join('\n')}
    >
      <Avatar email={item.email} size={22} />
      <div className="discovered__who">
        <span className="discovered__email">
          {item.email}
          {item.tier && <span className="discovered__tier">{item.tier}</span>}
        </span>
        <span className="discovered__source">
          {blocked ? `${item.reason} · 来自 ${item.sources.join('、')}` : `来自 ${item.sources.join('、')}`}
        </span>
      </div>
      <Button small disabled={importing} onClick={() => void importDiscovered([item.email])}>
        导入
      </Button>
    </li>
  );
}

export function DiscoveredAccounts() {
  const discovered = useAccounts((state) => state.discovered);
  const importing = useAccounts((state) => state.importing);
  const importDiscovered = useAccounts((state) => state.importDiscovered);
  const rows = discovered.filter((item) => item.status !== 'in_pool');
  const count = importableCount(discovered);
  if (rows.length === 0) return null;
  return (
    <section className="discovered" aria-label="本机发现的账号">
      <div className="discovered__head">
        <div>
          <strong>
            {count > 0 ? `在本机发现 ${String(count)} 个可导入的账号` : '本机发现的账号都不能导入'}
          </strong>
          <p className="muted">导入后直接使用已有登录，不用再打开浏览器。</p>
        </div>
        {count > 1 && (
          <Button variant="primary" small busy={importing} onClick={() => void importDiscovered(null)}>
            全部导入
          </Button>
        )}
      </div>
      <ul className="discovered__list">
        {rows.map((item) => (
          <DiscoveredRow key={item.email} item={item} />
        ))}
      </ul>
    </section>
  );
}
