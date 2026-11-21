/**
 * [INPUT]
 * - domain/types::Family (POS: 领域类型)
 * - state/prefs::loadFamily, saveFamily (POS: 本地偏好)
 * - terminal/geometry::Box (POS: 终端尺寸估算)
 * [OUTPUT]
 * - useUi: 界面状态仓库
 * - errorMessage: 异常转成用户可读的句子
 * - Dialog / Toast / Boot / SessionPreset: 界面状态类型
 * [POS] 界面状态。对话框栈、提示条、启动状态、额度列表所示家族与舞台尺寸。
 */

import { create } from 'zustand';
import type { Family } from '../domain/types';
import type { Box } from '../terminal/geometry';
import { loadFamily, saveFamily } from './prefs';

export interface SessionPreset {
  cwd?: string;
  account?: string;
  model?: string;
  /** Conversation to reopen, and the session it replaces. */
  resume?: { conversationId: string; replaces: string };
}

export type Dialog =
  | { kind: 'new-session'; preset?: SessionPreset }
  | { kind: 'accounts' }
  | { kind: 'add-account' }
  | { kind: 'close-session'; id: string }
  | { kind: 'quit' };

export type ToastTone = 'info' | 'success' | 'error';

export interface Toast {
  id: number;
  message: string;
  tone: ToastTone;
}

export type Boot =
  | { phase: 'loading' }
  | { phase: 'ready' }
  | { phase: 'blocked'; title: string; detail: string };

const TOAST_MS = 4500;
let nextToast = 1;

interface UiState {
  boot: Boot;
  dialogs: Dialog[];
  toasts: Toast[];
  /** Size of the area terminals occupy, for choosing a session's first size. */
  stage: Box | null;
  family: Family;
  hookProblem: boolean;
  home: string;
  setBoot: (boot: Boot) => void;
  open: (dialog: Dialog) => void;
  /** Closes the top dialog. */
  close: () => void;
  notify: (message: string, tone?: ToastTone) => void;
  dismiss: (id: number) => void;
  setStage: (stage: Box) => void;
  setFamily: (family: Family) => void;
  setHookProblem: (problem: boolean) => void;
  setHome: (home: string) => void;
}

export const useUi = create<UiState>()((set) => ({
  boot: { phase: 'loading' },
  dialogs: [],
  toasts: [],
  stage: null,
  family: loadFamily(),
  hookProblem: false,
  home: '',
  setBoot: (boot) => {
    set({ boot });
  },
  open: (dialog) => {
    set((state) => ({ dialogs: [...state.dialogs, dialog] }));
  },
  close: () => {
    set((state) => ({ dialogs: state.dialogs.slice(0, -1) }));
  },
  notify: (message, tone = 'info') => {
    const id = nextToast++;
    set((state) => ({ toasts: [...state.toasts, { id, message, tone }] }));
    setTimeout(() => {
      set((state) => ({ toasts: state.toasts.filter((toast) => toast.id !== id) }));
    }, TOAST_MS);
  },
  dismiss: (id) => {
    set((state) => ({ toasts: state.toasts.filter((toast) => toast.id !== id) }));
  },
  setStage: (stage) => {
    set({ stage });
  },
  setFamily: (family) => {
    saveFamily(family);
    set({ family });
  },
  setHookProblem: (hookProblem) => {
    set({ hookProblem });
  },
  setHome: (home) => {
    set({ home });
  },
}));

export function errorMessage(error: unknown): string {
  return error instanceof Error && error.message !== '' ? error.message : '操作没有成功，请再试一次';
}
