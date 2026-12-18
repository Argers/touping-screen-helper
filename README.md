# 投屏黑屏助手

一套解决「手机投屏到电脑后，手机熄屏/黑屏导致投屏中断停播」问题的工具，包含 **Windows 电脑端** 和 **Android 手机端** 两部分。

适用背景：荣耀 MagicOS 10/11（Android 16/17）等系统，投屏后锁屏或按电源键熄屏会让视频停播。本方案通过只关闭手机物理屏幕面板、保持系统处于 Awake 状态，实现「手机黑屏、电脑继续播放」，退出投屏或反向操作即恢复亮屏。

## 下载（推荐）

**无需编译，直接下载已打包好的成品：** 👉 [Releases 下载页](https://github.com/Argers/touping-screen-helper/releases)（当前版本 [v1.0.0](https://github.com/Argers/touping-screen-helper/releases/tag/v1.0.0)）

下载页内含 Android APK 和 Windows 全套 EXE / BAT。文件名对照表见 Release 说明。

## 功能特性

- 手机黑屏后继续投屏播放，系统不休眠、投屏不断连
- 多种触发方式（任选、可多选）：
  1. 音量键长按（时长可自定义），短按仍正常调音量
  2. 桌面悬浮球
  3. 通知栏常驻通知（黑屏后下拉即可点黑屏/亮屏）
  4. 翻转手机（屏幕朝下黑屏，翻回亮屏）
  5. 桌面小组件
  6. AI 键 / 桌面快捷方式
- 后台保活：唤醒锁、忽略电池优化、自启动、最近任务隐藏开关
- Windows 端 GUI：快捷键黑屏/亮屏、置顶悬浮球、贴边隐藏，兼容任意投屏软件（Android_Dex、Escrcpy 等）

## 目录结构

```
.
├── 投屏黑屏助手-手机端.apk      # Android 成品（可直接安装）
├── 投屏助手.exe                 # Windows 主程序（GUI）
├── 投屏助手-精简版.exe          # Windows 精简版
├── 投屏联动守护.exe             # 与投屏软件联动的守护进程（默认不用）
├── 联动挂钩控制.exe             # IFEO 联动控制工具
├── 投屏-手机黑屏继续播.bat      # 黑屏命令（备用的批处理版）
├── 投屏-恢复亮屏.bat            # 亮屏命令（备用的批处理版）
├── cast_gui.py / cast_lite.py / cast_watch.py   # Windows 端源码
├── ifeo_ctl.py / ifeo_gui.py / dex_launcher.*   # 联动/启动器源码
├── _apk/                        # Android 端源码工程
│   ├── AndroidManifest.xml
│   ├── build.sh                 # 手工编译脚本（aapt2 + javac + d8 + apksigner）
│   ├── src/com/cast/ctrl/       # Java 源码
│   ├── res/                     # 资源（图标、主题、widget）
│   ├── assets/screenctl.jar     # 黑屏核心 jar（反射 SurfaceControl）
│   └── libs/                    # Shizuku API / Provider 依赖
└── tools/adb.exe                # 随附的 adb 工具
```

## 快速开始

### Android 手机端

1. 手机安装 Shizuku（或 Shevery）并授权，或用电脑 adb 启动 Shizuku 服务
2. 安装 `投屏黑屏助手-手机端.apk`
3. 打开 App，进入「设置 / 保活」页点「授权 / 刷新状态」，允许一次 Shizuku 授权
4. 回到「控制」页，按需开启触发方式（音量键需去系统无障碍设置里开启本服务）
5. 黑屏核心依赖 `assets/screenctl.jar`，App 首次使用会自动推送到手机并执行

> 音量键拦截在 MagicOS 上由前台 Activity 承担：App 停留前台时吞掉长按事件，短按抬键时自行补偿一格音量，因此不会误触系统音量到顶的震动。

### Windows 电脑端

直接双击 `投屏助手.exe` 运行即可，托盘常驻。默认快捷键：

| 快捷键 | 功能 |
|--------|------|
| Ctrl + Alt + B | 手机黑屏（继续投屏） |
| Ctrl + Alt + W | 恢复手机亮屏 |
| Ctrl + Alt + H | 显示/隐藏主窗口 |
| Ctrl + Alt + F | 显示/隐藏悬浮球 |

配置保存在 `%APPDATA%\TouPingAssistant\config.json`，可改 adb 路径和快捷键。`投屏联动守护.exe` 为可选组件，默认关闭，手动模式无需运行。

## 从源码构建

### Android

需要 Android SDK build-tools 35、JDK 21、Python 3.12，以及 Shizuku 的 api/provider classes.jar。编辑 `_apk/build.sh` 顶部几个工具路径后运行：

```bash
cd _apk
bash build.sh
```

产物为 `_apk/build/CastCtrl.apk`。脚本会自动生成调试签名密钥 `debug.keystore`。

### Windows

安装了 Python 3.12 与 PyInstaller 后：

```bash
pip install pyinstaller pywin32 pillow
pyinstaller 投屏助手.spec
```

## 注意事项

- 手机端所有能力依赖 Shizuku/Shevery 提供的 shell 权限，无需 root
- 极端内存紧张时，普通 App 无法保证 100% 不被系统回收；建议保持「常驻通知」开启以加固保活
- 本项目为个人学习/实用工具，按「现状」提供，不附带任何担保
