/**
 * [INPUT]
 * - components/ui/Spinner::Spinner (POS: 加载指示)
 * - domain/session::statePresentation (POS: 会话状态语义)
 * - domain/types::Session (POS: 领域类型)
 * [OUTPUT]
 * - SessionStateBadge: 统一的会话运行状态徽章
 * [POS] 会话状态徽章。在侧栏列表与会话标题栏统一呈现启动、执行、待输入、换号、耗尽、失败与停止状态。
 */

import { statePresentation } from '../domain/session';
import type { Session } from '../domain/types';
import { Spinner } from './ui/Spinner';

export function SessionStateBadge({ session, compact = false }: { session: Session; compact?: boolean }) {
  const presentation = statePresentation(session);
  return (
    <span
      className={`session-state session-state--${presentation.tone}${compact ? ' is-compact' : ''}`}
      data-state={presentation.state}
      role={compact ? 'status' : undefined}
      aria-label={compact ? presentation.label : undefined}
      title={compact ? presentation.label : undefined}
    >
      {presentation.spinning ? (
        <Spinner />
      ) : (
        <span className={`session-state__dot${presentation.pulsing ? ' is-pulsing' : ''}`} aria-hidden="true" />
      )}
      {!compact && <span className="session-state__label">{presentation.label}</span>}
    </span>
  );
}
