@echo off
chcp 65001 >nul
echo ============================================
echo  勇者大战魔物娘RPG v3.06 精校汉化补丁安装器
echo ============================================
python "%~dp0apply_patch.py" --game-dir "%cd%"
if errorlevel 1 (
    echo [错误] 安装失败，请确认已安装 Python 3 并位于游戏根目录运行。
)
pause
