/**
 * [INPUT]
 * - components/ui/BrandMark::BrandMark (POS: 应用品牌徽标)
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Icon::Icon (POS: 图标)
 * - components/dialogs/DiscoveredAccounts::importableCount (POS: 账号发现)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/commands::openAccounts, openNewSession (POS: 用户命令)
 * - state/ide::CLIENT_LABELS, launchableTargets, useIde (POS: 客户端与 IDE 启动)
 * - state/ui::useUi (POS: 界面状态)
 * [OUTPUT]
 * - EmptyStage: 空状态
 * [POS] 空状态引导。没有会话时的引导：没有账号就引导导入本机已有账号或添加，否则引导新建会话，
 *       也可直接打开已安装的 Antigravity 客户端或 Antigravity IDE。
 */

import { useAccounts } from '../state/accounts';
import { openAccounts, openNewSession } from '../state/commands';
import { CLIENT_LABELS, launchableTargets, useIde } from '../state/ide';
import { useUi } from '../state/ui';
import { BrandMark } from './ui/BrandMark';
import { Button } from './ui/Button';
import { Icon } from './ui/Icon';
import { shortcutLabel } from '../platform/keys';
import { importableCount } from './dialogs/DiscoveredAccounts';

export function EmptyStage() {
  const hasAccounts = useAccounts((state) => (state.snapshot?.accounts.length ?? 0) > 0);
  const clients = useAccounts((state) => state.snapshot?.clients);
  const openDialog = useUi((state) => state.open);
  const found = useAccounts((state) => importableCount(state.discovered));
  const importing = useAccounts((state) => state.importing);
  const importDiscovered = useAccounts((state) => state.importDiscovered);
  const opening = useIde((state) => state.opening);
  const openClient = useIde((state) => state.open);
  const launchables = launchableTargets(clients);

  return (
    <div className="empty-stage">
      <BrandMark />
      {hasAccounts ? (
        <>
          <h1>开始一个新会话</h1>
          <p>选好文件夹和账号就能开始。要同时做几件事，就多开几个会话，每个会话可以用不同的账号。</p>
          <div className="empty-stage__actions">
            <Button
              variant="primary"
              icon={<Icon name="plus" />}
              onClick={() => {
                openNewSession();
              }}
            >
              新建会话 <kbd className="empty-stage__kbd">{shortcutLabel('N')}</kbd>
            </Button>
            {launchables.map(({ target }) => (
              <Button
                key={target}
                icon={<Icon name="terminal" />}
                busy={opening?.target === target && opening.email === ''}
                disabled={opening !== null}
                title={`打开 ${CLIENT_LABELS[target]}；要换账号，在「管理账号」里选择对应客户端`}
                onClick={() => {
                  void openClient(target);
                }}
              >
                打开 {CLIENT_LABELS[target]}
              </Button>
            ))}
            <Button onClick={openAccounts}>管理账号</Button>
          </div>
        </>
      ) : (
        <>
          <h1>欢迎使用 Agy 管家</h1>
          <p>
            {found > 0
              ? `在本机发现 ${String(found)} 个已登录过的账号，可以直接导入。添加多个账号后，额度用完会自动换到下一个。`
              : '先添加一个 Google 账号。添加多个账号后，额度用完会自动换到下一个。'}
          </p>
          <div className="empty-stage__actions">
            {found > 0 && (
              <Button
                variant="primary"
                busy={importing}
                icon={<Icon name="user" />}
                onClick={() => void importDiscovered(null)}
              >
                导入 {found} 个账号
              </Button>
            )}
            <Button
              variant={found > 0 ? 'secondary' : 'primary'}
              icon={<Icon name="plus" />}
              onClick={() => {
                openDialog({ kind: 'add-account' });
              }}
            >
              添加账号
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
