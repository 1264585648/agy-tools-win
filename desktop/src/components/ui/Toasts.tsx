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
