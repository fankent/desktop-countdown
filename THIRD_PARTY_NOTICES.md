# 第三方组件与许可声明 / Third-party notices

本项目自身的原创代码采用 **MIT License**（见根目录 `LICENSE`）。本文件说明依赖组件与打包产物各自适用的许可证。**分发可执行文件（例如 Release 中的 `CountdownBar.exe`）或自行打包时，请连同 `LICENSE`、本文件和 `licenses/` 目录一并提供给接收者。**

## 运行时依赖

| 组件 | 版本 | 用途 | 许可证 |
| --- | --- | --- | --- |
| PySide6-Essentials / Shiboken6 / Qt 6 | 6.12.1 | 界面、系统托盘、自绘控件、Win32 窗口样式 | **LGPL-3.0-only** OR GPL-2.0-only OR GPL-3.0-only（本项目按 LGPL-3.0 选项使用） |
| Python 3.13 标准库与运行时 | 3.13.x | 解释器（随打包 exe 分发） | PSF License，及随附组件各自的许可 |
| Pillow | 13.0.0 | 开发期图标生成与测试截图 | MIT-CMU / HPND |

## 构建期工具（不进入最终程序）

| 组件 | 版本 | 许可证 |
| --- | --- | --- |
| PyInstaller | 6.22.3 | GPL-2.0-or-later + **Bootloader Exception** |
| pyinstaller-hooks-contrib | 2026.11 | BSD 风格条款 |
| altgraph / pefile / packaging / setuptools / pywin32-ctypes | 随 `requirements-dev.txt` 安装 | MIT / BSD / Apache-2.0 等宽松许可 |

PyInstaller 的 Bootloader Exception 明确允许将 bootloader 与应用程序组合后按自选许可证分发，因此打包产物不会因 bootloader 而变成 GPL 程序。完整条款见 `licenses/PyInstaller-COPYING.txt`。

## Qt / PySide6 的 LGPL-3.0 义务

1. 程序以动态链接方式使用 Qt 库，未静态链接 Qt，也未修改 Qt 本身。
2. 分发二进制时须随附 LGPL-3.0 与 GPL-3.0 文本（见 `licenses/`）、保留版权声明，并给出对应源码的获取方式：
   - Qt 源码：https://download.qt.io/archive/qt/
   - PySide6 / Shiboken6 源码：https://code.qt.io/cgit/pyside/pyside-setup.git/
   - 官方许可说明：https://doc.qt.io/qtforpython-6/licenses.html
3. 接收者应能替换 Qt 库或与修改版重新链接（LGPL-3.0 第 4 条 d 款）。

> **已知合规提示**：`CountdownBar.spec` 当前使用 PyInstaller `--onefile` 模式，Qt 运行库在启动时解压到临时目录。更稳妥的做法是改为 `--onedir`，让 `dist/CountdownBar/_internal/` 下的 Qt DLL 保持独立、可直接替换。若按 LGPL 选项对外分发二进制，建议先完成该改造；仅分发源码或本地自用不受此限制。详见 README 的「许可证」章节。

## licenses/ 目录

| 文件 | 内容 |
| --- | --- |
| `LGPL-3.0.txt` | GNU Lesser General Public License v3 全文 |
| `GPL-3.0.txt` | GNU General Public License v3 全文（LGPLv3 引用） |
| `PyInstaller-COPYING.txt` | PyInstaller 许可条款与 Bootloader Exception |
| `Pillow-LICENSE.txt` | Pillow / PIL 官方许可文本及其随附组件声明 |

本声明依据 2026-12-29 时 `requirements.txt` 与 `requirements-dev.txt` 锁定的版本编写；升级依赖后应重新核对。本文为事实与合规提示，不构成法律意见。
