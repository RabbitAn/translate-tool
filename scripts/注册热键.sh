#!/bin/bash
# ============================================================
# 一步到位：本地运行副本 + 登录自启 + 全局热键（立即生效）
#   在本脚本所在目录执行一次即可；文件夹挪位置后重跑一次就自愈。
#   撤销：./卸载自启.sh
# ============================================================
set -u

SRC="$(cd "$(dirname "$0")" && pwd)"
DST="$HOME/.local/share/翻译工具"
AUTODIR="$HOME/.config/autostart"
AUTOFILE="$AUTODIR/translate-tool.desktop"
# 源码所在分区的 UUID：盘重挂载后挂载点可能变化，用它找回同一个盘
UUID="$(findmnt -no UUID --target "$SRC" 2>/dev/null || true)"
MOUNT="$( [ -n "$UUID" ] && findmnt -no TARGET --source "/dev/disk/by-uuid/$UUID" 2>/dev/null || true )"
[ -n "$MOUNT" ] || MOUNT="$(findmnt -no TARGET --target "$SRC" 2>/dev/null || true)"
# 源码目录相对盘根的路径：挂载点变了也能按 UUID 找回来
REL="$( [ -n "$MOUNT" ] && realpath --relative-to="$MOUNT" "$SRC" 2>/dev/null || echo '' )"

say() { printf '\033[32m==>\033[0m %s\n' "$*"; }

mkdir -p "$DST" "$AUTODIR"
chmod +x "$SRC"/run.sh "$SRC"/开机启动.sh 2>/dev/null

# ---------- 1. 本地运行副本（热键只认这里，不依赖源码盘是否挂载） ----------
say "安装本地运行副本：$DST"
sed -e "s|__SRC__|$SRC|g" -e "s|__REL__|$REL|g" -e "s|__DST__|$DST|g" \
    -e "s|__UUID__|$UUID|g" "$SRC/run.sh" > "$DST/run.sh"

# ---------- 2. 登录自启脚本 ----------
say "生成开机自启脚本"
sed -e "s|__SRC__|$SRC|g" -e "s|__REL__|$REL|g" -e "s|__DST__|$DST|g" \
    -e "s|__UUID__|$UUID|g" "$SRC/开机启动.sh" > "$DST/开机启动.sh"
chmod +x "$DST/run.sh" "$DST/开机启动.sh"

# ---------- 3. 登录自启项 ----------
say "写入登录自启项：$AUTOFILE"
cat > "$AUTOFILE" <<EOF
[Desktop Entry]
Type=Application
Name=翻译工具
Comment=登录时同步翻译工具并注册 Ctrl+Alt+D / Ctrl+Alt+C 热键
Exec=/bin/bash "$DST/开机启动.sh"
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=5
NoDisplay=true
Terminal=false
Hidden=false
EOF

# ---------- 4. 立即执行一次：同步 + 热键 + 自检 ----------
say "立即执行一次开机脚本（不用重启就生效）"
/bin/bash "$DST/开机启动.sh"
echo
say "当前热键配置"
gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings
gsettings get org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom0/ command
gsettings get org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom1/ command

say "完成，日志如下（$DST/开机.log）"
cat "$DST/开机.log"
