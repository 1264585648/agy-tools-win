/**
 * [INPUT]
 * - components/AccountsPanel::AccountsPanel (POS: 账号概览)
 * - components/SessionList::SessionList (POS: 会话列表)
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Icon::Icon (POS: 图标)
 * - state/commands::openNewSession (POS: 用户命令)
 * - state/prefs::SIDEBAR_WIDTH_DEFAULT, SIDEBAR_WIDTH_MAX, SIDEBAR_WIDTH_MIN (POS: 本地偏好)
 * [OUTPUT]
 * - Sidebar: 侧栏
 * [POS] 侧栏。左侧栏：新建会话按钮、会话列表、账号概览与拖拽调节宽度分隔条。
 */

import { useEffect, useRef, useState } from 'react';
import { openNewSession } from '../state/commands';
import { SIDEBAR_WIDTH_DEFAULT, SIDEBAR_WIDTH_MAX, SIDEBAR_WIDTH_MIN } from '../state/prefs';
import { AccountsPanel } from './AccountsPanel';
import { SessionList } from './SessionList';
import { Button } from './ui/Button';
import { Icon } from './ui/Icon';

interface SidebarProps {
  width?: number;
  onResize?: (width: number) => void;
  onResizeEnd?: (width: number) => void;
}

export function Sidebar({ width = SIDEBAR_WIDTH_DEFAULT, onResize, onResizeEnd }: SidebarProps) {
  const [dragging, setDragging] = useState(false);
  const latestWidth = useRef(width);

  useEffect(() => {
    latestWidth.current = width;
  }, [width]);

  useEffect(() => {
    if (!dragging) return;
    const onMove = (event: MouseEvent) => {
      latestWidth.current = event.clientX;
      onResize?.(event.clientX);
    };
    const onUp = () => {
      setDragging(false);
      onResizeEnd?.(latestWidth.current);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    return () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
  }, [dragging, onResize, onResizeEnd]);

  return (
    <aside className="sidebar">
      <div className="sidebar__titlebar" data-tauri-drag-region />
      <div className="sidebar__new">
        <Button
          variant="primary"
          icon={<Icon name="plus" />}
          onClick={() => {
            openNewSession();
          }}
        >
          新建会话
          <kbd className="sidebar__shortcut">⌘N</kbd>
        </Button>
      </div>
      <SessionList />
      <AccountsPanel />
      <div
        className={`sidebar__resizer${dragging ? ' is-dragging' : ''}`}
        role="separator"
        aria-orientation="vertical"
        aria-label="调整侧栏宽度"
        aria-valuemin={SIDEBAR_WIDTH_MIN}
        aria-valuemax={SIDEBAR_WIDTH_MAX}
        aria-valuenow={width}
        onMouseDown={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
      />
    </aside>
  );
}
