#!/bin/bash
# 热键入口（安装时生成到 ~/.local/share/翻译工具/run.sh）
# 有源码就先同步最新版本，再从本地副本运行，因此源码盘没挂载也照常可用。
SRC="__SRC__"        # 源码目录（安装时填入）
REL="__REL__"        # 源码目录相对盘根的路径，用于挂载点变化时找回
UUID="__UUID__"     # 源码所在分区的 UUID（安装时填入）
DST="__DST__"        # 本地运行副本目录

# 还没安装（占位符未替换）时给个明确提示
case "$DST" in
    *__*)
        echo "请先在本目录运行 ./注册热键.sh 完成安装" >&2
        exit 1 ;;
esac

# 源码目录可能挂在别处：按 UUID 查当前挂载点重新拼路径
resolve() {
    [ -f "$SRC/translator.py" ] && return 0
    case "$UUID" in ""|*__*) return 1 ;; esac   # 不知道 UUID 时只能按原路径找
    local mp
    mp=$(lsblk -no MOUNTPOINTS "/dev/disk/by-uuid/$UUID" 2>/dev/null | awk 'NF{print $1; exit}')
    [ -n "$mp" ] && [ -f "$mp/$REL/translator.py" ] && { SRC="$mp/$REL"; return 0; }
    return 1
}

resolve && cp -f "$SRC/translator.py" "$DST/translator.py" 2>/dev/null
exec /usr/bin/python3 "$DST/translator.py" "$@"
