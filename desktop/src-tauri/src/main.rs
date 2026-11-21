// [INPUT]
// - lib::run (POS: 应用装配)
// [OUTPUT]
// - main: 可执行文件入口
// [POS] 进程入口。调用库的 run 启动应用；发布版不弹出控制台窗口。

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    agy_manager_lib::run()
}
