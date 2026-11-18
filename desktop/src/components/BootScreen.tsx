import { getBridge } from '../bridge';
import { boot } from '../state/wiring';
import type { Boot } from '../state/ui';
import { Button } from './ui/Button';
import { Spinner } from './ui/Spinner';

export function BootScreen({ state }: { state: Exclude<Boot, { phase: 'ready' }> }) {
  return (
    <div className="boot" data-tauri-drag-region>
      <div className="boot__card">
        {state.phase === 'loading' ? (
          <>
            <Spinner />
            <p className="muted">正在准备…</p>
          </>
        ) : (
          <>
            <h1>{state.title}</h1>
            <p className="muted">{state.detail}</p>
            <Button
              variant="primary"
              onClick={() => {
                void boot(getBridge());
              }}
            >
              重试
            </Button>
          </>
        )}
      </div>
    </div>
  );
}
