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
