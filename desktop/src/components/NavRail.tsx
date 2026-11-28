/**
 * [INPUT]
 * - components/ui/Icon::Icon, IconName (POS: 图标)
 * - domain/updateCheck::CURRENT_VERSION (POS: 当前应用版本)
 * - state/commands::openAbout (POS: 用户命令)
 * - state/ui::Page, PAGES, useUi (POS: 界面状态)
 * [OUTPUT]
 * - NavRail: 主导航
 * - PAGE_LABELS: 各页面名称
 * [POS] 主导航。最左侧的窄栏：仪表盘、账号与设置三个页面，底部版本与关于。
 */

import { CURRENT_VERSION } from '../domain/updateCheck';
import { openAbout } from '../state/commands';
import { PAGES, useUi } from '../state/ui';
import type { Page } from '../state/ui';
import { Icon } from './ui/Icon';
import type { IconName } from './ui/Icon';

export const PAGE_LABELS: Record<Page, string> = {
  dashboard: '仪表盘',
  accounts: '账号',
  settings: '设置',
};

const PAGE_ICONS: Record<Page, IconName> = {
  dashboard: 'dashboard',
  accounts: 'users',
  settings: 'settings',
};

export function NavRail() {
  const page = useUi((state) => state.page);
  const setPage = useUi((state) => state.setPage);
  return (
    <nav className="nav-rail" aria-label="主导航">
      <div className="nav-rail__drag" data-tauri-drag-region />
      {PAGES.map((item) => (
        <button
          key={item}
          type="button"
          className={`nav-rail__item${item === page ? ' is-active' : ''}`}
          aria-current={item === page ? 'page' : undefined}
          onClick={() => {
            setPage(item);
          }}
        >
          <Icon name={PAGE_ICONS[item]} size={18} />
          <span>{PAGE_LABELS[item]}</span>
        </button>
      ))}
      <span className="nav-rail__spacer" />
      <button
        type="button"
        className="nav-rail__about"
        aria-label="关于 Agy 管家"
        title="关于 Agy 管家"
        onClick={() => {
          openAbout();
        }}
      >
        <Icon name="info" size={14} />
        <span>v{CURRENT_VERSION}</span>
      </button>
    </nav>
  );
}
