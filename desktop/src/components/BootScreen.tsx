/**
 * [INPUT]
 * - bridge::getBridge (POS: 后端桥入口)
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Spinner::Spinner (POS: 加载指示)
 * - state/ui::Boot (POS: 界面状态)
 * - state/wiring::boot (POS: 后端接线)
 * [OUTPUT]
 * - BootScreen: 启动画面
 * [POS] 启动画面。启动中显示等待；被阻止时显示原因与重试按钮。
 */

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
