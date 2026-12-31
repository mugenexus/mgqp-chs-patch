# 勇者大战魔物娘！RPG（v3.06）精校汉化补丁

面向 Git 协作维护与 GitHub Releases 分发的《勇者大战魔物娘！RPG》v3.06 精校汉化项目。

## 仓库原则
- **Git 仓库只存纯文本与脚本**（`translations/`、`GLOSSARY.json`、`tools/`、`installer/`），不含任何原版游戏二进制资产，支持逐行 diff 与 PR 协同修字。
- **玩家安装包通过 GitHub Releases 分发**（由 `tools/build_release.py` 一键生成）。

## 玩家安装方法
1. 从 GitHub Releases 下载最新 `mgqp-chs-patch-v3.06-vX.Y.Z.zip`。
2. 解压到你的原版 v3.06 游戏根目录（与 `Game.exe` 同级）。
3. 双击 `apply_patch.bat`（自动解包/备份原版文件并写入精校汉化）。
4. 如需还原原版，双击 `uninstall_patch.bat`。

## 维护与更新工作流
```powershell
# 1. 从本地 Data_JP 与精校 Data 导出/同步纯文本语料（支持 --changed-only 或 --migrate）
python tools\sync_corpus.py --changed-only

# 2. 质检（检查 RGSS 控制符、@note 标签与术语表）
python tools\lint.py

# 3. 一键打包 GitHub Release 压缩包（输出到 dist/）
python tools\build_release.py --version v1.0.0
```
