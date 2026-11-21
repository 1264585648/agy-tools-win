/**
 * [INPUT]
 * - bridge::getBridge (POS: 后端桥入口)
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Icon::Icon (POS: 图标)
 * - state/ui::useUi (POS: 界面状态)
 * - state/wiring::repairHook (POS: 后端接线)
 * [OUTPUT]
 * - HookBanner: 钩子横幅
 * [POS] 钩子横幅。自动轮换依赖的钩子没有就位时，提示并提供一键启用。
 */

import { getBridge } from '../bridge';
import { repairHook } from '../state/wiring';
import { useUi } from '../state/ui';
import { Button } from './ui/Button';
import { Icon } from './ui/Icon';

/** Shown when the pieces auto rotation relies on are not set up. */
export function HookBanner() {
  const problem = useUi((state) => state.hookProblem);
  if (!problem) return null;
  return (
    <div className="session-banner session-banner--warn" role="status">
      <Icon name="alert" size={15} />
      <span className="session-banner__text">自动轮换和额度提醒还没有启用，额度用完时不会自动处理。</span>
      <Button
        small
        onClick={() => {
          void repairHook(getBridge());
        }}
      >
        一键启用
      </Button>
    </div>
  );
}
