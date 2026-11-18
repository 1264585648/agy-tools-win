import { getBridge } from '../../bridge';
import { useSessions, isAlive } from '../../state/sessions';
import { useUi } from '../../state/ui';
import { Button } from '../ui/Button';
import { Dialog } from '../ui/Dialog';

export function CloseSessionDialog({ id, inert }: { id: string; inert: boolean }) {
  const close = useUi((state) => state.close);
  const title = useSessions((state) => state.sessions.find((session) => session.id === id)?.title);
  return (
    <Dialog
      title="结束这个会话？"
      inert={inert}
      onClose={close}
      width={440}
      footer={
        <>
          <Button onClick={close}>取消</Button>
          <Button
            variant="danger"
            data-autofocus
            onClick={() => {
              useSessions.getState().close(id);
              close();
            }}
          >
            结束会话
          </Button>
        </>
      }
    >
      <p className="muted">
        「{title ?? '会话'}」还在运行。结束后，里面正在进行的任务会中断。
      </p>
    </Dialog>
  );
}

export function QuitDialog({ inert }: { inert: boolean }) {
  const close = useUi((state) => state.close);
  const running = useSessions((state) => state.sessions.filter(isAlive).length);
  return (
    <Dialog
      title="退出 Agy 管家？"
      inert={inert}
      onClose={close}
      width={440}
      footer={
        <>
          <Button onClick={close}>取消</Button>
          <Button
            variant="danger"
            data-autofocus
            onClick={() => {
              void getBridge().quit();
            }}
          >
            退出
          </Button>
        </>
      }
    >
      <p className="muted">还有 {running} 个会话在运行，退出后它们都会结束。</p>
    </Dialog>
  );
}
