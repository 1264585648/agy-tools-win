# desktop — 桌面应用

> 整体架构：[ARCHITECTURE.md](../ARCHITECTURE.md) · 上级模块：[agy-tools 仓库根](../_ARCH.md)

## 架构概述

Tauri v2 桌面应用：React 前端（src）经 Tauri 命令与事件使用 Rust 外壳（src-tauri），外壳再驱动 Python 核心。
本目录放前端的构建、类型与规范配置。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `.gitignore` | 配置 | 忽略前端与 Tauri 的生成物。 | — |
| `app-icon.png` | 资源 | 应用图标源图。 | — |
| `eslint.config.js` | 配置 | ESLint 规则：严格的类型检查规则与 React Hooks 规则。 | — |
| `index.html` | 核心 | 页面外壳：提供 #root 并加载 src/main.tsx。 | — |
| `package.json` | 配置 | 前端依赖与 dev、build、typecheck、lint、test 脚本。 | — |
| `pnpm-lock.yaml` | 配置 | 前端依赖锁定。 | — |
| `tsconfig.json` | 配置 | TypeScript 严格模式配置。 | — |
| `vite.config.ts` | 配置 | Vite 构建与 Vitest 配置：固定开发端口、jsdom 测试环境与测试准备文件。 | — |
| `src/` | 子模块 | desktop/src — 前端。React + zustand 前端：领域规则（domain）、状态（state）、界面（components）、后端桥（bridge）与终端（terminal）。 | [_ARCH.md](src/_ARCH.md) |
| `src-tauri/` | 子模块 | desktop/src-tauri — Rust 外壳。Tauri 应用外壳：窗口、菜单、权限，以及在伪终端里运行 agy-core launch 的终端会话。 | [_ARCH.md](src-tauri/_ARCH.md) |

## 模块依赖

- 其他：本目录只有配置；前端（src）经 Tauri 命令与事件使用外壳（src-tauri），外壳通过 agy-core 使用 agylib。
