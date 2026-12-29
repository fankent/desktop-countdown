# 参与贡献

欢迎提交 Issue 反馈问题，也欢迎 Pull Request。本项目体积小、模块边界清晰，改动前建议先开 Issue 说明意图。

## 环境准备

要求 Windows 10/11 64 位、Python 3.13（已在 3.13.14 上验证）。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --index-url https://pypi.org/simple -r requirements-dev.txt
.\.venv\Scripts\python.exe main.py
```

## 提交前检查

```powershell
# 纯逻辑单元测试（18 项，不需要桌面会话）
.\.venv\Scripts\python.exe -m unittest discover -s tests

# 涉及界面、原生窗口样式、托盘或胶囊行为时，跑真实桌面端到端测试
.\.venv\Scripts\python.exe tools\smoke_test.py
```

`tools\smoke_test.py` 需要交互式 Windows 桌面会话，因此不在 CI 中运行；`tools\test_exe.py` 还需要先执行 `build.ps1` 构建出 `dist\CountdownBar\CountdownBar.exe`。两个脚本都会把桌面截图写入 `screenshots/`，其中部分文件名与 README 配图同名；**提交前务必运行 `tools\capture_readme_assets.py` 重新生成干净的配图**，避免把桌面或浏览器内容带入仓库。

## 约定

- 计时状态机、格式化与颜色插值集中在 `countdown_bar/core.py`，**保持无 Qt 依赖**，这样才能在无 GUI 环境跑单测。
- 配色与几何常量集中在 `core.py` / `theme.py`，避免在绘制代码里散落魔法数字。
- 新增第三方依赖时，同步更新 `requirements.txt` 或 `requirements-dev.txt`，并在 `THIRD_PARTY_NOTICES.md` 与 `licenses/` 中补齐许可声明。
- 提交信息使用 Conventional Commits 风格，例如 `feat: ...`、`fix: ...`、`docs: ...`、`test: ...`。
- `.venv/`、`dist/`、`build/`、`*.exe`、`*.zip`、临时截图与日志文件已由 `.gitignore` 排除，请勿强制提交；二进制产物通过 GitHub Release 分发。
- 提交即表示同意你的贡献按仓库的 MIT License 授权。
