/**
 * [INPUT] 无项目内依赖
 * [OUTPUT]
 * - PageHeader: 页面标题栏
 * [POS] 页面标题栏。页面标题、副标题与右侧操作区；整条可拖动窗口。
 */

import type { ReactNode } from 'react';

export function PageHeader({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <header className="page__head" data-tauri-drag-region>
      <div className="page__heading" data-tauri-drag-region>
        <h1>{title}</h1>
        {subtitle && <p className="page__subtitle">{subtitle}</p>}
      </div>
      {children && <div className="page__tools">{children}</div>}
    </header>
  );
}
