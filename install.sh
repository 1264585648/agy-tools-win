#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
APP_NAME="Agy 管家.app"
INSTALL_DESKTOP=0

for arg in "$@"; do
  case "$arg" in
    --desktop) INSTALL_DESKTOP=1 ;;
    -h|--help)
      cat <<'EOF'
用法: ./install.sh [--desktop]

  默认       将 bin/ 下的命令行工具软链到 ~/.local/bin
  --desktop  同时构建并安装 macOS 桌面应用到 /Applications/Agy 管家.app
EOF
      exit 0
      ;;
    *)
      echo "未知参数: $arg" >&2
      exit 1
      ;;
  esac
done

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "当前仅支持 macOS（依赖系统 security 钥匙串工具）。" >&2
  exit 1
fi

if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "需要 Python 3.10 及以上版本。" >&2
  exit 1
fi

mkdir -p "${BIN_DIR}"

CLI_COMMANDS=(
  agy-auto
  agy-auto-guard
  agy-auto-hook
  agy-use
  agy-who
  agyq
)

for cmd in "${CLI_COMMANDS[@]}"; do
  ln -sf "${ROOT}/bin/${cmd}" "${BIN_DIR}/${cmd}"
done

echo "已安装命令行工具到 ${BIN_DIR}: ${CLI_COMMANDS[*]}"
if [[ ":${PATH}:" != *":${BIN_DIR}:"* ]]; then
  echo "提示: 请确保 ${BIN_DIR} 已加入 PATH。"
fi

if [[ "${INSTALL_DESKTOP}" -eq 1 ]]; then
  for tool in pnpm cargo; do
    if ! command -v "${tool}" >/dev/null 2>&1; then
      echo "构建桌面应用需要 ${tool}。" >&2
      exit 1
    fi
  done
  if ! cargo tauri --version >/dev/null 2>&1; then
    echo "未找到 cargo-tauri，请先安装: cargo install tauri-cli" >&2
    exit 1
  fi
  (cd "${ROOT}/desktop" && pnpm install --frozen-lockfile && cargo tauri build --bundles app)
  pkill -x "agy-manager" >/dev/null 2>&1 || true
  rm -rf "/Applications/${APP_NAME}"
  ditto "${ROOT}/desktop/src-tauri/target/release/bundle/macos/${APP_NAME}" "/Applications/${APP_NAME}"
  echo "已安装桌面应用到 /Applications/${APP_NAME}"
fi
