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
