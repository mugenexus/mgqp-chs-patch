@echo off
chcp 65001 >nul
if exist "Data_PrePatch_BAK" (
    rmdir /s /q "Data"
    rename "Data_PrePatch_BAK" "Data"
    echo 已恢复补丁前的 Data 目录。
)
if exist "Game.rgss3a.bak" (
    if not exist "Game.rgss3a" (
        rename "Game.rgss3a.bak" "Game.rgss3a"
        echo 已恢复原版 Game.rgss3a。
    )
)
echo 卸载完成。
pause
