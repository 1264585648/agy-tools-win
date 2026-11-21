/**
 * [INPUT]
 * - components/ui/Spinner::Spinner (POS: 加载指示)
 * [OUTPUT]
 * - Button: 按钮
 * [POS] 按钮。统一样式的按钮。
 */

import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { Spinner } from './Spinner';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'secondary' | 'primary' | 'danger' | 'ghost';
  small?: boolean;
  /** Shows a spinner and blocks clicks while something is under way. */
  busy?: boolean;
  icon?: ReactNode;
}

export function Button({
  variant = 'secondary',
  small = false,
  busy = false,
  icon,
  className,
  children,
  disabled,
  type = 'button',
  ...rest
}: ButtonProps) {
  const classes = [
    'btn',
    variant !== 'secondary' && `btn--${variant}`,
    small && 'btn--small',
    !children && 'btn--icon',
    className,
  ]
    .filter(Boolean)
    .join(' ');
  return (
    <button {...rest} type={type} className={classes} disabled={disabled === true || busy}>
      {busy ? <Spinner /> : icon}
      {children}
    </button>
  );
}
