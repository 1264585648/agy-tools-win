/**
 * [INPUT]
 * - components/ui/Button::Button (POS: 按钮)
 * [OUTPUT]
 * - Menu / MenuItem: 下拉菜单与菜单项
 * [POS] 下拉菜单。按钮展开的菜单：打开时聚焦第一项，点外面、按 Esc 或选中一项后收起并把焦点还给按钮。
 */

import { useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { Button } from './Button';

export interface MenuItem {
  key: string;
  label: string;
  /** A short note on the right, e.g. what choosing it will do. */
  hint?: string;
  disabled?: boolean;
  danger?: boolean;
  active?: boolean;
  run: () => void;
}

interface MenuProps {
  label: ReactNode;
  /** Names the menu for assistive technology. */
  ariaLabel: string;
  items: readonly MenuItem[];
  icon?: ReactNode;
  variant?: 'secondary' | 'primary' | 'ghost';
  small?: boolean;
  busy?: boolean;
  disabled?: boolean;
  title?: string;
  /** Which edge of the button the menu lines up with. */
  align?: 'start' | 'end';
}

export function Menu({
  label,
  ariaLabel,
  items,
  icon,
  variant = 'ghost',
  small = true,
  busy = false,
  disabled = false,
  title,
  align = 'end',
}: MenuProps) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  /** Closes the menu and puts keyboard focus back on its button. */
  const dismiss = () => {
    setOpen(false);
    box.current?.querySelector<HTMLButtonElement>(':scope > button')?.focus();
  };

  useEffect(() => {
    if (!open) return;
    box.current?.querySelector<HTMLButtonElement>('[role="menuitem"]:not(:disabled)')?.focus();
    const onPointer = (event: MouseEvent) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.stopPropagation();
        dismiss();
      }
    };
    document.addEventListener('mousedown', onPointer);
    document.addEventListener('keydown', onKey, true);
    return () => {
      document.removeEventListener('mousedown', onPointer);
      document.removeEventListener('keydown', onKey, true);
    };
  }, [open]);

  return (
    <div ref={box} className="menu">
      <Button
        small={small}
        variant={variant}
        icon={icon}
        busy={busy}
        disabled={disabled}
        title={title}
        aria-label={ariaLabel}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => {
          setOpen((prev) => !prev);
        }}
      >
        {label}
      </Button>
      {open && (
        <div className={`menu__list menu__list--${align}`} role="menu" aria-label={ariaLabel}>
          {items.map((item) => (
            <button
              key={item.key}
              type="button"
              role="menuitem"
              disabled={item.disabled}
              className={[
                'menu__item',
                item.danger ? 'is-danger' : '',
                item.active ? 'is-active' : '',
              ]
                .filter(Boolean)
                .join(' ')}
              onClick={() => {
                dismiss();
                item.run();
              }}
            >
              <span className="menu__label">{item.label}</span>
              {item.hint && <span className="menu__hint">{item.hint}</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
