/**
 * [INPUT]
 * - domain/updateCheck::ReleaseUpdate (POS: 更新检查)
 * [OUTPUT]
 * - useUi: 界面状态仓库
 * - errorMessage: 异常转成用户可读的句子
 * - Dialog / Toast / Boot / Page: 界面状态类型
 * - PAGES: 主导航的页面顺序
 * [POS] 界面状态。当前页面、对话框栈、提示条、启动状态与版本更新状态。
 */

import { create } from 'zustand';
import type { ReleaseUpdate } from '../domain/updateCheck';

/** The main views: an overview, the account list, and the settings. */
export type Page = 'dashboard' | 'accounts' | 'settings';
export const PAGES: readonly Page[] = ['dashboard', 'accounts', 'settings'];

export type Dialog =
  | { kind: 'add-account' }
  | { kind: 'account-token'; email: string }
  | { kind: 'import-tokens' }
  | { kind: 'account-meta'; email: string }
  | { kind: 'remove-accounts'; emails: string[] }
  | { kind: 'about' };

export type UpdateState =
  | { kind: 'available'; update: ReleaseUpdate }
  | { kind: 'downloading'; update: ReleaseUpdate }
  | { kind: 'ready'; update: ReleaseUpdate }
  | { kind: 'restarting'; update: ReleaseUpdate }
  | { kind: 'error'; update: ReleaseUpdate; message: string };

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
const MAX_TOASTS = 3;
let nextToast = 1;

interface UiState {
  page: Page;
  boot: Boot;
  dialogs: Dialog[];
  toasts: Toast[];
  updateState: UpdateState | null;
  dismissedUpdateVersion: string | null;
  setPage: (page: Page) => void;
  setBoot: (boot: Boot) => void;
  open: (dialog: Dialog) => void;
  /** Closes the top dialog. */
  close: () => void;
  notify: (message: string, tone?: ToastTone) => void;
  dismiss: (id: number) => void;
  setUpdateState: (updateState: UpdateState | null) => void;
  dismissUpdate: () => void;
}

export const useUi = create<UiState>()((set) => ({
  page: 'dashboard',
  boot: { phase: 'loading' },
  dialogs: [],
  toasts: [],
  updateState: null,
  dismissedUpdateVersion: null,
  setPage: (page) => {
    set({ page });
  },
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
    set((state) => {
      // Deduplicate identical active messages and cap visible toasts so errors never flood the UI.
      const deduped = state.toasts.filter((toast) => toast.message !== message);
      return { toasts: [...deduped, { id, message, tone }].slice(-MAX_TOASTS) };
    });
    setTimeout(() => {
      set((state) => ({ toasts: state.toasts.filter((toast) => toast.id !== id) }));
    }, TOAST_MS);
  },
  dismiss: (id) => {
    set((state) => ({ toasts: state.toasts.filter((toast) => toast.id !== id) }));
  },
  setUpdateState: (updateState) => {
    set({ updateState });
  },
  dismissUpdate: () => {
    set((state) => ({
      dismissedUpdateVersion: state.updateState?.update.version ?? state.dismissedUpdateVersion,
      updateState: null,
    }));
  },
}));

export function errorMessage(error: unknown): string {
  return error instanceof Error && error.message !== '' ? error.message : '操作没有成功，请再试一次';
}
