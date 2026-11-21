/**
 * [INPUT]
 * - state/ui::useUi (POS: 界面状态)
 * [OUTPUT]
 * - Toasts: 轻提示列表
 * [POS] 轻提示列表。显示界面状态里的轻提示，点击即可关闭。
 */

import { useUi } from '../../state/ui';

export function Toasts() {
  const toasts = useUi((state) => state.toasts);
  const dismiss = useUi((state) => state.dismiss);
  return (
    <div className="toasts" role="status" aria-live="polite">
      {toasts.map((toast) => (
        <div
          key={toast.id}
          className={`toast toast--${toast.tone}`}
          onClick={() => {
            dismiss(toast.id);
          }}
        >
          <span className="dot" />
          {toast.message}
        </div>
      ))}
    </div>
  );
}
