//! Self-contained macOS in-app updater backed by GitHub Releases.
//!
//! Fetches release metadata through `curl` under the user's login environment (bypassing
//! WebView CSP restrictions and inheriting system proxy settings), stages and verifies the
//! matching `arm64`/`x64` bundle cleanly in a temporary directory, and atomically swaps the
//! running `.app` only when the user chooses to restart.

// [INPUT]
// - proc::run (POS: 带期限的子进程)
// - release::parse_release, UpdateInfo (POS: 发布元数据解析)
// - shell_env::get (POS: 登录 shell 环境)
// [OUTPUT]
// - UpdateInfo / Updater: 更新检查、下载校验与重启安装器
// [POS] 应用内更新器。负责在 macOS 上检查 GitHub 新版本、下载并校验对应架构安装包，
//       以及在用户确认重启后安全替换当前 `.app` 并重新拉起。

use crate::{proc, release, shell_env};
pub use crate::release::UpdateInfo;
use std::ffi::OsStr;
use std::fs::{self, OpenOptions};
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

const RELEASES_API_URL: &str = "https://api.github.com/repos/lyleway/agy-tools/releases/latest";
const APP_BUNDLE_NAME: &str = "Agy 管家.app";
const CHECK_TIMEOUT: Duration = Duration::from_secs(12);
const DOWNLOAD_TIMEOUT: Duration = Duration::from_secs(180);
const TOOL_TIMEOUT: Duration = Duration::from_secs(30);

const APPLY_SCRIPT: &str = r#"
OLD_PID="$1"
STAGED_APP="$2"
TARGET_APP="$3"
STAGE_DIR="$4"
RELAUNCH="$5"
BACKUP_APP="${TARGET_APP}.updating-bak"

i=0
while kill -0 "$OLD_PID" 2>/dev/null && [ "$i" -lt 80 ]; do
  sleep 0.1
  i=$((i + 1))
done

rm -rf "$BACKUP_APP"
if [ -e "$TARGET_APP" ]; then
  mv "$TARGET_APP" "$BACKUP_APP" || exit 1
fi
if ditto "$STAGED_APP" "$TARGET_APP"; then
  xattr -cr "$TARGET_APP" >/dev/null 2>&1 || true
  rm -rf "$BACKUP_APP" "$STAGE_DIR"
  if [ "$RELAUNCH" = "1" ]; then
    sleep 0.2
    open "$TARGET_APP" >/dev/null 2>&1 || true
  fi
else
  rm -rf "$TARGET_APP"
  if [ -e "$BACKUP_APP" ]; then
    mv "$BACKUP_APP" "$TARGET_APP" || true
  fi
  rm -rf "$STAGE_DIR"
  exit 1
fi
"#;

#[derive(Clone, Debug)]
struct StagedUpdate {
    version: String,
    stage_dir: PathBuf,
    app_path: PathBuf,
}

#[derive(Default)]
pub struct Updater {
    staged: Mutex<Option<StagedUpdate>>,
    busy: Mutex<bool>,
}

struct BusyGuard<'a> {
    flag: &'a Mutex<bool>,
}

impl Drop for BusyGuard<'_> {
    fn drop(&mut self) {
        let mut guard = self.flag.lock().unwrap_or_else(|p| p.into_inner());
        *guard = false;
    }
}

struct StageDirGuard(Option<PathBuf>);

impl StageDirGuard {
    fn disarm(&mut self) {
        self.0 = None;
    }
}

impl Drop for StageDirGuard {
    fn drop(&mut self) {
        if let Some(dir) = self.0.take() {
            let _ = fs::remove_dir_all(dir);
        }
    }
}

fn bundle_from_exe(exe: &Path) -> Result<PathBuf, String> {
    let bundle = exe
        .parent()
        .and_then(Path::parent)
        .and_then(Path::parent)
        .ok_or_else(|| "仅支持已安装的桌面版应用内更新，请使用新版安装包".to_string())?;
    if bundle.extension() != Some(OsStr::new("app"))
        || !bundle.join("Contents/MacOS/agy-manager").is_file()
    {
        return Err("仅支持已安装的桌面版应用内更新，开发模式请从源码重新构建".to_string());
    }
    Ok(bundle.to_path_buf())
}

fn current_app_bundle() -> Result<PathBuf, String> {
    let exe = std::env::current_exe().map_err(|_| "无法定位当前应用程序路径".to_string())?;
    bundle_from_exe(&exe)
}

fn ensure_writable_dir(dir: &Path) -> Result<(), String> {
    let probe = dir.join(format!(".agy-update-probe-{}", std::process::id()));
    OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&probe)
        .map_err(|_| "没有权限写入当前应用目录，请将应用放到可写目录后更新".to_string())?;
    let _ = fs::remove_file(probe);
    Ok(())
}

fn curl_command() -> Command {
    let mut command = Command::new("/usr/bin/curl");
    command.env_clear().envs(shell_env::get());
    command
}

fn verify_sha256(archive: &Path, expected: &str) -> Result<(), String> {
    let mut cmd = Command::new("/usr/bin/shasum");
    cmd.args(["-a", "256"]).arg(archive);
    let output = proc::run(&mut cmd, TOOL_TIMEOUT)
        .map_err(|_| "校验安装包完整性超时，请重试".to_string())?;
    if !output.status.success() {
        return Err("无法校验安装包完整性，请重试或前往下载页手动安装".to_string());
    }
    let text = String::from_utf8_lossy(&output.stdout);
    let actual = text.split_whitespace().next().unwrap_or("");
    if !actual.eq_ignore_ascii_case(expected) {
        return Err("安装包校验未通过，请重试或前往下载页手动安装".to_string());
    }
    Ok(())
}

fn validate_staged_app(stage_dir: &Path) -> Result<PathBuf, String> {
    let app_dir = stage_dir.join(APP_BUNDLE_NAME);
    if !app_dir.join("Contents/MacOS/agy-manager").is_file()
        || !app_dir.join("Contents/Resources/core/bin/agy-core").is_file()
    {
        return Err("下载的安装包内容不完整，请重试或前往下载页手动安装".to_string());
    }
    Ok(app_dir)
}

fn build_apply_command(
    old_pid: u32,
    staged_app: &Path,
    target_app: &Path,
    stage_dir: &Path,
    relaunch: bool,
) -> Command {
    let mut cmd = Command::new("/bin/sh");
    cmd.arg("-c")
        .arg(APPLY_SCRIPT)
        .arg("agy-updater")
        .arg(old_pid.to_string())
        .arg(staged_app)
        .arg(target_app)
        .arg(stage_dir)
        .arg(if relaunch { "1" } else { "0" })
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .process_group(0);
    cmd
}

pub fn check() -> Result<Option<UpdateInfo>, String> {
    let mut cmd = curl_command();
    cmd.args([
        "-fsSL",
        "--max-time",
        "10",
        "-H",
        "Accept: application/vnd.github+json",
        "-H",
        "User-Agent: agy-manager",
        RELEASES_API_URL,
    ]);
    let output = proc::run(&mut cmd, CHECK_TIMEOUT)
        .map_err(|_| "检查更新连接超时，请稍后再试".to_string())?;
    if !output.status.success() {
        return Err("检查更新失败，请检查网络或代理设置".to_string());
    }
    Ok(release::parse_release(
        env!("CARGO_PKG_VERSION"),
        std::env::consts::ARCH,
        &output.stdout,
    ))
}

impl Updater {
    fn acquire_busy(&self) -> Result<BusyGuard<'_>, String> {
        let mut busy = self.busy.lock().unwrap_or_else(|p| p.into_inner());
        if *busy {
            return Err("正在准备更新，请稍候".to_string());
        }
        *busy = true;
        Ok(BusyGuard { flag: &self.busy })
    }

    pub fn prepare(&self, info: UpdateInfo) -> Result<String, String> {
        let _busy = self.acquire_busy()?;
        if let Some(existing) = self
            .staged
            .lock()
            .unwrap_or_else(|p| p.into_inner())
            .as_ref()
            .filter(|staged| staged.version == info.version && staged.app_path.is_dir())
        {
            return Ok(existing.version.clone());
        }

        let download_url = info
            .download_url
            .filter(|u| u.starts_with("https://"))
            .ok_or_else(|| "当前版本未提供自动更新包，请点击「更新内容」手动下载".to_string())?;
        let target_app = current_app_bundle()?;
        let parent_dir = target_app
            .parent()
            .ok_or_else(|| "无法确定应用安装目录".to_string())?;
        ensure_writable_dir(parent_dir)?;

        let stamp = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_millis())
            .unwrap_or(0);
        let stage_dir = std::env::temp_dir()
            .join(format!("agy-manager-update-{}-{stamp}", std::process::id()));
        fs::create_dir_all(&stage_dir)
            .map_err(|_| "无法创建临时更新目录，请检查磁盘空间".to_string())?;
        let mut guard = StageDirGuard(Some(stage_dir.clone()));

        let archive_path = stage_dir.join("update.tar.gz");
        let mut dl = curl_command();
        dl.args(["-fSL", "--retry", "2", "--connect-timeout", "15", "--max-time", "180", "-o"])
            .arg(&archive_path)
            .arg(&download_url);
        let dl_out = proc::run(&mut dl, DOWNLOAD_TIMEOUT)
            .map_err(|_| "下载更新超时，请检查网络或代理设置后重试".to_string())?;
        if !dl_out.status.success() {
            return Err("下载更新失败，请检查网络后重试或前往下载页手动安装".to_string());
        }

        if let Some(expected) = info.sha256.as_deref() {
            verify_sha256(&archive_path, expected)?;
        }

        let mut tar = Command::new("/usr/bin/tar");
        tar.arg("-xzf").arg(&archive_path).arg("-C").arg(&stage_dir);
        let tar_out = proc::run(&mut tar, TOOL_TIMEOUT)
            .map_err(|_| "解压安装包超时，请重试".to_string())?;
        if !tar_out.status.success() {
            return Err("解压安装包失败，请重试或前往下载页手动安装".to_string());
        }
        let _ = fs::remove_file(&archive_path);

        let app_path = validate_staged_app(&stage_dir)?;
        let staged = StagedUpdate {
            version: info.version.clone(),
            stage_dir,
            app_path,
        };
        let previous = self
            .staged
            .lock()
            .unwrap_or_else(|p| p.into_inner())
            .replace(staged);
        guard.disarm();
        if let Some(old) = previous {
            let _ = fs::remove_dir_all(old.stage_dir);
        }
        Ok(info.version)
    }

    pub fn spawn_apply(&self) -> Result<(), String> {
        let staged = self
            .staged
            .lock()
            .unwrap_or_else(|p| p.into_inner())
            .take()
            .ok_or_else(|| "更新包尚未准备好，请重新点击更新".to_string())?;
        if !staged.app_path.is_dir() {
            let _ = fs::remove_dir_all(&staged.stage_dir);
            return Err("暂存的更新包已失效，请重新下载更新".to_string());
        }
        let target_app = match current_app_bundle() {
            Ok(path) => path,
            Err(err) => {
                *self.staged.lock().unwrap_or_else(|p| p.into_inner()) = Some(staged);
                return Err(err);
            }
        };
        if let Some(parent) = target_app.parent() {
            if let Err(err) = ensure_writable_dir(parent) {
                *self.staged.lock().unwrap_or_else(|p| p.into_inner()) = Some(staged);
                return Err(err);
            }
        }

        let mut cmd = build_apply_command(
            std::process::id(),
            &staged.app_path,
            &target_app,
            &staged.stage_dir,
            true,
        );
        cmd.spawn().map_err(|_| {
            *self.staged.lock().unwrap_or_else(|p| p.into_inner()) = Some(staged);
            "无法启动更新替换程序，请前往下载页手动安装".to_string()
        })?;
        Ok(())
    }

    pub fn cleanup(&self) {
        if let Some(staged) = self.staged.lock().unwrap_or_else(|p| p.into_inner()).take() {
            let _ = fs::remove_dir_all(staged.stage_dir);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct TempDir(PathBuf);

    impl TempDir {
        fn new(tag: &str) -> Self {
            let stamp = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .map(|d| d.as_nanos())
                .unwrap_or(0);
            let path = std::env::temp_dir()
                .join(format!("agy-updater-test-{tag}-{}-{stamp}", std::process::id()));
            fs::create_dir_all(&path).unwrap();
            Self(path)
        }

        fn path(&self) -> &Path {
            &self.0
        }
    }

    impl Drop for TempDir {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn resolves_installed_bundle_and_rejects_non_bundle_exe() {
        let tmp = TempDir::new("bundle");
        let bundle = tmp.path().join(APP_BUNDLE_NAME);
        let exe = bundle.join("Contents/MacOS/agy-manager");
        fs::create_dir_all(exe.parent().unwrap()).unwrap();
        fs::write(&exe, b"bin").unwrap();

        assert_eq!(bundle_from_exe(&exe).unwrap(), bundle);
        assert!(bundle_from_exe(Path::new("/tmp/target/debug/agy-manager")).is_err());
    }

    #[test]
    fn apply_script_replaces_target_bundle_and_cleans_backup_and_stage() {
        let tmp = TempDir::new("apply");
        let stage_dir = tmp.path().join("stage");
        let staged_app = stage_dir.join(APP_BUNDLE_NAME);
        let target_app = tmp.path().join(APP_BUNDLE_NAME);

        fs::create_dir_all(staged_app.join("Contents/MacOS")).unwrap();
        fs::write(staged_app.join("Contents/MacOS/agy-manager"), b"v1.0.2").unwrap();
        fs::create_dir_all(target_app.join("Contents/MacOS")).unwrap();
        fs::write(target_app.join("Contents/MacOS/agy-manager"), b"v1.0.1").unwrap();

        let status = build_apply_command(999_999, &staged_app, &target_app, &stage_dir, false)
            .status()
            .unwrap();
        assert!(status.success());
        assert_eq!(
            fs::read(target_app.join("Contents/MacOS/agy-manager")).unwrap(),
            b"v1.0.2"
        );
        assert!(!stage_dir.exists());
        assert!(!tmp.path().join(format!("{APP_BUNDLE_NAME}.updating-bak")).exists());
    }

    #[test]
    fn apply_script_rolls_back_target_when_staged_bundle_is_missing() {
        let tmp = TempDir::new("rollback");
        let stage_dir = tmp.path().join("stage");
        let missing_staged = stage_dir.join(APP_BUNDLE_NAME);
        let target_app = tmp.path().join(APP_BUNDLE_NAME);

        fs::create_dir_all(&stage_dir).unwrap();
        fs::create_dir_all(target_app.join("Contents/MacOS")).unwrap();
        fs::write(target_app.join("Contents/MacOS/agy-manager"), b"v1.0.1").unwrap();

        let status = build_apply_command(999_999, &missing_staged, &target_app, &stage_dir, false)
            .status()
            .unwrap();
        assert!(!status.success());
        assert_eq!(
            fs::read(target_app.join("Contents/MacOS/agy-manager")).unwrap(),
            b"v1.0.1"
        );
    }
}
