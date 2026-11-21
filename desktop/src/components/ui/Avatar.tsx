/**
 * [INPUT]
 * - domain/palette::colorOf (POS: 账号配色)
 * - state/accounts::useAccounts (POS: 账号状态)
 * [OUTPUT]
 * - Avatar: 账号头像
 * [POS] 账号头像。账号邮箱的首字母，底色取自该账号的固定颜色。
 */

import { colorOf } from '../../domain/palette';
import { useAccounts } from '../../state/accounts';

interface AvatarProps {
  email: string;
  size?: number;
}

/** An account's coloured initial. */
export function Avatar({ email, size = 24 }: AvatarProps) {
  const color = useAccounts((state) => colorOf(state.colors, email));
  return (
    <span
      className="avatar"
      style={{ width: size, height: size, background: color, fontSize: Math.round(size * 0.46) }}
      aria-hidden="true"
    >
      {email.charAt(0) || '?'}
    </span>
  );
}
