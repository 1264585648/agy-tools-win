/**
 * [INPUT]
 * - components/ui/Icon::Icon (POS: 图标)
 * [OUTPUT]
 * - Gemini4Badge: Gemini 4 Neon, Gemini 4 Carbon 徽标
 * [POS] Gemini 4 Neon, Gemini 4 Carbon 徽标。账号是否支持 Gemini 4 Neon 与 Gemini 4 Carbon
 *       的标记，所有账号出现处外观一致；未知时不显示。
 */

import { Icon } from './Icon';

const BASIS = 'agy 的模型清单里，这个账号';

interface Gemini4BadgeProps {
  /** From `hasGemini4`: nothing is shown while it is not known. */
  support: boolean | null;
  /** For tight lists: just the icon, and nothing at all for an account without Neon/Carbon. */
  compact?: boolean;
  label?: string;
}

/** Whether an account can use Gemini 4 Neon and Carbon, in the same look wherever accounts appear. */
export function Gemini4Badge({
  support,
  compact = false,
  label = '支持 Gemini 4 Neon, Gemini 4 Carbon',
}: Gemini4BadgeProps) {
  if (support === null) return null;
  if (!support) {
    return compact ? null : (
      <span className="g4 g4--no" title={`${BASIS}没有 Gemini 4 Neon 和 Gemini 4 Carbon 模型`}>
        无 Gemini 4 Neon, Gemini 4 Carbon
      </span>
    );
  }
  return (
    <span
      className={compact ? 'g4 g4--yes g4--icon' : 'g4 g4--yes'}
      title={`${BASIS}可以使用 Gemini 4 Neon 和 Gemini 4 Carbon 模型`}
      role={compact ? 'img' : undefined}
      aria-label={compact ? label : undefined}
    >
      <Icon name="spark" size={10} />
      {!compact && label}
    </span>
  );
}
