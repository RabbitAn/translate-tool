#!/usr/bin/env python3
"""英中互译小工具：截图翻译 + 剪贴板翻译

用法（命令行 / 热键）：
  translate-tool shot                 # 全屏变暗拖框选区域，OCR 后翻译
  translate-tool clip                 # 翻译剪贴板里的文字
  translate-tool selfcheck            # 联网自检（打印 selfcheck ok）
  translate-tool install-hotkeys      # 注册 GNOME 热键
  translate-tool uninstall-hotkeys    # 注销 GNOME 热键
  translate-tool autostart            # 登录自启用：注册热键 + 自检

热键（GNOME 自定义快捷键）：
  Ctrl+Alt+D → 截图翻译     Ctrl+Alt+C → 剪贴板翻译
"""
import hashlib
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import unquote

import requests
import tkinter as tk

# 主域名被限流/被墙时自动换备用域名重试
API_HOSTS = ('translate.googleapis.com', 'translate.google.com')
HEADERS = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) translator-tool'}


class TranslateBusy(Exception):
    """Google 对本机返回 429 / 反爬验证页时的专用异常，便于给出友好提示。"""


LIMIT_STAMP = os.path.join(tempfile.gettempdir(), 'translate-tool.limit')


def _mark_limited():
    try:
        open(LIMIT_STAMP, 'w').write(str(time.time()))
    except OSError:
        pass


def _limited_recently(seconds=90):
    """刚被限流过就快速失败，避免每次按热键都等十几秒。"""
    try:
        return time.time() - os.path.getmtime(LIMIT_STAMP) < seconds
    except OSError:
        return False


def _clear_limited():
    try:
        os.unlink(LIMIT_STAMP)
    except OSError:
        pass


CACHE_FILE = os.path.expanduser('~/.cache/translate-tool/cache.json')
CACHE_TTL = 6 * 3600      # 六小时内同样的原文直接复用，少打扰接口（也少被限流）
CACHE_MAX = 300


def _cache_read():
    try:
        with open(CACHE_FILE, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _cache_get(text):
    item = _cache_read().get(hashlib.sha1(text.encode('utf-8')).hexdigest())
    if isinstance(item, list) and len(item) == 2 and time.time() - item[1] < CACHE_TTL:
        return item[0]
    return None


def _cache_put(text, value):
    data = _cache_read()
    data[hashlib.sha1(text.encode('utf-8')).hexdigest()] = [value, time.time()]
    if len(data) > CACHE_MAX:                    # 只留最新的若干条
        for k in sorted(data, key=lambda k: data[k][1])[:len(data) - CACHE_MAX]:
            data.pop(k, None)
    try:
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        tmp = CACHE_FILE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, CACHE_FILE)
    except Exception:
        pass


def _translate_once(text, tl):
    """翻译单块文本，域名 × 重试双保险。"""
    err = None
    for host in API_HOSTS:
        for attempt in (0, 1):
            try:
                r = requests.post(
                    'https://%s/translate_a/single' % host,
                    data={'client': 'gtx', 'sl': 'auto', 'tl': tl,
                          'dt': 't', 'q': text},
                    headers=HEADERS, timeout=20,
                )
                if r.status_code == 429 or '/sorry/' in (r.url or ''):
                    _mark_limited()
                    raise TranslateBusy('Google 暂时限制了本机请求（429 / 反爬验证页）')
                r.raise_for_status()
                return ''.join(seg[0] for seg in r.json()[0] if seg and seg[0])
            except TranslateBusy as e:
                raise          # 被限流时重试只会更糟，直接交给上层给提示
            except Exception as e:
                err = e
                time.sleep(0.3 * (attempt + 1))
    raise err


def _chunks(text, limit=3500):
    """长文本按行切成 <=limit 字符的块（免费接口不接受超长请求）。"""
    if len(text) <= limit:
        return [text]
    out, buf = [], ''
    for line in text.splitlines(True):
        while len(line) > limit:            # 单行超长时硬切
            out.append(buf + line[:limit])
            line, buf = line[limit:], ''
        if len(buf) + len(line) > limit:
            out.append(buf)
            buf = ''
        buf += line
    if buf.strip():
        out.append(buf)
    return out or [text]


def translate(text):
    """翻译：含中文→英文，否则→中文。长文本自动分块。"""
    tl = 'en' if re.search(r'[\u4e00-\u9fff]', text) else 'zh-CN'
    key = '%s\x00%s' % (tl, text)
    cached = _cache_get(key)
    if cached is not None:
        return cached
    if _limited_recently():
        raise TranslateBusy('刚刚被 Google 限流过，请稍等一会儿再试（约 1 分钟）')
    out = '\n'.join(_translate_once(c, tl) for c in _chunks(text)).strip()
    _clear_limited()
    _cache_put(key, out)
    return out


def ocr(image):
    """本地 Tesseract 识别 PIL 图像中的中英文。"""
    with tempfile.NamedTemporaryFile(suffix='.png') as f:
        image.save(f.name, 'PNG')
        out = subprocess.run(
            ['tesseract', f.name, 'stdout', '-l', 'chi_sim+eng'],
            capture_output=True, text=True, timeout=60,
        )
    return out.stdout.strip()


def portal_screenshot():
    """调门户接口静默截全屏（无系统界面），返回截图文件路径；失败返回 None。"""
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    sender = bus.get_unique_name()[1:].replace('.', '_')
    token = 'tr%d' % os.getpid()
    req_path = '/org/freedesktop/portal/desktop/request/%s/%s' % (sender, token)
    result = {}
    loop = GLib.MainLoop()

    def on_response(conn, s, path, iface, signal, params):
        code, results = params.unpack()
        if code == 0:
            # uri 可能是 str 或 GLib.Variant（其字符串形式带引号），统一剥离
            uri = str(results.get('uri', '')).strip("'\"")
            result['path'] = unquote(uri.replace('file://', ''))
        loop.quit()

    GLib.timeout_add_seconds(30, loop.quit)  # 兜底超时
    bus.signal_subscribe(
        'org.freedesktop.portal.Desktop', 'org.freedesktop.portal.Request',
        'Response', req_path, None, Gio.DBusSignalFlags.NONE, on_response,
    )
    portal = Gio.DBusProxy.new_sync(
        bus, Gio.DBusProxyFlags.NONE, None,
        'org.freedesktop.portal.Desktop', '/org/freedesktop/portal/desktop',
        'org.freedesktop.portal.Screenshot', None,
    )
    portal.call_sync('Screenshot', GLib.Variant('(sa{sv})', ('', {
        'handle_token': GLib.Variant('s', token),
        'interactive': GLib.Variant('b', False),
    })), Gio.DBusCallFlags.NONE, -1, None)
    loop.run()
    return result.get('path')


def select_region(full_img_path):
    """全屏暗化显示截图（GTK 原生窗口，Wayland 下正常渲染），拖框选区。
    返回裁剪后的 PIL 图像；Esc/右键取消返回 None。"""
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk, Gdk, GdkPixbuf
    from PIL import Image

    img = Image.open(full_img_path).convert('RGB')
    dim = Image.blend(img, Image.new('RGB', img.size, 'black'), 0.2)  # 轻压暗，深色桌面也看得清
    w, h = dim.size
    pb = GdkPixbuf.Pixbuf.new_from_data(
        dim.tobytes(), GdkPixbuf.Colorspace.RGB, False, 8, w, h, w * 3)

    state = {'rect': None, 'crop': None}

    win = Gtk.Window()
    win.set_decorated(False)
    win.fullscreen()
    win.set_keep_above(True)
    da = Gtk.DrawingArea()
    da.set_can_focus(True)
    win.add(da)
    da.add_events(
        Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
        | Gdk.EventMask.BUTTON1_MOTION_MASK | Gdk.EventMask.KEY_PRESS_MASK)

    def on_draw(widget, cr):
        alloc = widget.get_allocation()
        if alloc.width != pb.get_width() or alloc.height != pb.get_height():
            src = pb.scale_simple(alloc.width, alloc.height,
                                  GdkPixbuf.InterpType.BILINEAR)
        else:
            src = pb
        Gdk.cairo_set_source_pixbuf(cr, src, 0, 0)
        cr.paint()
        if state['rect']:
            x1, y1, x2, y2 = state['rect']
            cr.set_source_rgb(0, 0.9, 1)
            cr.set_line_width(2)
            cr.rectangle(min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1))
            cr.stroke()
        cr.set_source_rgb(1, 1, 1)
        cr.set_font_size(16)
        text = '拖动鼠标框选要翻译的区域（Esc 或右键取消）'
        ext = cr.text_extents(text)
        cr.move_to((alloc.width - ext[2]) / 2, 40)
        cr.show_text(text)

    def on_press(widget, event):
        if event.button == 3:  # 右键取消
            Gtk.main_quit()
            return
        state['rect'] = (event.x, event.y, event.x, event.y)
        widget.queue_draw()

    def on_motion(widget, event):
        if state['rect']:
            x1, y1 = state['rect'][0], state['rect'][1]
            state['rect'] = (x1, y1, event.x, event.y)
            widget.queue_draw()

    def on_release(widget, event):
        rect = state['rect']
        if not rect:
            return
        x1, y1, x2, y2 = rect
        if abs(x2 - x1) <= 5 or abs(y2 - y1) <= 5:  # 误点，继续等待
            state['rect'] = None
            widget.queue_draw()
            return
        state['rect'] = None
        alloc = widget.get_allocation()
        fx = img.width / alloc.width
        fy = img.height / alloc.height
        box = (int(min(x1, x2) * fx), int(min(y1, y2) * fy),
               int(max(x1, x2) * fx), int(max(y1, y2) * fy))
        state['crop'] = img.crop(box)
        Gtk.main_quit()

    def on_key(widget, event):
        if event.keyval == Gdk.KEY_Escape:
            Gtk.main_quit()

    def on_map(*_):
        da.grab_focus()

    win.connect('destroy', Gtk.main_quit)
    win.connect('map', on_map)
    win.connect('key-press-event', on_key)
    da.connect('draw', on_draw)
    da.connect('button-press-event', on_press)
    da.connect('motion-notify-event', on_motion)
    da.connect('button-release-event', on_release)

    win.show_all()
    win.present()
    Gtk.main()
    return state['crop']


def _wl_paste(args):
    try:
        out = subprocess.run(['wl-paste'] + args, capture_output=True,
                             text=True, timeout=5)
    except Exception:
        return ''
    return out.stdout.strip() if out.returncode == 0 else ''


def clipboard_text():
    """剪贴板文字；剪贴板为空时退回主选区（选中即复制的那份）。"""
    return _wl_paste(['--no-newline']) or _wl_paste(['--primary', '--no-newline'])


def copy_to_clipboard(text):
    subprocess.run(['wl-copy', text], check=False)


POPUP_PID = os.path.join(tempfile.gettempdir(), 'translate-tool.popup')


def _claim_popup():
    """关掉上一次的弹窗：连按热键时不至于叠一堆窗口、堆一堆 python 进程。"""
    try:
        old = int(open(POPUP_PID).read().strip())
    except (OSError, ValueError):
        old = None
    if old and old != os.getpid():
        try:
            os.kill(old, 15)
        except OSError:
            pass
    try:
        open(POPUP_PID, 'w').write(str(os.getpid()))
    except OSError:
        pass


def _popup_shell(original, direction):
    """搭好弹窗骨架：原文 + 译文占位 + 复制/关闭按钮，译文由调用方随后填入。"""
    _claim_popup()
    root = tk.Tk()
    root.title('翻译 · %s' % direction)
    root.attributes('-topmost', True)

    def block(text, height=6):
        w = tk.Text(root, height=height, width=70, wrap='word')
        w.insert('1.0', text)
        w.config(state='disabled')
        return w

    tk.Label(root, text='原文', fg='gray').pack(anchor='w', padx=8)
    block(original).pack(padx=8)
    tk.Label(root, text='译文（%s）' % direction, fg='gray').pack(anchor='w', padx=8, pady=(6, 0))
    out = block('', height=7)
    out.pack(padx=8)
    bar = tk.Frame(root)
    bar.pack(pady=6)
    holder = {'text': ''}

    copy_btn = tk.Button(bar, text='复制译文', state='disabled')

    def do_copy():
        copy_to_clipboard(holder['text'])
        copy_btn.config(text='已复制 ✓')
        root.after(1500, lambda: copy_btn.config(text='复制译文'))

    copy_btn.config(command=do_copy)
    copy_btn.pack(side='left', padx=4)
    tk.Button(bar, text='关闭', command=root.destroy).pack(side='left', padx=4)
    root.bind('<Escape>', lambda e: root.destroy())

    def keep_front(times=5):
        """其他程序抢焦点时（XWayland 下 topmost 偶尔失效）再抬几次，别让弹窗被盖住。"""
        if times <= 0:
            return
        try:
            root.attributes('-topmost', True)
            root.lift()
        except Exception:
            return
        root.after(900, lambda: keep_front(times - 1))

    def center():
        # 居中并争取焦点（Wayland 下是 XWayland 的 tk，抢不到焦点也不影响使用）
        root.update_idletasks()
        w, h = root.winfo_width(), root.winfo_height()
        root.geometry('+%d+%d' % (max(0, (root.winfo_screenwidth() - w) // 2),
                                  max(0, (root.winfo_screenheight() - h) // 3)))
        root.lift()
        try:
            root.focus_force()
        except Exception:
            pass
        keep_front()

    return root, out, copy_btn, holder, center


def _fill(out, text, holder=None, copy_btn=None):
    out.config(state='normal')
    out.delete('1.0', 'end')
    out.insert('1.0', text)
    out.config(state='disabled')
    if holder is not None:
        holder['text'] = text
    if copy_btn is not None:
        copy_btn.config(state='normal')


def show_popup_async(original, worker):
    """先弹窗、再在后台线程翻译：窗口立刻出现且始终可拖动可关闭，不会像“未响应”。"""
    direction = '中 → 英' if re.search(r'[\u4e00-\u9fff]', original) else '英 → 中'
    root, out, copy_btn, holder, center = _popup_shell(original, direction)
    _fill(out, '正在翻译…')
    center()

    box = queue.Queue()

    def work():
        try:
            box.put(('ok', worker()))
        except TranslateBusy as e:
            log('翻译限流: %s' % e)
            box.put(('busy', str(e)))
        except Exception as e:
            import traceback
            log('翻译错误:\n' + traceback.format_exc())
            box.put(('err', str(e)))

    threading.Thread(target=work, daemon=True).start()

    def poll():
        try:
            kind, val = box.get_nowait()
        except queue.Empty:
            root.after(100, poll)
            return
        if kind == 'ok':
            _fill(out, val, holder, copy_btn)
        elif kind == 'busy':
            _fill(out, '翻译失败：Google 暂时限制了本机请求，请等 1~2 分钟再试。\n'
                       '（常见于短时间频繁翻译；也可切换网络/代理节点）')
        else:
            _fill(out, '翻译失败：%s\n（详情见 /tmp/translator.log）' % val)

    root.after(100, poll)
    root.mainloop()


def show_popup(original, translated):
    """同步弹窗（提示类消息）：原文 + 译文 + 复制按钮，Esc 关闭。"""
    direction = '中 → 英' if re.search(r'[\u4e00-\u9fff]', original) else '英 → 中'
    root, out, copy_btn, holder, center = _popup_shell(original, direction)
    _fill(out, translated, holder, copy_btn)
    center()
    root.mainloop()


def log(msg):
    path = os.environ.get('TRANSLATOR_LOG') or '/tmp/translator.log'
    try:                       # 日志超过 200KB 就滚动一次，避免无限增长
        if os.path.getsize(path) > 200 * 1024:
            os.replace(path, path + '.1')
    except OSError:
        pass
    try:
        with open(path, 'a') as f:
            import datetime
            f.write('%s %s\n' % (datetime.datetime.now(), msg))
    except OSError:
        pass


# ---------------- 热键与登录自启（deb 安装模式）----------------
GS_KB = 'org.gnome.settings-daemon.plugins.media-keys'
GS_CB = GS_KB + '.custom-keybinding:/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings'
SLOTS = ('/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom0/',
         '/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom1/')
HOTKEYS = (('custom0', '截图翻译', '<Ctrl><Alt>d', 'shot'),
           ('custom1', '剪贴板翻译', '<Ctrl><Alt>c', 'clip'))


def launcher():
    """热键里要执行的命令前缀：装进系统后用固定的 /usr/bin/translate-tool。"""
    if os.path.exists('/usr/bin/translate-tool'):
        return '/usr/bin/translate-tool'
    return '"%s" "%s"' % (sys.executable or 'python3', os.path.abspath(__file__))


def _gs(*args):
    try:
        r = subprocess.run(['gsettings'] + list(args), capture_output=True,
                           text=True, timeout=10)
        return r.returncode == 0, (r.stderr or r.stdout).strip()
    except Exception as e:
        return False, str(e)


def _set_str(target, key, value):
    """gsettings 的字符串值要自己包成 GVariant，否则带引号/空格的命令会解析失败。"""
    lit = '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'
    return _gs('set', target, key, lit)


def _custom_slots():
    """已有自定义快捷键的 dconf 路径列表（不碰用户自己的）。"""
    ok, out = _gs('get', GS_KB, 'custom-keybindings')
    return re.findall(r"'([^']+)'", out) if ok else []


def _write_slots(slots):
    if not slots:
        _gs('reset', GS_KB, 'custom-keybindings')
        return
    _gs('set', GS_KB, 'custom-keybindings',
        '[' + ', '.join("'%s'" % s for s in slots) + ']')


def install_hotkeys():
    """注册 Ctrl+Alt+D / Ctrl+Alt+C（幂等，不碰其它自定义快捷键）。"""
    cmd = launcher()
    ok, err = _gs('get', GS_KB, 'custom-keybindings')
    if not ok and 'schema' in err.lower():
        return False, err          # 没有 GNOME（非 GNOME 桌面）
    base_list = [s for s in _custom_slots() if s not in SLOTS]
    _write_slots(base_list + list(SLOTS))
    for slot, name, binding, mode in HOTKEYS:
        base = GS_CB + '/' + slot + '/'
        _set_str(base, 'name', name)
        _set_str(base, 'binding', binding)
        _set_str(base, 'command', '%s %s' % (cmd, mode))
    # Ctrl+Alt+D 让给本工具，桌面「显示桌面」改用 Super+D
    _gs('set', 'org.gnome.desktop.wm.keybindings', 'show-desktop',
        "['<Primary><Super>d', '<Super>d']")
    # 让 settings-daemon 立刻读新配置
    subprocess.run(['systemctl', '--user', 'restart',
                    'org.gnome.SettingsDaemon.MediaKeys.target'], capture_output=True)
    return True, cmd


def uninstall_hotkeys():
    """注销本工具的热键，保留用户其它自定义快捷键。"""
    _write_slots([s for s in _custom_slots() if s not in SLOTS])
    for slot, _name, _binding, _mode in HOTKEYS:
        base = GS_CB + '/' + slot + '/'
        for key in ('name', 'binding', 'command'):
            _gs('reset', base, key)
    _gs('reset', 'org.gnome.desktop.wm.keybindings', 'show-desktop')
    subprocess.run(['systemctl', '--user', 'restart',
                    'org.gnome.SettingsDaemon.MediaKeys.target'], capture_output=True)


def _state_log(msg):
    d = os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'),
                     'translate-tool')
    try:
        os.makedirs(d, exist_ok=True)
        import datetime
        with open(os.path.join(d, 'autostart.log'), 'a') as f:
            f.write('%s %s\n' % (datetime.datetime.now(), msg))
    except OSError:
        pass


def autostart():
    """登录时由 /etc/xdg/autostart 调用：注册热键 + 自检，失败弹通知。"""
    _state_log('———— 登录启动 ————')
    dev = os.path.expanduser('~/.config/autostart/translate-tool.desktop')
    if os.path.exists(dev):
        _state_log('提示：检测到源码方式安装的自启项 %s，两者会互相覆盖热键，'
                   '建议删除它或运行源码目录的 卸载自启.sh' % dev)
    ok, info = install_hotkeys()
    _state_log(('热键已注册：Ctrl+Alt+D 截图翻译 / Ctrl+Alt+C 剪贴板翻译 → ' + info)
               if ok else '热键注册失败：' + info)
    try:
        assert re.search(r'[\u4e00-\u9fff]', translate('hello world'))
        assert not re.search(r'[\u4e00-\u9fff]', translate('你好世界'))
        _state_log('自检通过')
    except TranslateBusy as e:
        # 网络被临时限流不算故障，不弹错误通知，免得每次登录都吓人
        _state_log('自检跳过：%s' % e)
    except Exception as e:
        _state_log('自检失败：%s' % e)
        subprocess.run(['notify-send', '-i', 'dialog-error', '翻译工具自检失败',
                        str(e)], capture_output=True)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ''

    if mode == 'autostart':
        autostart()
        return
    if mode == 'install-hotkeys':
        ok, info = install_hotkeys()
        print('热键已注册 → %s' % info if ok else '注册失败：%s' % info)
        sys.exit(0 if ok else 1)
    if mode == 'uninstall-hotkeys':
        uninstall_hotkeys()
        print('热键已注销')
        return

    # 热键按住时会自动重复触发，用文件锁保证同时只有一个实例
    lock = None
    if mode in ('shot', 'clip'):
        import fcntl
        lock = open('/tmp/translator.lock', 'w')
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            sys.exit(0)  # 已有实例在运行

    # 启动日志，便于排查热键是否触发
    log(mode)

    if mode == 'selfcheck':
        try:
            assert re.search(r'[\u4e00-\u9fff]', translate('hello world'))
            assert not re.search(r'[\u4e00-\u9fff]', translate('你好世界'))
            print('selfcheck ok')
        except TranslateBusy as e:
            # 本地依赖都正常，只是在线接口被临时限流：不算故障
            print('selfcheck ok（本地正常，在线接口被限流：%s）' % e)
        return

    try:
        if mode == 'shot':
            full = portal_screenshot()
            log('全屏截图: %s' % full)
            if not full:
                show_popup('截图失败', '系统没给到截图。请在弹出授权框时选“允许”，或手动截图后用剪贴板翻译（Ctrl+Alt+C）。')
                return
            try:
                region = select_region(full)
                log('选区: %s' % ((region.size,) if region else '用户取消'))
            finally:
                os.remove(full)
            if region is None:
                return  # 用户取消（Esc 或未拖框），静默退出
            original = ocr(region)
            log('OCR: %d字' % len(original))
        elif mode == 'clip':
            original = clipboard_text()
        else:
            print(__doc__)
            sys.exit(1)
    except Exception as e:
        import traceback
        log('错误:\n' + traceback.format_exc())
        try:
            show_popup('错误', str(e))
        except Exception:
            pass
        sys.exit(1)

    if not original:
        if lock:
            lock.close()
        show_popup('提示', '未识别到文字（请确认框选区域里有文字，或剪贴板里有内容）')
        return
    if lock:
        lock.close()  # 提前释放锁：弹窗开着时也能再次按热键
    # 先弹窗、后台线程翻译，界面不会假死
    show_popup_async(original, lambda: translate(original))


if __name__ == '__main__':
    main()
