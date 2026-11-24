/**
 * [INPUT]
 * - bridge::getBridge (POS: 后端桥入口)
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Icon::Icon (POS: 图标)
 * - domain/updateCheck::UPGRADE_COMMAND (POS: 更新检查)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/ui::useUi (POS: 界面状态)
 * [OUTPUT]
 * - UpdateBanner: 新版本提醒横幅
 * [POS] 更新提醒横幅。检测到 GitHub 新版本时展示版本与一键复制升级命令/查看更新入口。
 */

import { getBridge } from '../bridge';
import { UPGRADE_COMMAND } from '../domain/updateCheck';
import { useAccounts } from '../state/accounts';
import { useUi } from '../state/ui';
import { Button } from './ui/Button';
import { Icon } from './ui/Icon';

export function UpdateBanner() {
  const update = useUi((state) => state.availableUpdate);
  const setAvailableUpdate = useUi((state) => state.setAvailableUpdate);
  const notify = useUi((state) => state.notify);
  if (!update) return null;

  return (
    <div className="session-banner" role="status">
      <Icon name="spark" size={15} />
      <span className="session-banner__text">发现新版本 v{update.version}</span>
      <Button
        small
        onClick={() => {
          void navigator.clipboard
            .writeText(UPGRADE_COMMAND)
            .then(() => {
              notify('已复制升级命令，请在终端粘贴运行', 'success');
            })
            .catch(() => {
              notify(`请运行：${UPGRADE_COMMAND}`, 'info');
            });
        }}
      >
        复制升级命令
      </Button>
      <Button
        small
        onClick={() => {
          void getBridge().openUrl(update.url);
        }}
      >
        查看更新
      </Button>
      <Button
        small
        onClick={() => {
          setAvailableUpdate(null);
          useAccounts.getState().syncTray();
        }}
      >
        稍后
      </Button>
    </div>
  );
}
