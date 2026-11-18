import { localPart } from '../domain/format';
import { phaseOf } from '../domain/session';
import { isRotating } from '../domain/session';
import type { Session } from '../domain/types';
import { openAccounts, resumeSession } from '../state/commands';
import { useSessions } from '../state/sessions';
import { useUi } from '../state/ui';
import { Button } from './ui/Button';
import { Icon } from './ui/Icon';

interface BannerContent {
  tone: 'warn' | 'low' | 'info';
  text: string;
  actions: { label: string; run: () => void }[];
}

function useContent(session: Session): BannerContent | null {
  const openDialog = useUi((state) => state.open);
  const close = useSessions((state) => state.close);
  const status = session.status;
  const conversation = status?.conversation_id ?? '';
  const again = () => {
    void resumeSession(session, session.account).catch(() => undefined);
  };
  switch (phaseOf(session)) {
    case 'exhausted':
      return isRotating(session)
        ? {
            tone: 'warn',
            text: status?.message || '参与自动轮换的账号额度都用完了',
            actions: [{ label: '查看账号', run: openAccounts }],
          }
        : {
            tone: 'warn',
            text: status?.message || `${localPart(session.account)} 的额度已用完`,
            actions: [
              {
                label: '换个账号继续',
                run: () => {
                  openDialog({
                    kind: 'new-session',
                    preset: {
                      cwd: session.cwd,
                      model: session.model,
                      resume: { conversationId: conversation, replaces: session.id },
                    },
                  });
                },
              },
            ],
          };
    case 'failed':
      return {
        tone: 'low',
        text: status?.message || '会话没有启动成功',
        actions: [
          { label: '重试', run: again },
          { label: '关闭', run: () => { close(session.id); } },
        ],
      };
    case 'ended':
      return {
        tone: 'info',
        text: '会话已结束',
        actions: [
          { label: conversation === '' ? '重新开始' : '继续这个对话', run: again },
          { label: '关闭', run: () => { close(session.id); } },
        ],
      };
    default:
      return null;
  }
}

export function SessionBanner({ session }: { session: Session }) {
  const content = useContent(session);
  if (!content) return null;
  return (
    <div className={`session-banner session-banner--${content.tone}`} role="status">
      <Icon name="alert" size={15} />
      <span className="session-banner__text">{content.text}</span>
      {content.actions.map((action) => (
        <Button key={action.label} small onClick={action.run}>
          {action.label}
        </Button>
      ))}
    </div>
  );
}
