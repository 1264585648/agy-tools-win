//! In-app updates outside macOS: none. The upstream releases ship a macOS `.app` only; the
//! Windows build is updated by re-running its installer.

// [INPUT]
// - release::UpdateInfo (POS: 发布信息)
// [OUTPUT]
// - check / Updater: 与 macOS 更新器同样的接口；从不报告新版本
// [POS] 非 macOS 平台的更新器占位。

pub use crate::release::UpdateInfo;

const UNSUPPORTED: &str = "Windows 版暂不支持应用内更新，请重新运行安装程序";

pub fn check() -> Result<Option<UpdateInfo>, String> {
    Ok(None)
}

#[derive(Default)]
pub struct Updater {}

impl Updater {
    pub fn prepare(&self, _info: UpdateInfo) -> Result<String, String> {
        Err(UNSUPPORTED.to_string())
    }

    pub fn spawn_apply(&self) -> Result<(), String> {
        Err(UNSUPPORTED.to_string())
    }

    pub fn cleanup(&self) {}
}
