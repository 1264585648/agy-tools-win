/**
 * [INPUT]
 * - bridge::getBridge (POS: 后端桥入口)
 * - domain/format::folderName, localPart (POS: 文案格式化)
 * - domain/session::currentAccount, isRotating (POS: 会话状态语义)
 * - domain/types::Session, SessionStatus (POS: 领域类型)
 * - state/ui::useUi (POS: 界面状态)
 * - terminal/geometry::estimateGrid (POS: 终端尺寸估算)
 * - terminal/managed::disposeTerminal, ManagedTerminal, registerTerminal (POS: 托管终端)
 * [OUTPUT]
 * - useSessions: 会话状态仓库
 * - isAlive: 会话是否仍在运行
 * - StartOptions: 启动会话的参数
 * [POS] 会话状态。会话列表与当前会话：启动、切换、关闭，应用后端汇报的状态与结束，
 *       并为每个会话保留一个终端。
 */

import { create } from 'zustand';
import { getBridge } from '../bridge';
import { folderName, localPart } from '../domain/format';
import { currentAccount, displayStateOf, isRotating, phaseOf, sessionTitle } from '../domain/session';
import type { Session, SessionStatus } from '../domain/types';
import { estimateGrid } from '../terminal/geometry';
import { disposeTerminal, ManagedTerminal, registerTerminal } from '../terminal/managed';
import { resolveTerminalTheme, systemPrefersDark } from '../terminal/theme';
import { loadTerminalAppearance, loadTerminalFontSize } from './prefs';
import { useUi } from './ui';

export interface StartOptions {
  account: string;
  model: string;
  cwd: string;
  /** Conversation to reopen; empty or absent for a new one. */
  resume?: string;
}

interface SessionsState {
  sessions: Session[];
  activeId: string | null;
  start: (options: StartOptions) => Promise<string>;
  activate: (id: string) => void;
  cycle: (step: 1 | -1) => void;
  /** Ends the session if it is still running and removes it. */
  close: (id: string) => void;
  applyStatus: (id: string, status: SessionStatus) => void;
  applyExit: (id: string, code: number | null) => void;
}

export const isAlive = (session: Session): boolean => session.exitCode === undefined;

interface Early {
  status?: SessionStatus;
  exit?: { code: number | null };
}

/** Events can beat the call that creates the session; they wait here for it. */
const early = new Map<string, Early>();
/** Sessions the user has closed: their last events are dropped. */
const closed = new Set<string>();

export const useSessions = create<SessionsState>()((set, get) => {
  const patch = (id: string, change: (session: Session) => Session) => {
    set((state) => ({
      sessions: state.sessions.map((session) => (session.id === id ? change(session) : session)),
    }));
  };
  const known = (id: string) => get().sessions.some((session) => session.id === id);

  return {
    sessions: [],
    activeId: null,

    start: async (options) => {
      const bridge = getBridge();
      const fontSize = loadTerminalFontSize();
      const { theme } = resolveTerminalTheme(loadTerminalAppearance(), systemPrefersDark());
      const grid = estimateGrid(useUi.getState().stage, fontSize);
      // The terminal exists before the session does, so no early output is lost.
      const session = { id: '' };
      const terminal = new ManagedTerminal(
        grid,
        {
          send: (data) => {
            bridge.writeSession(session.id, data);
          },
          resize: (cols, rows) => {
            bridge.resizeSession(session.id, cols, rows);
          },
          openLink: (url) => {
            bridge.openUrl(url).catch(() => {
              useUi.getState().notify('没能打开链接', 'error');
            });
          },
        },
        { fontSize, theme },
      );
      let id: string;
      try {
        id = await bridge.createSession({ ...options, resume: options.resume ?? '', ...grid }, (bytes) => {
          terminal.write(bytes);
        });
      } catch (error) {
        terminal.dispose();
        throw error;
      }
      session.id = id;
      registerTerminal(id, terminal);

      set((state) => ({
        sessions: [
          ...state.sessions,
          {
            id,
            title: folderName(options.cwd),
            cwd: options.cwd,
            account: options.account,
            model: options.model,
            status: null,
          },
        ],
        activeId: id,
      }));
      const pending = early.get(id);
      early.delete(id);
      if (pending?.status) get().applyStatus(id, pending.status);
      if (pending?.exit) get().applyExit(id, pending.exit.code);
      return id;
    },

    activate: (id) => {
      if (!known(id)) return;
      set((state) => ({
        activeId: id,
        sessions: state.sessions.map((session) =>
          session.id === id && session.unread ? { ...session, unread: false } : session,
        ),
      }));
    },

    cycle: (step) => {
      const { sessions, activeId } = get();
      if (sessions.length < 2) return;
      const index = sessions.findIndex((session) => session.id === activeId);
      const next = sessions[(index + step + sessions.length) % sessions.length];
      if (next) get().activate(next.id);
    },

    close: (id) => {
      const session = get().sessions.find((item) => item.id === id);
      if (!session) return;
      closed.add(id);
      if (isAlive(session)) getBridge().closeSession(id);
      disposeTerminal(id);
      set((state) => {
        const index = state.sessions.findIndex((item) => item.id === id);
        const sessions = state.sessions.filter((item) => item.id !== id);
        const activeId =
          state.activeId === id ? (sessions[Math.min(index, sessions.length - 1)]?.id ?? null) : state.activeId;
        return { sessions, activeId };
      });
    },

    applyStatus: (id, status) => {
      if (closed.has(id)) return;
      const session = get().sessions.find((item) => item.id === id);
      if (!session) {
        early.set(id, { ...early.get(id), status });
        return;
      }
      const nextTitle = sessionTitle({ ...session, status });
      const prevPhase = phaseOf(session);
      const prevDisplay = displayStateOf(session);
      const nextDisplay = displayStateOf({ ...session, status });
      const background = id !== get().activeId;
      const needsAttention =
        background &&
        ((prevDisplay === 'busy' && nextDisplay === 'idle') ||
          (prevPhase !== 'exhausted' && status.state === 'exhausted') ||
          (prevPhase !== 'failed' && status.state === 'failed'));
      patch(id, (current) => ({
        ...current,
        status,
        title: nextTitle,
        unread: current.unread || needsAttention,
      }));
      const before = currentAccount(session);
      if (isRotating(session) && before !== '' && status.account !== '' && status.account !== before) {
        useUi.getState().notify(`「${nextTitle}」已自动换到 ${localPart(status.account)}`);
      }
    },

    applyExit: (id, code) => {
      if (closed.has(id)) return;
      if (!known(id)) {
        early.set(id, { ...early.get(id), exit: { code } });
        return;
      }
      const background = id !== get().activeId;
      patch(id, (session) => ({
        ...session,
        exitCode: code,
        unread: session.unread || background,
      }));
    },
  };
});
