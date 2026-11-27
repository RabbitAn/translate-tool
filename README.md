# translate-tool · 中英截图翻译小工具

Linux（GNOME / Wayland 优先）上的**中 ⇄ 英**互译小工具：截图框选即译、剪贴板即译，登录自动就绪，两个热键搞定。

> 只做中英互译，不做多语种，所以又快又轻：一个 Python 文件 + 本地 OCR。
> A tiny Chinese ⇄ English translator for Linux: screenshot OCR translation and clipboard translation, with GNOME hotkeys registered automatically at login.

## 功能

| 热键 | 功能 |
|---|---|
| `Ctrl+Alt+D` | **截图翻译**：屏幕轻暗 → 拖框选中文字 → 松手 → 弹窗显示原文与译文 |
| `Ctrl+Alt+C` | **剪贴板翻译**：翻译剪贴板文字（剪贴板为空时取当前选中内容） |

- 翻译方向自动判断：原文有中文就译成英文，否则译成中文
- OCR 全部本地完成（tesseract `chi_sim+eng`），**图片不外传**
- 长文本自动分块（几千字无压力）；接口被限流时自动换备用域名重试
- 弹窗支持一键「复制译文」，`Esc` 关闭；按钮/日志都有明确提示，不会静默失败
- 登录后自动注册热键并自检，失败弹系统通知

截图走 xdg-desktop-portal（首次会弹一次“允许共享屏幕”，记住即可），选区界面用 GTK，结果弹窗用 Tk，Wayland 下无需 X11 特权。

## 安装

### 方式一：deb 包（推荐）

```bash
sudo apt install ./translate-tool_1.0.3_all.deb
# 立刻生效（否则下次登录自动生效）：
translate-tool install-hotkeys
```

卸载：`sudo apt remove translate-tool`（会在卸载前自动注销热键）。

### 方式二：直接跑源码

```bash
sudo apt install tesseract-ocr tesseract-ocr-chi-sim tesseract-ocr-eng tesseract-ocr-osd \
                 wl-clipboard python3-gi python3-gi-cairo python3-tk python3-requests python3-pil
python3 translator.py shot          # 截图翻译
python3 translator.py clip          # 剪贴板翻译
python3 translator.py install-hotkeys   # 注册 Ctrl+Alt+D / Ctrl+Alt+C
python3 translator.py selfcheck     # 联网自检
```

### 方式三：源码目录 + 本地副本（适合放在移动盘/NTFS 上）

`scripts/` 里有一套「热键只指向本地副本、源码放哪都能跑」的安装器：把源码放在可能不常挂载的盘上时，热键不会因为盘没挂载而失效。

```bash
cd <本目录>/scripts
./注册热键.sh      # 生成本地副本 + 登录自启 + 校准热键，立即生效
./卸载自启.sh      # 撤销
```

## 命令行

```
translate-tool shot                 # 截图翻译
translate-tool clip                 # 剪贴板翻译
translate-tool selfcheck            # 自检（成功打印 selfcheck ok）
translate-tool install-hotkeys      # 注册热键（幂等，不覆盖其它自定义快捷键）
translate-tool uninstall-hotkeys    # 注销热键
translate-tool autostart            # 登录自启入口（/etc/xdg/autostart 调用）
```

日志：

- 运行日志 `/tmp/translator.log`（超 200KB 自动滚动）
- 自启日志 `~/.cache/translate-tool/autostart.log`

排查思路：热键按了没反应 → 看 `~/.cache/translate-tool/autostart.log` 里的“自检失败”一行；卡在遮罩界面 → `pkill -f translator.py`。

## 打包

```bash
./build-deb.sh          # 产物 dist/translate-tool_1.0.3_all.deb
./build-deb.sh 1.1.0    # 指定版本号
make check              # 语法检查
```

只依赖 `dpkg-deb`（不需要 debhelper）。

## 目录结构

```
translator.py              主程序（截图/OCR/翻译/弹窗/热键管理，单文件）
packaging/                 deb 打包素材（control、启动器、desktop、图标、维护脚本）
scripts/                   源码目录方式安装器（本地副本 + 登录自启）
build-deb.sh  Makefile     打包入口
```

## 已知限制

- 仅支持 GNOME 系（热键通过 `gsettings org.gnome.settings-daemon.plugins.media-keys` 注册；KDE 等其它桌面可用 `--shot/--clip` 自行绑键）
- 翻译走 Google 翻译公开接口，需联网；接口变动可能需要更新
- OCR 精度取决于截图清晰度；小字号建议放大后再截图

## 许可

MIT，见 [LICENSE](LICENSE)。
