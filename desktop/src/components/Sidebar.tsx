/**
 * [INPUT]
 * - components/AccountsPanel::AccountsPanel (POS: 账号概览)
 * - components/SessionList::SessionList (POS: 会话列表)
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Icon::Icon (POS: 图标)
 * - state/commands::openNewSession (POS: 用户命令)
 * [OUTPUT]
 * - Sidebar: 侧栏
 * [POS] 侧栏。左侧栏：新建会话按钮、会话列表与账号概览。
 */

import { openNewSession } from '../state/commands';
import { AccountsPanel } from './AccountsPanel';
import { SessionList } from './SessionList';
import { Button } from './ui/Button';
import { Icon } from './ui/Icon';

export function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="sidebar__titlebar" data-tauri-drag-region />
      <div className="sidebar__new">
        <Button variant="primary" icon={<Icon name="plus" />} onClick={() => {
          openNewSession();
        }}>
          新建会话
          <kbd className="sidebar__shortcut">⌘N</kbd>
        </Button>
      </div>
      <SessionList />
      <AccountsPanel />
    </aside>
  );
}
