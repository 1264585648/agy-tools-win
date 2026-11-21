/**
 * [INPUT]
 * - App::App (POS: 应用根组件)
 * [OUTPUT]
 * - 页面挂载：把 App 渲染进 #root
 * [POS] 前端入口。加载样式并把 App 挂到页面根节点。
 */

import '@xterm/xterm/css/xterm.css';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import './styles/tokens.css';
import './styles/base.css';
import './styles/ui.css';
import './styles/sidebar.css';
import './styles/stage.css';
import './styles/dialog.css';
import './styles/dialogs.css';
import './styles/accounts.css';

const root = document.getElementById('root');
if (!root) throw new Error('The page has no root element');
createRoot(root).render(<App />);
