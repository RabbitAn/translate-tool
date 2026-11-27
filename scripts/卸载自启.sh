#!/bin/bash
# 撤销开机自启 + 热键（保留本地副本，想彻底清掉再手动删 ~/.local/share/翻译工具）
set -u
DST="$HOME/.local/share/翻译工具"
AUTO="$HOME/.config/autostart/translate-tool.desktop"

rm -f "$AUTO"

KB=org.gnome.settings-daemon.plugins.media-keys
CB="$KB.custom-keybinding:/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings"
gsettings reset $CB/custom0/ name
gsettings reset $CB/custom0/ binding
gsettings reset $CB/custom0/ command
gsettings reset $CB/custom1/ name
gsettings reset $CB/custom1/ binding
gsettings reset $CB/custom1/ command
# 只摘掉 custom0/custom1 两项，保留你自己其它自定义热键
cur=$(gsettings get $KB custom-keybindings)
keep=$(python3 -c "
import sys, ast
items = ast.literal_eval(sys.argv[1])
keep = [p for p in items if not p.rstrip('/').endswith(('custom0', 'custom1'))]
print(repr(keep).replace(\"'\", '\"'))
" "$cur")
gsettings set $KB custom-keybindings "$keep"
gsettings reset org.gnome.desktop.wm.keybindings show-desktop

echo "已移除登录自启和两个热键。"
echo "本地副本仍在：$DST（需要彻底删除时：rm -rf \"$DST\"）"
