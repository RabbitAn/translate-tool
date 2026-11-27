#!/bin/bash
# 登录自启脚本（安装时生成到 ~/.local/share/翻译工具/开机启动.sh）
# 流程：等盘挂载（必要时自动挂载）→ 同步源码到本地副本 → 校准热键 → 自检
SRC="__SRC__"
REL="__REL__"
UUID="__UUID__"
DST="__DST__"
LOG="$DST/开机.log"

case "$DST" in
    *__*)
        echo "请先在本目录运行 ./注册热键.sh 完成安装" >&2
        exit 1 ;;
esac

log() { printf '%s %s\n' "$(date '+%F %T')" "$*" >> "$LOG"; }

resolve() {
    [ -f "$SRC/translator.py" ] && return 0
    case "$UUID" in ""|*__*) return 1 ;; esac   # 不知道盘 UUID 时只能按原路径找
    local mp
    mp=$(lsblk -no MOUNTPOINTS "/dev/disk/by-uuid/$UUID" 2>/dev/null | awk 'NF{print $1; exit}')
    [ -n "$mp" ] && [ -f "$mp/$REL/translator.py" ] && { SRC="$mp/$REL"; return 0; }
    return 1
}

mkdir -p "$DST"
log "———— 登录启动 ————"

# 1) 等 NTFS 盘挂载，最多 25 秒
for _ in $(seq 25); do resolve && break; sleep 1; done

# 2) 还没挂上就主动挂载（Ubuntu 允许 sudo 组活动用户免密挂载本机内部盘）
if ! resolve; then
    log "源码目录不可用，尝试 udisksctl 挂载 /dev/disk/by-uuid/$UUID"
    udisksctl mount -b "/dev/disk/by-uuid/$UUID" >>"$LOG" 2>&1 \
        || log "自动挂载失败，改用上次同步的本地副本"
    for _ in $(seq 10); do resolve && break; sleep 1; done
fi

# 3) 同步源码到本地副本
if resolve; then
    cp -f "$SRC/translator.py" "$DST/translator.py" && log "已同步最新源码：$SRC"
else
    log "使用上次同步的本地副本（源码目录不可用）"
fi
chmod +x "$DST"/*.sh 2>/dev/null

# 4) 校准热键：永远指向本地副本，与源码盘路径无关
KB=org.gnome.settings-daemon.plugins.media-keys
CB="$KB.custom-keybinding:/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings"
gsettings set $KB custom-keybindings "['/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom0/', '/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom1/']" 2>>"$LOG"
gsettings set $CB/custom0/ name '截图翻译' 2>>"$LOG"
gsettings set $CB/custom0/ binding '<Ctrl><Alt>d' 2>>"$LOG"
gsettings set $CB/custom0/ command "$DST/run.sh shot" 2>>"$LOG"
gsettings set $CB/custom1/ name '剪贴板翻译' 2>>"$LOG"
gsettings set $CB/custom1/ binding '<Ctrl><Alt>c' 2>>"$LOG"
gsettings set $CB/custom1/ command "$DST/run.sh clip" 2>>"$LOG"
# Ctrl+Alt+D 已被本工具占用，桌面「显示桌面」改用 Super+D
gsettings set org.gnome.desktop.wm.keybindings show-desktop "['<Primary><Super>d', '<Super>d']" 2>>"$LOG"
log "热键已校准：Ctrl+Alt+D / Ctrl+Alt+C → $DST/run.sh"

# 5) 自检（干净环境运行，确认不依赖终端里的变量）
if out=$(env -i HOME="$HOME" /usr/bin/python3 "$DST/translator.py" selfcheck 2>&1); then
    log "自检通过：$out"
else
    log "自检失败：$out"
    notify-send -i dialog-error '翻译工具自检失败' "$out" 2>/dev/null || true
fi
