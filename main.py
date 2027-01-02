#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
无名者 · 桌宠（Ms. Stranger Desktop Pet）v2.1.0
================================================
《重返未来：1999》角色「无名者（Ms. Stranger）」同人桌宠，基于 PySide6。

核心功能（主体逻辑都在 DesktopPet 一个类里）：
  · 透明无边框、始终置顶的桌面窗口，稳稳站在任务栏上沿
  · 精灵帧动画：待机呼吸 / 自动眨眼 / 左右行走 / 坐着打瞌睡(Zzz) / 受惊 / 开心 / 被拎起
  · 状态机 AI：待机一阵后会自己散步、偶尔开心一下、长时间没人理就犯困睡觉、偶尔自言自语
  · 完整鼠标交互：单击戳一戳（连戳会把她戳晕）、双击摸摸头、按住拖拽、松手后受重力落地并弹跳
  · 拖拽 / 抛掷手感：身体随速度倾斜、落地挤压回弹、扬起灰尘粒子
  · 待机时身体会转向鼠标；鼠标很久不动后再次移动，她会和你打招呼
  · 专注计时（番茄钟）：桌面倒计时浮窗，专注结束自动衔接休息
  · 定时提醒 / 整点报时：到点气泡 + 系统通知，支持添加和管理多条每日提醒
  · 对话气泡：按角色口吻随机说话，会按早/中/晚/深夜切换问候与闲聊，自动避开屏幕边缘
  · 检查更新 / 一键自动更新：从 GitHub Releases 获取新版，自动下载、校验、原地替换并重启
  · 右键菜单：说句话 / 摸头 / 哄睡与叫醒 / 专注计时 / 提醒 / 自由走动 / 自言自语 / 鼠标穿透 /
              大小 / 置顶 / 全屏自动避让 / 回到屏幕底部 / 开机自启 / 检查更新 / 关于 / 退出
  · 系统托盘常驻（穿透模式下从托盘关闭）、滚轮无级缩放、多屏位置与偏好自动记忆（QSettings）

运行方式：
    pip install -r requirements.txt
    python main.py
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSettings, Qt, QThread, QTime, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QActionGroup,
    QColor,
    QCursor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QTransform,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSystemTrayIcon,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

# ---------------------------------------------------------------------------
# 常量配置：想微调桌宠的手感，改这里就够了
# ---------------------------------------------------------------------------
VERSION = "2.1.0"

# 自动更新：读取 GitHub 仓库最新的 Release（tag 形如 v2.2.0，附件里放新版 exe）
GITHUB_REPO = "xiaohuang1230/desktop_pet"
UPDATE_LATEST_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
UPDATE_RELEASE_PAGE = f"https://github.com/{GITHUB_REPO}/releases/latest"
UPDATE_CHECK_INTERVAL = 20 * 3600      # 自动检查更新的最短间隔（秒）
UPDATE_HTTP_TIMEOUT = 15               # 网络请求超时（秒）
UPDATE_AUTO_DELAY = 4.5                # 启动后多久开始静默检查更新（秒）
UPDATER_FLAG = "--apply-update"        # 以“更新器”身份启动时带的参数

# 更新完成后的开场白
UPDATE_DONE_LINES = [
    "更新好了，现在是 v{ver} 啦。谢谢你没有把我删掉重装。",
    "已经换成 v{ver} 的新衣服了。嗯，合身。",
    "v{ver} 更新完成。你之前留下的习惯，我都还记得哦。",
]

BASE_DIR = Path(__file__).resolve().parent
ASSET_DIR = BASE_DIR / "assets"

FPS = 30                       # 主循环帧率（每秒 tick 次数）
TICK_MS = 1000 // FPS          # 每次 tick 的间隔（毫秒）

BASE_PIXEL_SCALE = 0.44        # 素材原始高度 580px，乘以它得到 100% 时的屏幕高度(≈255px)
MIN_SCALE, MAX_SCALE = 0.5, 2.0  # 滚轮缩放的上下限
SCALE_PRESET = [("小", 0.8), ("中", 1.0), ("大", 1.25), ("特大", 1.5)]  # 右键菜单里的档位

GRAVITY = 2600.0               # 重力加速度（像素/秒²），让松手之后的落地有重量感
WALK_SPEED = 68.0              # 行走速度（100% 缩放时的像素/秒），会随缩放同比例放大
SLEEP_AFTER = 45.0             # 多久没人互动就犯困（秒）
BLINK_TIME = 0.13              # 每次眨眼的时长（秒）

# 连戳彩蛋
POKE_COMBO_WINDOW = 2.8        # 连续戳的统计窗口（秒）
POKE_COMBO_COUNT = 4           # 窗口内戳满几次会被戳晕
DIZZY_TIME = 2.2               # 晕眩持续时间（秒）

# 落地手感
SQUASH_TIME = 0.24             # 落地挤压回弹的时长（秒）

# 陪伴细节
IDLE_CHAT_MIN, IDLE_CHAT_MAX = 42.0, 88.0   # 待机时自言自语的时间间隔范围（秒）
AWAY_AFTER = 180.0             # 鼠标静止多久算“人离开了”（秒）
CLICK_THROUGH_OPACITY = 0.72   # 鼠标穿透模式下的不透明度，提醒“现在点不到她”

# 专注计时（番茄钟）
FOCUS_LABEL = {"focus": "专注", "break": "休息"}
FOCUS_PRESETS = [("开始专注（25 分钟）", "focus", 25), ("开始短休（5 分钟）", "break", 5)]
BREAK_MINUTES = 5              # 专注结束后自动进入的休息时长（分钟）
CUSTOM_FOCUS_DEFAULT = 20      # 自定义专注时长的默认值（分钟）
CUSTOM_FOCUS_MIN, CUSTOM_FOCUS_MAX = 1, 180

# 提醒
REMINDER_DEFAULT_TEXT = "该起来活动一下啦，喝口水、看看远处吧。"
HOUR_CHIME_HOURS = range(8, 24)   # 整点报时只在 8:00 ~ 23:00 生效

AUTOSTART_NAME = "MsStrangerDesktopPet"   # 开机自启在注册表 Run 里的值名

# 精灵帧的名字要和 assets/ 下的 PNG 文件名一一对应
SPRITE_NAMES = (
    "idle_0", "idle_1", "walk_0", "walk_1",
    "sleep", "surprised", "dragged", "happy",
)

# ---------------------------------------------------------------------------
# 台词库：按角色「无名者」的口吻撰写（礼貌、神秘、带一点自嘲的淑女感）
# ---------------------------------------------------------------------------
GREETING_LINES = [
    "这不是我们第一次见面了。请容我重新自我介绍——无名者，很荣幸能成为你桌面上的一员。",
]

# 按时间段切换的问候语（启动时随机抽取）
TIME_GREETINGS = {
    "morning": [
        "早上好。新的一天，也请多指教了。",
        "早安。今天也让我陪着你吧。",
    ],
    "noon": [
        "中午好。记得好好吃饭，别又对着屏幕随便对付过去。",
        "午安。忙了一上午，稍微歇口气吧。",
    ],
    "afternoon": [
        "下午好。要不要先伸个懒腰，再继续？",
        "午后最容易犯困……我陪你一起撑住。",
    ],
    "evening": [
        "晚上好。今天辛苦啦，剩下的交给明天也不迟。",
        "晚上好。忙完手头的事，就早点休息吧。",
    ],
    "late_night": [
        "这么晚还没睡？……那我陪你一会儿，但别熬太久哦。",
        "夜深了。屏幕的光再亮，也比不上好好睡一觉呢。",
    ],
}

TALK_LINES = [
    "这不是我们第一次见面了，但请容我重新自我介绍——无名者，很幸运能成为你箱子里的一员。",
    "名字只是别人唤你的方式；至于你究竟是谁，要由你自己来写。",
    "嘘——别急着找我。等你想起什么的时候，我自然会出现。",
    "淑女的假面戴久了，偶尔也会忘记哪一张才是自己的脸。",
    "你看这些飞蛾……每一只，都是一段不愿被忘记的记忆。",
    "主格、宾格、所有格……在一句话里，每个人都有自己的位置。而我啊，刚好擅长所有的位置。",
    "无名，并不意味着不存在。恰恰相反——我可以是任何人。",
    "喝口茶、歇一会儿吧。盯着屏幕太久，记忆可是会化蝶飞走的。",
    "待机的时候也要挺直腰背哦，气质这种东西，是藏不住的。",
]

# 按时间段的随口闲聊（待机自言自语时有概率抽到）
TIME_TALK_LINES = {
    "morning": [
        "早上的空气最适合发呆了……你不这么觉得吗？",
        "新的一天，先喝口水再开始吧。",
    ],
    "noon": [
        "午饭吃了吗？淑女可是很在意按时吃饭的。",
        "中午晒晒太阳，心情会变好哦。",
    ],
    "afternoon": [
        "下午三点左右最容易犯困——要一起打个盹吗？",
        "眼睛累了就看看窗外吧，我替你看着桌面。",
    ],
    "evening": [
        "天色暗下来了，今天的你也辛苦了。",
        "晚上适合慢下来，听首歌也好。",
    ],
    "late_night": [
        "已经很晚了……再忙也要记得睡觉哦。",
        "熬夜可是淑女的大敌。……好吧，我陪你把这最后一点做完。",
        "这个时间还亮着屏幕，是在等谁吗？",
    ],
}

POKE_LINES = [
    "呀……！淑女可是不经吓的。",
    "这样突然碰一位女士，可不怎么绅士哦。",
    "嗯？找我有事吗，还是只是手闲？",
    "再戳的话……我可要念咒语了。",
    "唔……被你看穿了？",
    "这位先生／小姐，请注意你的手指。",
]

DIZZY_LINES = [
    "呜……眼、眼冒金星了……别再戳啦。",
    "转、转晕了……帽子要掉了啦……",
    "这位客人，再戳下去我可要记仇了哦……",
]

HAPPY_LINES = [
    "唔……这样被摸头，倒也不算讨厌。",
    "嗯，好乖好乖……啊不对，这句话应该我来说才对。",
    "感觉被记住了一点点呢，真好。",
    "谢谢。今天的心情，好像变成了亮晶晶的颜色。",
    "再多待一会儿也没关系哦。",
]

DRAG_LINES = [
    "呜哇——！放、放我下来！",
    "淑、淑女的裙摆要乱了啦！",
    "唔……这样拎着一位女士，可失礼了哦。",
    "好高……快放我下来，我恐高！",
]

LAND_LINES = [
    "呼……总算是落地了。下次轻一点哦。",
    "稳稳落地，淑女的风度还在。",
    "差点就摔成一地蝴蝶了……",
]

# 离开一段时间后，鼠标再次动起来的“欢迎回来”
BACK_LINES = [
    "你回来啦。刚才没人在，我还以为被忘记了呢。",
    "欢迎回来。我可一直在这儿守着呢。",
    "回来了？那……继续陪你吧。",
]

SLEEPY_LINE = "呼啊……有点困了，稍微眯一会儿……"
WAKE_LINES = [
    "唔……我睡着了吗？刚刚梦到好多蝴蝶……",
    "嗯…？我才没有打瞌睡，只是在闭目养神。",
]
WAKE_UP_LINE = "唔…睡了个好觉。"

# 专注计时
FOCUS_START_LINES = [
    "好，我替你看着时间。接下来就专心做你的事吧。",
    "计时开始。这段时间，桌面交给我来守着。",
]
BREAK_START_LINES = [
    "时间到——辛苦了，休息一下眼睛吧。",
    "专注结束。起来活动两步，喝口水吧。",
]
BREAK_DONE_LINES = [
    "休息结束啦，状态回满了吗？",
    "好了，休息时间到。我们继续吧。",
]
FOCUS_STOP_LINES = [
    "好，那就不计时了。按你的节奏来。",
]

HOUR_CHIME_TAILS = [
    "起来走两步，看看远处吧。",
    "喝口水，别让淑女担心你。",
    "时间过得真快呢。",
    "活动一下肩颈吧。",
]

# 右键菜单的统一样式（浅色圆角卡片 + 深蓝高亮）
MENU_QSS = """
QMenu {
    background-color: #ffffff;
    border: 1px solid #2a3d66;
    border-radius: 8px;
    padding: 6px 4px;
}
QMenu::item {
    padding: 6px 28px 6px 14px;
    border-radius: 6px;
    color: #1f2d4d;
}
QMenu::item:selected { background-color: #e6edfb; }
QMenu::item:disabled { color: #9aa5bb; }
QMenu::separator { height: 1px; background: #d9e1f2; margin: 5px 10px; }
QMenu::indicator { width: 14px; height: 14px; }
"""

# 卡片式对话框（关于 / 提醒 / 自定义时长）的统一样式
CARD_QSS = """
QFrame#petCard {
    background-color: #ffffff;
    border: 1px solid #2a3d66;
    border-radius: 12px;
}
QLabel { color: #1f2d4d; background: transparent; }
QLabel#cardQuote { color: #4a5b80; }
QLabel#cardMuted { color: #8a97b0; }
QTimeEdit, QLineEdit, QSpinBox, QListWidget {
    background-color: #f6f8fd;
    border: 1px solid #c9d6f2;
    border-radius: 6px;
    padding: 5px 8px;
    color: #1f2d4d;
    selection-background-color: #cddcf8;
    selection-color: #1f2d4d;
}
QListWidget { padding: 2px; outline: 0; }
QListWidget::item { padding: 5px 4px; border-radius: 4px; }
QListWidget::item:selected { background-color: #e6edfb; color: #1f2d4d; }
QPushButton {
    background-color: #2a3d66;
    color: #ffffff;
    border: none;
    border-radius: 6px;
    padding: 7px 18px;
}
QPushButton:hover { background-color: #3a528a; }
QPushButton:pressed { background-color: #22314f; }
QPushButton:disabled { background-color: #c3cde0; }
QPushButton#ghostBtn {
    background-color: #eef2fb;
    color: #2a3d66;
}
QPushButton#ghostBtn:hover { background-color: #e0e8f8; }
QPushButton#ghostBtn:disabled { background-color: #f4f6fb; color: #aab4c8; }
QProgressBar {
    background-color: #e8eefb;
    border: none;
    border-radius: 5px;
    min-height: 10px;
    max-height: 10px;
}
QProgressBar::chunk {
    background-color: #2a3d66;
    border-radius: 5px;
}
"""


def ui_font(px: int, bold: bool = False) -> QFont:
    """返回一个在各平台都能显示中文的字体（按优先级回退）。"""
    f = QFont()
    f.setFamilies([
        "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC",
        "Hiragino Sans GB", "Noto Sans CJK SC", "Source Han Sans SC",
        "WenQuanYi Micro Hei",
    ])
    f.setPixelSize(max(8, int(px)))
    f.setBold(bold)
    return f


def _star_path(cx: float, cy: float, r_out: float, r_in: float, rot: float = 0.0) -> QPainterPath:
    """生成一个五角星路径（用于晕眩时绕头转的小星星）。"""
    path = QPainterPath()
    for i in range(10):
        ang = rot + i * math.pi / 5.0 - math.pi / 2.0
        r = r_out if i % 2 == 0 else r_in
        pt = QPointF(cx + r * math.cos(ang), cy + r * math.sin(ang))
        if i == 0:
            path.moveTo(pt)
        else:
            path.lineTo(pt)
    path.closeSubpath()
    return path


def _autostart_command() -> str:
    """开机自启命令：打包成 exe 后直接指向 exe；源码运行时用 pythonw 启动 main.py。"""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    interpreter = pyw if pyw.exists() else exe
    return f'"{interpreter}" "{Path(__file__).resolve()}"'


def windows_autostart_enabled() -> bool:
    """读取当前是否已设置开机自启（仅 Windows）。"""
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
            value, _ = winreg.QueryValueEx(key, AUTOSTART_NAME)
            return bool(value)
    except OSError:
        return False


def set_windows_autostart(enabled: bool) -> bool:
    """写入 / 删除开机自启注册表项（仅 Windows），返回是否成功。"""
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            if enabled:
                winreg.SetValueEx(key, AUTOSTART_NAME, 0, winreg.REG_SZ, _autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, AUTOSTART_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


# ---------------------------------------------------------------------------
# 自动更新：版本比较 / 读取 GitHub Release / 下载校验 / 替换自身并重启
# ---------------------------------------------------------------------------
class UpdateError(Exception):
    """更新过程中可以直接展示给用户的错误。"""


@dataclass
class UpdateInfo:
    """从 Release 解析出的一个可更新版本。"""
    version: str                 # 规范化后的版本号，如 "2.2.0"
    tag: str                     # Release 的 tag，如 "v2.2.0"
    notes: str                   # 更新说明（Markdown / 纯文本）
    html_url: str                # 发布页地址
    asset_name: str              # 附件文件名
    download_url: str            # 附件下载地址（没有则为空）
    size: int                    # 附件字节数（未知为 0）
    sha256: str                  # 附件 SHA-256（Release 没提供则为空）


def _update_log(text: str) -> None:
    """调试用：仅在设置了环境变量 MSPET_UPDATE_LOG 时写一行日志，平时完全静默。"""
    path = os.environ.get("MSPET_UPDATE_LOG", "").strip()
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except OSError:
        pass


def app_data_dir() -> Path:
    """程序的本地缓存目录（更新临时文件、更新结果标记都放在这里）。"""
    override = os.environ.get("MSPET_DATA_DIR", "").strip()
    if override:
        base = Path(override)
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "MsStrangerPet"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches" / "MsStrangerPet"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache")) / "MsStrangerPet"
    try:
        base.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return base


def _update_api_url() -> str:
    """更新检查地址；MSPET_UPDATE_API 可在测试或使用镜像时覆盖。"""
    return os.environ.get("MSPET_UPDATE_API", "").strip() or UPDATE_LATEST_API


def _version_key(ver: str) -> tuple[int, ...]:
    """把 "v2.1.0" / "2.1" / "2.2.0-beta.1" 解析成可比较的数字元组。"""
    s = str(ver or "").strip()
    if s[:1] in ("v", "V"):
        s = s[1:]
    parts: list[int] = []
    for chunk in re.split(r"[.\-_+]", s):
        m = re.match(r"\d+", chunk)
        if not m:
            break
        parts.append(int(m.group()))
    return tuple(parts)


def version_is_newer(remote: str, local: str) -> bool:
    """remote 是否比 local 新（按数字段比较，缺的段补 0）。"""
    a = list(_version_key(remote))
    b = list(_version_key(local))
    n = max(len(a), len(b))
    a += [0] * (n - len(a))
    b += [0] * (n - len(b))
    return tuple(a) > tuple(b)


def parse_latest_release(data: dict) -> UpdateInfo:
    """从 GitHub Releases API 的 JSON 里取出最新版本信息与 exe 附件。"""
    if not isinstance(data, dict):
        raise UpdateError("更新服务器返回的数据格式不对")
    tag = str(data.get("tag_name") or "").strip()
    key = _version_key(tag)
    if not tag or not key:
        raise UpdateError("发布页里没有可识别的版本号")
    version = ".".join(str(n) for n in key)
    notes = str(data.get("body") or "").strip()

    exe_asset: dict | None = None
    assets = [a for a in (data.get("assets") or []) if isinstance(a, dict)]
    # 优先挑名字里带“无名者 / desktop / pet”的 exe，否则退回第一个 exe 附件
    for a in assets:
        name = str(a.get("name") or "")
        low = name.lower()
        if low.endswith(".exe") and ("无名者" in name or "desktop" in low or "pet" in low):
            exe_asset = a
            break
    if exe_asset is None:
        for a in assets:
            if str(a.get("name") or "").lower().endswith(".exe"):
                exe_asset = a
                break

    asset_name = download_url = sha256 = ""
    size = 0
    if exe_asset is not None:
        asset_name = str(exe_asset.get("name") or "")
        download_url = str(exe_asset.get("browser_download_url") or "")
        try:
            size = max(0, int(exe_asset.get("size") or 0))
        except (TypeError, ValueError):
            size = 0
        digest = str(exe_asset.get("digest") or "").strip().lower()
        if digest.startswith("sha256:"):
            sha256 = digest.split(":", 1)[1].strip()
    return UpdateInfo(
        version=version,
        tag=tag,
        notes=notes,
        html_url=str(data.get("html_url") or UPDATE_RELEASE_PAGE),
        asset_name=asset_name,
        download_url=download_url,
        size=size,
        sha256=sha256,
    )


def fetch_latest_release() -> UpdateInfo:
    """联网读取最新 Release；网络或数据异常时抛出 UpdateError。"""
    url = _update_api_url()
    req = urllib.request.Request(url, headers={
        "User-Agent": f"MsStrangerPet/{VERSION}",
        "Accept": "application/vnd.github+json",
    })
    try:
        with urllib.request.urlopen(req, timeout=UPDATE_HTTP_TIMEOUT) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise UpdateError("仓库里还没有发布过任何版本") from e
        if e.code in (403, 429):
            raise UpdateError("请求太频繁了，请稍后再试") from e
        raise UpdateError(f"更新服务器返回错误（HTTP {e.code}）") from e
    except urllib.error.URLError as e:
        raise UpdateError(f"无法连接更新服务器（{_describe_net_error(e)}）") from e
    except (OSError, TimeoutError) as e:
        raise UpdateError(f"无法连接更新服务器（{_describe_net_error(e)}）") from e
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise UpdateError("更新服务器返回的内容无法解析") from e
    return parse_latest_release(data)


def _describe_net_error(e: BaseException) -> str:
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code}"
    if isinstance(e, urllib.error.URLError):
        reason = e.reason
        return str(reason) or "网络不可用"
    return str(e) or e.__class__.__name__


class UpdateCheckThread(QThread):
    """后台检查更新，避免联网时卡住桌宠的动画。"""

    found = Signal(object)     # UpdateInfo
    failed = Signal(str)

    def run(self) -> None:  # noqa: D401
        _update_log("check: start")
        try:
            info = fetch_latest_release()
        except UpdateError as e:
            _update_log(f"check: failed {e}")
            self.failed.emit(str(e))
            return
        except Exception as e:  # 兜底，线程里绝不能把异常抛丢
            _update_log(f"check: error {e!r}")
            self.failed.emit(f"检查更新时出错：{e}")
            return
        _update_log(f"check: latest={info.version} asset={info.asset_name or '-'} size={info.size}")
        self.found.emit(info)


class UpdateDownloadThread(QThread):
    """后台下载新版 exe，完成后校验文件大小 / SHA-256 / PE 头。"""

    progressed = Signal(int, int)   # 已下载字节, 总字节（未知为 0）
    finished_ok = Signal(str)       # 下载好的文件路径
    failed = Signal(str)

    def __init__(self, info: UpdateInfo, dest: Path, parent=None) -> None:
        super().__init__(parent)
        self.info = info
        self.dest = Path(dest)
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def _drop(self, path: Path) -> None:
        try:
            path.unlink()
        except OSError:
            pass

    def run(self) -> None:
        tmp = self.dest.with_name(self.dest.name + ".part")
        try:
            if self._cancel:
                self.failed.emit("已取消")
                return
            if not self.info.download_url:
                self.failed.emit("这个版本没有提供可下载的 exe 附件")
                return
            self.dest.parent.mkdir(parents=True, exist_ok=True)
            _update_log(f"download: start {self.info.download_url}")
            req = urllib.request.Request(self.info.download_url, headers={
                "User-Agent": f"MsStrangerPet/{VERSION}",
                "Accept": "application/octet-stream",
            })
            digest = hashlib.sha256()
            got = 0
            last_emit = 0.0
            with urllib.request.urlopen(req, timeout=UPDATE_HTTP_TIMEOUT) as resp:
                total = 0
                try:
                    total = int(resp.headers.get("Content-Length") or 0)
                except (TypeError, ValueError):
                    total = 0
                if total <= 0:
                    total = int(self.info.size or 0)
                with open(tmp, "wb") as f:
                    while True:
                        if self._cancel:
                            break
                        chunk = resp.read(128 * 1024)
                        if not chunk:
                            break
                        f.write(chunk)
                        digest.update(chunk)
                        got += len(chunk)
                        now = time.monotonic()
                        if now - last_emit >= 0.1:
                            last_emit = now
                            self.progressed.emit(got, total)
            if self._cancel:
                self._drop(tmp)
                _update_log("download: cancelled")
                self.failed.emit("已取消")
                return
            if self.info.size and got != self.info.size:
                self._drop(tmp)
                self.failed.emit(f"文件大小不符（应为 {self.info.size} 字节，实际 {got} 字节），请重试")
                return
            if self.info.sha256 and digest.hexdigest().lower() != self.info.sha256.lower():
                self._drop(tmp)
                self.failed.emit("文件校验失败，下载可能不完整，请重试")
                return
            with open(tmp, "rb") as f:
                if f.read(2) != b"MZ":
                    self._drop(tmp)
                    self.failed.emit("下载到的文件不是有效的 Windows 程序")
                    return
            os.replace(tmp, self.dest)
            _update_log(f"download: ok {got} bytes -> {self.dest}")
            self.progressed.emit(got, got or self.info.size or 0)
            self.finished_ok.emit(str(self.dest))
        except Exception as e:
            self._drop(tmp)
            if self._cancel:
                _update_log("download: cancelled")
                self.failed.emit("已取消")
                return
            msg = _describe_net_error(e)
            _update_log(f"download: failed {e!r}")
            self.failed.emit(f"下载失败：{msg}")


def _dir_writable(path: Path) -> bool:
    """检查目录能否写入（放在 Program Files 等受保护位置时无法自动替换）。"""
    try:
        probe = path / f".mspet_write_test_{os.getpid()}"
        with open(probe, "wb") as f:
            f.write(b"1")
        probe.unlink()
        return True
    except OSError:
        return False


def _wait_pid_exit(pid: int, timeout: float = 20.0) -> None:
    """等待旧进程退出（Windows 用 WaitForSingleObject，其他平台轮询）。"""
    if pid <= 0:
        return
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k32.WaitForSingleObject.restype = wintypes.DWORD
            k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            k32.CloseHandle.restype = wintypes.BOOL
            handle = k32.OpenProcess(0x00100000, False, int(pid))   # SYNCHRONIZE
            if handle:
                try:
                    k32.WaitForSingleObject(handle, int(timeout * 1000))
                finally:
                    k32.CloseHandle(handle)
        except Exception:
            pass
        time.sleep(0.35)   # 给 Bootloader / 文件句柄一点释放时间
    else:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except OSError:
                break
            time.sleep(0.2)


def swap_in_update(new_exe: Path, target_exe: Path, retries: int = 80, delay: float = 0.25) -> tuple[bool, str]:
    """把 new_exe 替换到 target_exe 的位置；成功返回 (True, "")，失败返回 (False, 原因)。

    做法：先把旧 exe 改名为 *.old（运行中的 exe 允许改名），再把新文件拷过来，
    失败时尽量把旧文件恢复原状。被病毒扫描 / 索引服务短暂占用时靠重试等待。
    """
    new_exe = Path(new_exe)
    target_exe = Path(target_exe)
    if not new_exe.is_file():
        return False, "找不到已下载的新版本文件"
    if not target_exe.parent.is_dir():
        return False, "找不到旧版本所在的文件夹"

    backup = target_exe.with_name(target_exe.name + ".old")
    last_err = ""
    renamed = False
    for _ in range(max(1, retries)):
        try:
            if backup.exists():
                try:
                    backup.unlink()
                except OSError:
                    pass
            os.replace(target_exe, backup)
            renamed = True
            break
        except OSError as e:
            last_err = str(e)
            time.sleep(delay)
    if not renamed:
        return False, f"无法替换程序文件（可能仍被占用或被安全软件拦截）：{last_err}"

    staging = target_exe.with_name(target_exe.name + ".new")
    try:
        shutil.copyfile(new_exe, staging)
        os.replace(staging, target_exe)
    except OSError as e:
        try:
            if staging.exists():
                staging.unlink()
            os.replace(backup, target_exe)
        except OSError:
            pass
        return False, f"写入新版本失败：{e}"

    # 删除旧版本备份（删不掉也不影响使用，下次更新会再清）
    for _ in range(5):
        try:
            if backup.exists():
                backup.unlink()
            break
        except OSError:
            time.sleep(0.15)
    return True, ""


def _arg_value(argv: list[str], name: str, default: str = "") -> str:
    try:
        return argv[argv.index(name) + 1]
    except (ValueError, IndexError):
        return default


def run_updater(argv: list[str]) -> int:
    """以更新器身份运行（由新下载的 exe 带着参数启动）：
    等旧桌宠退出 → 用自己替换旧 exe → 启动新 exe，并把“刚更新完”写进标记文件。
    """
    target_s = _arg_value(argv, "--target", "")
    try:
        pid = int(_arg_value(argv, "--pid", "0") or "0")
    except ValueError:
        pid = 0
    no_launch = "--no-launch" in argv
    if not target_s:
        return 2
    target = Path(target_s)
    new_exe = Path(sys.executable)
    _update_log(f"updater: start new={new_exe} target={target} pid={pid}")

    _wait_pid_exit(pid)
    ok, err = swap_in_update(new_exe, target)
    data_dir = app_data_dir()
    if ok:
        _update_log("updater: swap ok")
        try:
            (data_dir / "updated_to.txt").write_text(VERSION, encoding="utf-8")
        except OSError:
            pass
        try:
            (data_dir / "update_error.txt").unlink()
        except OSError:
            pass
        if not no_launch:
            try:
                subprocess.Popen([str(target)], cwd=str(target.parent), close_fds=True)
            except OSError as e:
                _update_log(f"updater: relaunch failed {e!r}")
        return 0

    _update_log(f"updater: swap failed {err}")
    try:
        (data_dir / "update_error.txt").write_text(err or "未知错误", encoding="utf-8")
    except OSError:
        pass
    if not no_launch and target.exists():
        try:
            subprocess.Popen([str(target)], cwd=str(target.parent), close_fds=True)
        except OSError:
            pass
    return 1


def cleanup_update_cache(max_age: float = 120.0) -> None:
    """清理更新缓存目录里过期的临时文件（正在下载的文件很新，不会被误删）。"""
    updir = app_data_dir() / "update"
    if not updir.is_dir():
        return
    now = time.time()
    try:
        entries = list(updir.iterdir())
    except OSError:
        return
    for p in entries:
        try:
            if p.is_file() and now - p.stat().st_mtime > max_age:
                p.unlink()
        except OSError:
            pass


class FullscreenWatcher:
    """检测当前前台窗口是否盖住了整个屏幕（仅 Windows 实现，其他平台恒返回 False）。"""

    def __init__(self) -> None:
        self._ok = False
        if sys.platform != "win32":
            return
        try:
            import ctypes
            from ctypes import wintypes

            class _MONITORINFO(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD),
                ]

            u32 = ctypes.WinDLL("user32", use_last_error=True)
            u32.GetForegroundWindow.restype = wintypes.HWND
            u32.GetForegroundWindow.argtypes = []
            u32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
            u32.GetClassNameW.restype = ctypes.c_int
            u32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
            u32.GetWindowLongW.restype = wintypes.LONG
            u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
            u32.GetWindowRect.restype = wintypes.BOOL
            u32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
            u32.MonitorFromWindow.restype = wintypes.HANDLE
            u32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MONITORINFO)]
            u32.GetMonitorInfoW.restype = wintypes.BOOL

            self._ct = ctypes
            self._wt = wintypes
            self._MI = _MONITORINFO
            self._u32 = u32
            self._ok = True
        except Exception:
            self._ok = False

    def is_fullscreen(self, exclude: set[int] | None = None) -> bool:
        if not self._ok:
            return False
        try:
            hwnd = self._u32.GetForegroundWindow()
            if not hwnd or (exclude and int(hwnd) in exclude):
                return False
            # 桌面 / 任务栏不算“全屏应用”
            buf = self._ct.create_unicode_buffer(64)
            self._u32.GetClassNameW(hwnd, buf, 64)
            if buf.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
                return False
            # 最大化窗口（带边框、会略微超出屏幕）不算全屏
            style = self._u32.GetWindowLongW(hwnd, -16)       # GWL_STYLE
            if style & 0x01000000:                            # WS_MAXIMIZE
                return False
            rect = self._wt.RECT()
            if not self._u32.GetWindowRect(hwnd, self._ct.byref(rect)):
                return False
            hmon = self._u32.MonitorFromWindow(hwnd, 2)       # MONITOR_DEFAULTTONEAREST
            if not hmon:
                return False
            mi = self._MI()
            mi.cbSize = self._ct.sizeof(self._MI)
            if not self._u32.GetMonitorInfoW(hmon, self._ct.byref(mi)):
                return False
            # 只有矩形与整块显示器完全吻合（误差 4px 内）才算全屏：
            # 真正全屏（游戏 / F11 视频）的窗口正好铺满显示器，最大化窗口则会越界或留出任务栏
            m = mi.rcMonitor
            return (abs(rect.left - m.left) <= 4 and abs(rect.top - m.top) <= 4
                    and abs(rect.right - m.right) <= 4 and abs(rect.bottom - m.bottom) <= 4)
        except Exception:
            return False


# ---------------------------------------------------------------------------
# 状态枚举：桌宠的一切行为都由当前状态驱动
# ---------------------------------------------------------------------------
class State(Enum):
    IDLE = "idle"            # 站着发呆（呼吸 + 眨眼）
    WALK = "walk"            # 左右散步
    DRAG = "drag"            # 被鼠标拎在半空
    FALL = "fall"            # 松手后自由落体 / 弹跳
    SLEEP = "sleep"          # 坐在地上打瞌睡
    SURPRISED = "surprised"  # 被戳到受惊
    HAPPY = "happy"          # 被摸头开心
    DIZZY = "dizzy"          # 被连续戳晕了（转圈冒金星）


# ---------------------------------------------------------------------------
# 对话气泡：独立的小窗口，圆角白底 + 深蓝描边 + 指向桌宠的小尾巴
# ---------------------------------------------------------------------------
class SpeechBubble(QWidget):
    """会自己找位置、自己消失的对话气泡。鼠标可以完全穿透它。"""

    TAIL = 9          # 小尾巴高度
    RADIUS = 12       # 圆角半径
    PAD_X, PAD_Y = 13, 9
    MAX_TEXT_W = 250  # 文本最大宽度，超过自动换行

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint
            | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._text = ""
        self._tail_down = True     # True: 气泡在桌宠上方，尾巴朝下
        self._tail_x = 0.5         # 尾巴尖端在气泡宽度上的相对位置 0~1
        self._body_h = 40          # 气泡主体高度（不含尾巴）
        self._font = ui_font(14)
        self._fm = QFontMetrics(self._font)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    # ---- 对外接口 ---------------------------------------------------------
    def show_text(self, text: str, pet: QWidget) -> None:
        """在桌宠头顶（头顶放不下时改到脚下）显示一句话。"""
        self._text = text
        # 先量出文字换行后需要多大空间
        flags = Qt.AlignLeft | Qt.TextWordWrap
        bound = self._fm.boundingRect(QRect(0, 0, self.MAX_TEXT_W, 2000), flags, text)
        w = max(bound.width(), 44) + self.PAD_X * 2
        self._body_h = bound.height() + self.PAD_Y * 2
        self.resize(w, self._body_h + self.TAIL)
        self.anchor_to(pet)
        self.show()
        self.raise_()
        # 字数越多停留越久，但限制在 2.6s ~ 9s 之间
        ms = int(min(9000, max(2600, 1400 + 95 * len(text))))
        self._timer.start(ms)
        self.update()

    def anchor_to(self, pet: QWidget) -> None:
        """根据桌宠当前的位置摆放气泡，并保证不超出屏幕。"""
        if not self._text:
            return
        ag = pet.screen().availableGeometry() if pet.screen() else QGuiApplication.primaryScreen().availableGeometry()
        w, h = self.width(), self.height()
        # 气泡默认在桌宠正上方，尾巴尖对准桌宠的水平中线
        center_x = pet.x() + pet.width() // 2
        x = center_x - w // 2
        y = pet.y() - h + 10                       # 尾巴尖稍微压住帽檐，看起来是“说出来的”
        self._tail_down = True
        if y < ag.top() + 4:                        # 上方空间不够 → 改放到桌宠脚下
            y = pet.y() + pet.height() - 10
            self._tail_down = False
        x = max(ag.left() + 4, min(x, ag.right() - w - 3))   # 水平方向别出屏
        y = max(ag.top() + 4, min(y, ag.bottom() - h - 3))
        # 尾巴尖对准桌宠中线，但要留在气泡圆角之内
        tx = center_x - x
        tx = max(self.RADIUS + 10, min(tx, w - self.RADIUS - 10))
        self._tail_x = tx
        self.move(x, y)

    # ---- 绘制 -------------------------------------------------------------
    def paintEvent(self, _event) -> None:
        if not self._text:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        body_top = 0 if self._tail_down else self.TAIL
        body = QRectF(0.5, body_top + 0.5, w - 1, self._body_h - 1)
        tx = self._tail_x

        # 用“圆角矩形 ∪ 三角形”并集画出一条连续轮廓，尾巴和主体之间就没有多余的描边
        path = QPainterPath()
        path.addRoundedRect(body, self.RADIUS, self.RADIUS)
        tail = QPainterPath()
        if self._tail_down:
            base_y = body_top + self._body_h - 2
            tail.addPolygon(QPolygonF([QPointF(tx - 8, base_y), QPointF(tx + 8, base_y), QPointF(tx, h - 0.5)]))
        else:
            base_y = body_top + 2
            tail.addPolygon(QPolygonF([QPointF(tx - 8, base_y), QPointF(tx + 8, base_y), QPointF(tx, 0.5)]))
        outline = path.united(tail)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 32, 58, 46))        # 一层极淡的投影，让气泡从背景里“浮”起来
        p.drawPath(outline.translated(0, 2))
        p.setPen(QPen(QColor("#2a3d66"), 1.6))
        p.setBrush(QColor(255, 255, 255, 242))
        p.drawPath(outline)
        p.setPen(QPen(QColor("#c9d6f2"), 1.0))
        p.setBrush(Qt.NoBrush)
        inner = QPainterPath()
        inner.addRoundedRect(body.adjusted(2.5, 2.5, -2.5, -2.5), self.RADIUS - 2, self.RADIUS - 2)
        p.drawPath(inner)

        # 文字
        p.setPen(QColor("#1f2d4d"))
        p.setFont(self._font)
        text_rect = QRectF(self.PAD_X, body_top + self.PAD_Y, w - self.PAD_X * 2, self._body_h - self.PAD_Y * 2)
        p.drawText(text_rect, Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap, self._text)
        p.end()


# ---------------------------------------------------------------------------
# 专注计时浮窗：显示在头顶的小胶囊，鼠标完全穿透
# ---------------------------------------------------------------------------
class TimerChip(QWidget):
    """专注 / 休息倒计时的小浮窗：胶囊底 + 底部进度金线。"""

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint
            | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._text = ""
        self._elapsed_ratio = 0.0
        self._font = ui_font(13, bold=True)
        self._h = 32
        self._w = 120
        self.resize(self._w, self._h)

    def set_status(self, text: str, elapsed_ratio: float) -> None:
        """更新文字和进度（elapsed_ratio: 0~1，已过去的时间占比）。"""
        self._elapsed_ratio = max(0.0, min(1.0, elapsed_ratio))
        if text != self._text:
            self._text = text
            fm = QFontMetrics(self._font)
            self._w = max(104, fm.horizontalAdvance(text) + 32)
            self.resize(self._w, self._h)
        self.update()

    def paintEvent(self, _event) -> None:
        if not self._text:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        pill = QRectF(0.5, 0.5, w - 1, h - 1)
        p.setPen(QPen(QColor(255, 255, 255, 60), 1.0))
        p.setBrush(QColor(31, 46, 79, 238))
        p.drawRoundedRect(pill, (h - 1) / 2, (h - 1) / 2)

        # 进度条：贴着胶囊底部的一条细金线
        bar_x, bar_y, bar_w = 12.0, h - 8.0, w - 24.0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 42))
        p.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, 3.0), 1.5, 1.5)
        p.setBrush(QColor(242, 193, 78, 255))
        p.drawRoundedRect(QRectF(bar_x, bar_y, max(3.0, bar_w * self._elapsed_ratio), 3.0), 1.5, 1.5)

        p.setPen(QColor(255, 255, 255))
        p.setFont(self._font)
        p.drawText(QRectF(0, -1, w, h - 4), Qt.AlignCenter, self._text)
        p.end()


# ---------------------------------------------------------------------------
# 卡片式对话框：关于 / 添加提醒 / 管理提醒 / 自定义专注时长
# ---------------------------------------------------------------------------
class CardDialog(QDialog):
    """统一样式的圆角卡片对话框基类（无边框 + 投影 + 屏幕居中）。"""

    def __init__(self, title: str) -> None:
        super().__init__(None)
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setStyleSheet(CARD_QSS)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        card = QFrame()
        card.setObjectName("petCard")
        outer.addWidget(card)

        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(26)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(20, 32, 58, 95))
        card.setGraphicsEffect(shadow)

        self.body = QVBoxLayout(card)
        self.body.setContentsMargins(22, 18, 22, 18)
        self.body.setSpacing(10)

        title_lbl = QLabel(title)
        title_lbl.setFont(ui_font(17, bold=True))
        self.body.addWidget(title_lbl)

    def add_hint(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setFont(ui_font(12))
        lbl.setObjectName("cardMuted")
        self.body.addWidget(lbl)
        return lbl

    def add_buttons(self, ok_text: str = "确定", cancel_text: str | None = "取消") -> QPushButton:
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        if cancel_text:
            cancel = QPushButton(cancel_text)
            cancel.setObjectName("ghostBtn")
            cancel.setFont(ui_font(13))
            cancel.setCursor(Qt.PointingHandCursor)
            cancel.clicked.connect(self.reject)
            row.addWidget(cancel)
        ok = QPushButton(ok_text)
        ok.setFont(ui_font(13, bold=True))
        ok.setCursor(Qt.PointingHandCursor)
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        self.body.addLayout(row)
        return ok

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self.adjustSize()
        scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        ag = scr.availableGeometry()
        self.move(ag.center().x() - self.width() // 2, ag.center().y() - self.height() // 2)


class AboutDialog(CardDialog):
    """关于窗口：介绍 + 操作说明 + 陪伴统计 + 版权声明。"""

    def __init__(self, stats_lines: list[str]) -> None:
        super().__init__("无名者 · 桌宠")
        self.setFixedWidth(460)

        quote = QLabel("“这不是我们第一次见面了，但请容我重新自我介绍——无名者。”")
        quote.setWordWrap(True)
        quote.setFont(ui_font(13))
        quote.setObjectName("cardQuote")
        self.body.addWidget(quote)

        ver = QLabel(f"Ms. Stranger Desktop Pet · v{VERSION}")
        ver.setFont(ui_font(12))
        ver.setObjectName("cardMuted")
        self.body.addWidget(ver)

        tips = QLabel(
            "· 左键单击：戳一戳　　· 左键双击：摸摸头\n"
            "· 按住拖动：拎起来晃　· 滚轮：缩放大小\n"
            "· 右键：更多功能　　　· 托盘图标：显示 / 隐藏\n"
            "· 连戳四下会把她戳晕，记得见好就收。"
        )
        tips.setFont(ui_font(13))
        tips.setWordWrap(True)
        self.body.addWidget(tips)

        stats = QLabel("\n".join(stats_lines))
        stats.setFont(ui_font(12, bold=True))
        stats.setObjectName("cardQuote")
        stats.setWordWrap(True)
        self.body.addWidget(stats)

        credit = QLabel(
            "本作为《重返未来：1999》角色「无名者」的非商业同人二创，\n"
            "角色与设定版权归原作权利方所有，请勿商用。"
        )
        credit.setFont(ui_font(11))
        credit.setObjectName("cardMuted")
        credit.setWordWrap(True)
        self.body.addWidget(credit)

        self.add_buttons("好的", cancel_text=None)


class AddReminderDialog(CardDialog):
    """添加一条每日定时提醒。"""

    def __init__(self) -> None:
        super().__init__("添加定时提醒")
        self.setFixedWidth(430)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.time_edit = QTimeEdit()
        self.time_edit.setDisplayFormat("HH:mm")
        self.time_edit.setFont(ui_font(14, bold=True))
        self.time_edit.setFixedWidth(96)
        self.time_edit.setTime(QTime.currentTime().addSecs(600))   # 默认十分钟后
        row.addWidget(self.time_edit)

        self.text_edit = QLineEdit()
        self.text_edit.setFont(ui_font(13))
        self.text_edit.setPlaceholderText(REMINDER_DEFAULT_TEXT)
        self.text_edit.setMaxLength(60)
        row.addWidget(self.text_edit, 1)
        self.body.addLayout(row)

        self.add_hint("每天到这个时间，她会在桌面上提醒你，并同时发一条系统通知。")
        self.add_buttons("添加")
        self.text_edit.setFocus()

    def values(self) -> tuple[str, str]:
        t = self.time_edit.time()
        text = self.text_edit.text().strip() or REMINDER_DEFAULT_TEXT
        return f"{t.hour():02d}:{t.minute():02d}", text


class ManageRemindersDialog(CardDialog):
    """查看并删除已有的定时提醒。"""

    def __init__(self, reminders: list[dict]) -> None:
        super().__init__("管理定时提醒")
        self.setFixedWidth(450)
        self._items = [dict(r) for r in reminders]

        self.list_widget = QListWidget()
        self.list_widget.setFont(ui_font(13))
        self.list_widget.setMinimumHeight(120)
        self.list_widget.setMaximumHeight(220)
        self.body.addWidget(self.list_widget)

        self.empty_lbl = self.add_hint("还没有定时提醒。可以在右键菜单「提醒 → 添加定时提醒…」里新建。")

        row = QHBoxLayout()
        self.del_btn = QPushButton("删除所选")
        self.del_btn.setObjectName("ghostBtn")
        self.del_btn.setFont(ui_font(13))
        self.del_btn.setCursor(Qt.PointingHandCursor)
        self.del_btn.clicked.connect(self._delete_selected)
        row.addWidget(self.del_btn)
        row.addStretch(1)
        self.body.addLayout(row)

        self.add_buttons("关闭", cancel_text=None)
        self._refresh()

    def _refresh(self) -> None:
        self.list_widget.clear()
        for r in self._items:
            self.list_widget.addItem(f"  {r['time']}    {r['text']}")
        has_items = bool(self._items)
        self.list_widget.setVisible(has_items)
        self.empty_lbl.setVisible(not has_items)
        self.del_btn.setEnabled(has_items)

    def _delete_selected(self) -> None:
        row = self.list_widget.currentRow()
        if 0 <= row < len(self._items):
            del self._items[row]
            self._refresh()

    def reminders(self) -> list[dict]:
        return self._items


class FocusDurationDialog(CardDialog):
    """自定义专注时长（分钟）。"""

    def __init__(self, default_minutes: int) -> None:
        super().__init__("自定义专注时长")
        self.setFixedWidth(380)

        row = QHBoxLayout()
        row.setSpacing(10)
        lbl = QLabel("专注")
        lbl.setFont(ui_font(14))
        row.addWidget(lbl)
        self.spin = QSpinBox()
        self.spin.setRange(CUSTOM_FOCUS_MIN, CUSTOM_FOCUS_MAX)
        self.spin.setValue(default_minutes)
        self.spin.setSuffix(" 分钟")
        self.spin.setFont(ui_font(14, bold=True))
        self.spin.setAlignment(Qt.AlignCenter)
        row.addWidget(self.spin, 1)
        self.body.addLayout(row)

        self.add_hint("专注结束后会自动开始 5 分钟休息；休息结束后她会提醒你。")
        self.add_buttons("开始专注")

    def minutes(self) -> int:
        return int(self.spin.value())


class NoticeDialog(CardDialog):
    """通用提示卡片：一段文字 + 可选“打开发布页”链接按钮 + 知道了。"""

    def __init__(self, title: str, message: str, ok_text: str = "知道了",
                 link_text: str | None = None, link_url: str | None = None) -> None:
        super().__init__(title)
        self.setFixedWidth(430)

        lbl = QLabel(message)
        lbl.setWordWrap(True)
        lbl.setFont(ui_font(13))
        self.body.addWidget(lbl)

        row = QHBoxLayout()
        row.setSpacing(8)
        if link_text and link_url:
            link = QPushButton(link_text)
            link.setObjectName("ghostBtn")
            link.setFont(ui_font(13))
            link.setCursor(Qt.PointingHandCursor)
            link.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(link_url)))
            row.addWidget(link)
        row.addStretch(1)
        ok = QPushButton(ok_text)
        ok.setFont(ui_font(13, bold=True))
        ok.setCursor(Qt.PointingHandCursor)
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        self.body.addLayout(row)


class UpdateDialog(CardDialog):
    """发现新版本时弹出：显示版本号与更新说明，让用户选择立即更新 / 稍后 / 打开发布页。"""

    def __init__(self, info: UpdateInfo, can_auto: bool) -> None:
        super().__init__(f"发现新版本 v{info.version}")
        self.setFixedWidth(470)
        self.choice = "later"          # "update" / "manual" / "later"
        self.info = info
        self._can_auto = can_auto

        ver = QLabel(f"当前版本 v{VERSION}　→　最新版本 v{info.version}")
        ver.setFont(ui_font(13, bold=True))
        ver.setObjectName("cardQuote")
        self.body.addWidget(ver)

        notes_text = info.notes.strip()
        if notes_text:
            if len(notes_text) > 1000:
                notes_text = notes_text[:1000].rstrip() + "\n\n……（完整内容请到发布页查看）"
            notes = QLabel(notes_text)
            notes.setTextFormat(Qt.MarkdownText)
            notes.setWordWrap(True)
            notes.setFont(ui_font(12))
            notes.setObjectName("cardQuote")
            self.body.addWidget(notes)
        else:
            self.add_hint("这次更新没有附更新说明。")

        if can_auto:
            size_txt = f"（约 {info.size / 1048576:.0f} MB）" if info.size else ""
            hint_text = f"会下载新安装包{size_txt}并自动替换重启；你的设置、提醒、专注记录与陪伴天数都会保留。"
        elif not info.download_url:
            hint_text = "这个版本还没有上传 exe 安装包，请到发布页手动下载。"
        else:
            hint_text = "当前是源码运行模式，请到发布页下载新版打包文件；设置与陪伴记录同样会保留。"
        self.add_hint(hint_text)

        row = QHBoxLayout()
        row.setSpacing(8)
        link = QPushButton("打开发布页")
        link.setObjectName("ghostBtn")
        link.setFont(ui_font(13))
        link.setCursor(Qt.PointingHandCursor)
        link.clicked.connect(self._choose_manual)
        row.addWidget(link)
        row.addStretch(1)
        later = QPushButton("稍后再说")
        later.setObjectName("ghostBtn")
        later.setFont(ui_font(13))
        later.setCursor(Qt.PointingHandCursor)
        later.clicked.connect(self.reject)
        row.addWidget(later)
        primary = QPushButton("立即更新" if can_auto else "前往下载")
        primary.setFont(ui_font(13, bold=True))
        primary.setCursor(Qt.PointingHandCursor)
        primary.setDefault(True)
        primary.clicked.connect(self._choose_primary)
        row.addWidget(primary)
        self.body.addLayout(row)

    def _choose_manual(self) -> None:
        self.choice = "manual"
        self.accept()

    def _choose_primary(self) -> None:
        self.choice = "update" if self._can_auto else "manual"
        self.accept()


class DownloadDialog(CardDialog):
    """下载进度卡片：显示进度 / 失败信息，支持取消与打开发布页手动下载。"""

    def __init__(self, info: UpdateInfo, dest: Path) -> None:
        super().__init__(f"正在更新到 v{info.version}")
        self.setFixedWidth(430)
        self.info = info
        self.dest = Path(dest)
        self.downloaded: str | None = None
        self._cancelled = False
        self._finished = False

        self.status = QLabel("正在连接下载服务器……")
        self.status.setWordWrap(True)
        self.status.setFont(ui_font(13))
        self.status.setObjectName("cardQuote")
        self.body.addWidget(self.status)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.body.addWidget(self.bar)

        self.hint = self.add_hint("下载完成后会自动重启桌宠并替换为新版本；你的设置、提醒、专注记录与陪伴天数都会保留。")

        row = QHBoxLayout()
        row.setSpacing(8)
        self.manual_btn = QPushButton("打开发布页")
        self.manual_btn.setObjectName("ghostBtn")
        self.manual_btn.setFont(ui_font(13))
        self.manual_btn.setCursor(Qt.PointingHandCursor)
        self.manual_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(self.info.html_url or UPDATE_RELEASE_PAGE))
        )
        self.manual_btn.hide()
        row.addWidget(self.manual_btn)
        row.addStretch(1)
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setObjectName("ghostBtn")
        self.cancel_btn.setFont(ui_font(13))
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.clicked.connect(self._on_cancel_clicked)
        row.addWidget(self.cancel_btn)
        self.body.addLayout(row)

        self._thread = UpdateDownloadThread(info, self.dest, self)
        self._thread.progressed.connect(self._on_progress)
        self._thread.finished_ok.connect(self._on_ok)
        self._thread.failed.connect(self._on_fail)
        QTimer.singleShot(0, self._thread.start)

    # ---- 线程回调 ----
    def _on_progress(self, got: int, total: int) -> None:
        if self._finished:
            return
        if total > 0:
            pct = max(0, min(100, int(got * 100 / total)))
            self.bar.setValue(pct)
            self.status.setText(
                f"正在下载… {got / 1048576:.1f} / {total / 1048576:.1f} MB（{pct}%）"
            )
        else:
            self.status.setText(f"正在下载… 已接收 {got / 1048576:.1f} MB")

    def _on_ok(self, path: str) -> None:
        self._finished = True
        self.downloaded = path
        self.bar.setValue(100)
        self.status.setText("下载完成，正在重启并替换为新版本……")
        self.cancel_btn.setEnabled(False)
        QTimer.singleShot(450, self._accept_after_ok)

    def _accept_after_ok(self) -> None:
        if self.downloaded is not None:
            self.accept()

    def _on_fail(self, msg: str) -> None:
        self._finished = True
        try:
            self._thread.wait(2000)
        except Exception:
            pass
        if self._cancelled:
            super().reject()
            return
        self.status.setText(msg if msg.startswith("下载失败") or msg.startswith("文件") or msg.startswith("这个")
                            else f"下载失败：{msg}")
        self.bar.hide()
        self.hint.setText("可以检查网络后重新试试，或打开发布页用浏览器手动下载新版 exe，覆盖旧文件即可。")
        self.manual_btn.show()
        self.cancel_btn.setText("关闭")
        self.cancel_btn.setEnabled(True)

    # ---- 按钮 / 关闭 ----
    def _on_cancel_clicked(self) -> None:
        if self._thread.isRunning() and not self._cancelled and not self._finished:
            self._cancelled = True
            self._thread.cancel()
            self.status.setText("正在取消下载……")
            self.cancel_btn.setEnabled(False)
            return
        self.reject()

    def reject(self) -> None:
        if self.downloaded is not None:
            self.accept()
            return
        if self._thread.isRunning() and not self._cancelled and not self._finished:
            self._on_cancel_clicked()
            return
        try:
            self._thread.wait(2000)
        except Exception:
            pass
        super().reject()


# ---------------------------------------------------------------------------
# 桌宠本体：一个类管完窗口、动画、状态机、物理、交互、专注、提醒、托盘、设置
# ---------------------------------------------------------------------------
class DesktopPet(QWidget):

    def __init__(self) -> None:
        super().__init__(None)
        self.settings = QSettings("MsStrangerPet", "DesktopPet")

        # ---------- 1. 读取上次保存的偏好 ----------
        self.scale: float = self._load_float("scale", 1.0, MIN_SCALE, MAX_SCALE)
        self.topmost: bool = self._load_bool("topmost", True)
        self.auto_walk: bool = self._load_bool("auto_walk", True)
        self.click_through: bool = self._load_bool("click_through", False)
        self.idle_chat: bool = self._load_bool("idle_chat", True)
        self.auto_hide_fs: bool = self._load_bool("auto_hide_fs", True)
        self.hour_chime: bool = self._load_bool("hour_chime", False)
        self.reminders: list[dict] = self._load_reminders()
        self.first_use: str = self._load_first_use()
        self.stat_poke: int = self._load_int("stat_poke", 0)
        self.stat_pet: int = self._load_int("stat_pet", 0)
        self.stat_drag: int = self._load_int("stat_drag", 0)
        self.stat_focus: int = self._load_int("stat_focus", 0)
        self.update_auto: bool = self._load_bool("update_auto", True)
        self.update_skip: str = str(self.settings.value("update_skip_version", "") or "")
        self._update_last_check: float = self._load_float("update_last_check", 0.0, 0.0, 1e12)
        self._update_busy = False
        self._check_thread: UpdateCheckThread | None = None
        self._quitting = False
        self._user_hidden = False      # 用户主动隐藏（托盘 / 关闭窗口）
        self._auto_hidden = False      # 因全屏应用而暂时避让

        # ---------- 2. 准备窗口：透明、无边框、置顶、不进任务栏、不抢焦点 ----------
        self._apply_window_flags()
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow, True)
        self.setWindowTitle("无名者 · 桌宠")
        self.setCursor(Qt.ArrowCursor if self.click_through else Qt.PointingHandCursor)
        self.setWindowIcon(QIcon(str(ASSET_DIR / "tray_icon.png")))
        self.setWindowOpacity(CLICK_THROUGH_OPACITY if self.click_through else 1.0)

        # ---------- 3. 加载精灵帧并按当前缩放生成显示尺寸 ----------
        self._raw: dict[str, QPixmap] = {}
        for name in SPRITE_NAMES:
            pm = QPixmap(str(ASSET_DIR / f"{name}.png"))
            if pm.isNull():
                raise FileNotFoundError(f"缺少素材文件：{ASSET_DIR / (name + '.png')}")
            self._raw[name] = pm
        self.frames: dict[str, QPixmap] = {}
        self.frames_flip: dict[str, QPixmap] = {}
        self._rebuild_pixmaps()

        # ---------- 4. 运行时状态变量 ----------
        self.state: State = State.IDLE
        self.state_t = 0.0          # 进入当前状态后经过的秒数
        self.anim_t = 0.0           # 状态内的动画计时（用于循环动画）
        self.quiet_t = 0.0          # 距离上次“被搭理”过去了多久
        self.direction = 1          # 行走朝向：1 向右，-1 向左
        self.next_decision = random.uniform(3.0, 6.0)   # 待机时下一次“做决定”的倒计时
        self.blink_t = random.uniform(1.5, 4.0)         # 距离下一次眨眼
        self.blink_left = 0.0                            # 本次眨眼剩余时间
        self.walk_left = 0.0                             # 本次散步剩余时间
        self.sleep_left = 0.0                            # 本次打盹剩余时间

        # 拖拽 / 物理相关
        self.vx = 0.0
        self.vy = 0.0
        self.fx = 0.0
        self.fy = 0.0
        self._fall_height = 0.0
        self._press_global = QPoint()
        self._press_win = QPoint()
        self._dragging = False
        self._vel_samples: list[tuple[float, QPoint]] = []
        self._last_drag_line = -99.0
        self._pending_click = False
        self._press_ok = False           # 本次左键按下是否落在角色身上
        self._suppress_release = False   # 双击之后的那个“松开”不再触发单击
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.timeout.connect(self._on_click)

        # 交互手感：倾斜 / 落地挤压 / 灰尘粒子
        self.tilt = 0.0
        self._drag_vx = 0.0
        self._last_move_t = 0.0
        self._last_gx = 0.0
        self._squash_t = 0.0
        self._squash_amp = 0.0
        self._particles: list[dict] = []

        # 连戳彩蛋
        self._poke_times: list[float] = []

        # 面向鼠标
        self._face_left = False

        # 鼠标活动 / “离开又回来”
        self._last_cursor = QCursor.pos()
        self._cursor_idle = 0.0
        self._away = False

        # 自言自语
        self._next_chat = random.uniform(IDLE_CHAT_MIN, IDLE_CHAT_MAX)

        # 专注计时
        self.focus_mode: str | None = None   # "focus" / "break" / None
        self.focus_left = 0.0
        self.focus_total = 0.0

        # 时钟：上一次检查到的分钟（避免同一分钟重复触发）
        self._last_minute = time.strftime("%H:%M")

        # 全屏自动避让
        self._fs_watcher = FullscreenWatcher()
        self._fs_poll_t = 0.0

        # ---------- 5. 气泡、专注浮窗、初始位置、主循环定时器 ----------
        self.resize(self.frames["idle_0"].width(), self.frames["idle_0"].height())
        self.bubble = SpeechBubble()
        self.chip = TimerChip()
        self._place_initially()
        self._last_time = time.perf_counter()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(TICK_MS)

        # ---------- 6. 系统托盘（可用才创建） ----------
        self.tray: QSystemTrayIcon | None = None
        self._tray_menu: QMenu | None = None
        self._last_tip = ""
        self._setup_tray()

        # 打个招呼（会按当前时间段挑一句）
        QTimer.singleShot(700, lambda: self.say(self._greeting_for_now(), force=True))

        # 更新相关：更新完成提示 / 启动后静默检查 / 清理过期缓存
        QTimer.singleShot(1500, self, self._consume_update_markers)
        QTimer.singleShot(int(UPDATE_AUTO_DELAY * 1000), self, self._auto_check_update)
        QTimer.singleShot(12000, self, cleanup_update_cache)

    # =====================================================================
    # 一、窗口与几何
    # =====================================================================
    def _apply_window_flags(self) -> None:
        """透明无边框 + 工具窗口（不进任务栏）+ 不抢焦点 +（可选）置顶 / 鼠标穿透。"""
        flags = Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        if self.topmost:
            flags |= Qt.WindowStaysOnTopHint
        if self.click_through:
            flags |= Qt.WindowTransparentForInput
        self.setWindowFlags(flags)

    def _sync_opacity(self) -> None:
        """鼠标穿透时把整体放淡一点，提醒用户“她现在点不到”。"""
        self.setWindowOpacity(CLICK_THROUGH_OPACITY if self.click_through else 1.0)

    def _rebuild_pixmaps(self) -> None:
        """按 基础比例 × 用户缩放 重新生成所有帧的显示版本，并预先翻转好朝左的帧。"""
        px = BASE_PIXEL_SCALE * self.scale
        self.frames = {}
        for name, raw in self._raw.items():
            w = max(1, round(raw.width() * px))
            h = max(1, round(raw.height() * px))
            self.frames[name] = raw.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        flip = QTransform.fromScale(-1.0, 1.0)
        self.frames_flip = {
            name: pm.transformed(flip, Qt.SmoothTransformation)
            for name, pm in self.frames.items()
        }

    def _screen_geom(self) -> QRect:
        """桌宠当前所在屏幕的“可用区域”（已扣掉任务栏/Dock）。"""
        center = self.geometry().center()
        scr = QGuiApplication.screenAt(center) or QGuiApplication.primaryScreen()
        return scr.availableGeometry()

    def _ground_top(self) -> int:
        """站在地面时窗口左上角的 y 坐标：让角色脚底正好贴着任务栏上沿。"""
        return self._screen_geom().bottom() - self.height() + 1

    def _clamp_x(self, x: int, geom: QRect | None = None) -> int:
        """把窗口的 x 限制在当前屏幕的可用区域内。"""
        ag = geom or self._screen_geom()
        return max(ag.left(), min(int(x), ag.right() - self.width() + 1))

    def _place_initially(self) -> None:
        """恢复上次的位置（记得住上次在哪块屏幕）；没有记录就放在主屏底部正中间。"""
        scr = QGuiApplication.primaryScreen()
        saved_screen = str(self.settings.value("screen", "") or "")
        if saved_screen:
            for s in QGuiApplication.screens():
                if s.name() == saved_screen:
                    scr = s
                    break
        ag = scr.availableGeometry()
        saved_x = self.settings.value("pos_x", None)
        try:
            x = int(saved_x) if saved_x is not None else ag.center().x() - self.width() // 2
        except (TypeError, ValueError):
            x = ag.center().x() - self.width() // 2
        x = max(ag.left(), min(x, ag.right() - self.width() + 1))
        self.move(x, ag.bottom() - self.height() + 1)

    # =====================================================================
    # 二、状态机
    # =====================================================================
    def _set_state(self, st: State) -> None:
        """切换状态，并做好“入场准备”。"""
        self.state = st
        self.state_t = 0.0
        self.anim_t = 0.0
        if st is State.IDLE:
            self.blink_t = random.uniform(1.2, 4.0)
            self.blink_left = 0.0
            self.next_decision = random.uniform(3.5, 7.5)
        elif st is State.WALK:
            self.walk_left = random.uniform(2.2, 5.5)
        elif st is State.SLEEP:
            self.sleep_left = random.uniform(22.0, 42.0)
            self.quiet_t = 0.0
            self.say(SLEEPY_LINE)
        elif st is State.FALL:
            self.fx, self.fy = float(self.x()), float(self.y())
            self._fall_height = max(0.0, self._ground_top() - self.y())

    def _wake_up(self) -> None:
        """把睡着的她叫醒。"""
        self.quiet_t = 0.0
        self._reset_chat_timer()
        self._set_state(State.SURPRISED)
        self.say(random.choice(WAKE_LINES))

    def _go_to_sleep(self) -> None:
        """菜单里的“哄她睡一会儿”。"""
        self.quiet_t = SLEEP_AFTER + 1.0
        self._set_state(State.SLEEP)

    def _on_click(self) -> None:
        """左键单击（延迟 0.2s 执行，好给双击留出判断时间）。"""
        self._pending_click = False
        if self.state is State.DIZZY:
            return
        if self.state is State.SLEEP:
            self.stat_poke += 1
            self._save_settings()
            self._wake_up()
            return
        if self.state in (State.DRAG, State.FALL):
            return
        self.quiet_t = 0.0
        self._reset_chat_timer()
        self.stat_poke += 1
        self._save_settings()

        # 连戳计数：窗口期内戳满 POKE_COMBO_COUNT 次 → 晕眩彩蛋
        now = time.perf_counter()
        self._poke_times = [t for t in self._poke_times if now - t <= POKE_COMBO_WINDOW]
        self._poke_times.append(now)
        if len(self._poke_times) >= POKE_COMBO_COUNT:
            self._trigger_dizzy()
            return

        self._set_state(State.SURPRISED)
        self.say(random.choice(POKE_LINES))

    def _trigger_dizzy(self) -> None:
        """连戳触发：原地摇晃冒金星，暂时不理人。"""
        self.quiet_t = 0.0
        self._poke_times.clear()
        self._set_state(State.DIZZY)
        self.say(random.choice(DIZZY_LINES), force=True)

    def _on_pet(self) -> None:
        """双击 = 摸摸头。"""
        if self.state in (State.DRAG, State.FALL):
            return
        self.quiet_t = 0.0
        self._reset_chat_timer()
        self.stat_pet += 1
        self._save_settings()
        self._set_state(State.HAPPY)
        self.say(random.choice(HAPPY_LINES))

    # =====================================================================
    # 三、主循环：每个 tick 根据状态推进动画、物理、计时与提醒
    # =====================================================================
    def _tick(self) -> None:
        now = time.perf_counter()
        dt = min(max(now - self._last_time, 0.0), 0.1)   # 卡顿/休眠唤醒时限制最大步长，防止“瞬移”
        self._last_time = now
        self.state_t += dt
        self.anim_t += dt
        if self.state not in (State.DRAG, State.FALL):
            self.quiet_t += dt

        self._tick_focus(dt)
        self._observe_cursor(dt)
        self._check_clock()

        st = self.state
        if st is State.IDLE:
            self._tick_idle(dt)
        elif st is State.WALK:
            self._tick_walk(dt)
        elif st is State.SLEEP:
            self.sleep_left -= dt
            if self.sleep_left <= 0:                     # 自然醒
                self.quiet_t = 0.0
                self._set_state(State.IDLE)
                self.say(WAKE_UP_LINE)
        elif st is State.SURPRISED:
            if self.state_t >= 0.95:
                self._set_state(State.IDLE)
        elif st is State.HAPPY:
            if self.state_t >= 1.9:
                self._set_state(State.IDLE)
        elif st is State.DIZZY:
            if self.state_t >= DIZZY_TIME:
                self._set_state(State.IDLE)
        elif st is State.FALL:
            self._tick_fall(dt)
        # DRAG 状态的位移由鼠标事件直接驱动，这里不需要做什么

        self._tick_fx(dt)
        self._tick_fullscreen(dt)

        self.update()                                    # 触发重绘
        if self.bubble.isVisible():
            self.bubble.anchor_to(self)                  # 气泡跟着桌宠走
        self._sync_overlays()
        self._update_tray_tooltip()

    def _tick_idle(self, dt: float) -> None:
        # 眨眼：先等一会儿（blink_t 倒数），然后闭眼 BLINK_TIME 秒
        if self.blink_left > 0:
            self.blink_left = max(0.0, self.blink_left - dt)
        else:
            self.blink_t -= dt
            if self.blink_t <= 0:
                self.blink_left = BLINK_TIME
                self.blink_t = random.uniform(2.2, 5.2)

        # 每帧都把脚底贴回地面（显示器分辨率变化、缩放后都能自我修正）
        gy = self._ground_top()
        if self.y() != gy:
            self.move(self.x(), gy)

        # 偶尔自言自语（专注计时期间保持安静，不打扰你）
        if self.idle_chat and self.focus_mode != "focus":
            self._next_chat -= dt
            if self._next_chat <= 0:
                self._reset_chat_timer()
                if not self.bubble.isVisible():
                    self.say(self._pick_talk())

        # “做决定”倒计时：散步 / 开心 / 发呆 / 犯困
        self.next_decision -= dt
        if self.next_decision > 0:
            return
        if self.quiet_t > SLEEP_AFTER:
            self._set_state(State.SLEEP)
        elif self.auto_walk and random.random() < 0.62:
            self.direction = random.choice((-1, 1))
            self._set_state(State.WALK)
        elif random.random() < 0.22:
            self._set_state(State.HAPPY)
        else:
            self.next_decision = random.uniform(2.5, 5.0)

    def _tick_walk(self, dt: float) -> None:
        self.walk_left -= dt
        ag = self._screen_geom()
        speed = WALK_SPEED * self.scale
        x = self.x() + self.direction * speed * dt
        # 走到屏幕边缘就掉头
        if x <= ag.left():
            x, self.direction = ag.left(), 1
        elif x + self.width() - 1 >= ag.right():
            x, self.direction = ag.right() - self.width() + 1, -1
        self.move(int(x), self._ground_top())
        if self.walk_left <= 0:
            self._face_left = self.direction < 0
            self._set_state(State.IDLE)

    def _tick_fall(self, dt: float) -> None:
        # 竖直方向匀加速 + 水平方向匀速（带空气阻力）
        self.vy += GRAVITY * dt
        self.fx += self.vx * dt
        self.fy += self.vy * dt
        ag = self._screen_geom()
        # 左右撞墙反弹
        if self.fx < ag.left():
            self.fx, self.vx = float(ag.left()), -self.vx * 0.5
        elif self.fx + self.width() - 1 > ag.right():
            self.fx, self.vx = float(ag.right() - self.width() + 1), -self.vx * 0.5
        ground = ag.bottom() - self.height() + 1
        if self.fy >= ground:
            self.fy = float(ground)
            impact = self.vy
            if self.vy > 620.0 * max(0.8, self.scale):   # 摔得够重 → 弹一下再落地
                self._trigger_squash(impact * 0.72)
                self.vy = -self.vy * 0.33
                self.vx *= 0.5
            else:                                        # 稳稳落地
                self.move(int(self.fx), int(self.fy))
                self._trigger_squash(impact)
                self._spawn_dust(impact)
                self._set_state(State.IDLE)
                self._reset_chat_timer()
                self._save_settings()
                if self._fall_height > 110.0 * self.scale:   # 被拎得够高才吐槽一句
                    self.say(random.choice(LAND_LINES))
                return
        self.move(int(self.fx), int(self.fy))

    # =====================================================================
    # 四、交互手感：倾斜 / 落地挤压 / 灰尘粒子 / 面向鼠标
    # =====================================================================
    def _tick_fx(self, dt: float) -> None:
        # 拖拽 / 下落时身体随水平速度倾斜（像被拎着、被抛出去一样）
        if self.state is State.DRAG:
            # 拎着不动时速度自然衰减，身体慢慢摆正
            if time.perf_counter() - self._last_move_t > 0.08:
                self._drag_vx *= math.exp(-dt / 0.35)
            target = max(-15.0, min(15.0, self._drag_vx * 0.011))
        elif self.state is State.FALL:
            target = max(-18.0, min(18.0, self.vx * 0.010))
        else:
            target = 0.0
        self.tilt += (target - self.tilt) * min(1.0, dt * 14.0)
        if abs(self.tilt) < 0.02:
            self.tilt = 0.0

        # 落地挤压回弹
        if self._squash_t > 0.0:
            self._squash_t = max(0.0, self._squash_t - dt)

        # 灰尘粒子
        if self._particles:
            alive = []
            for pt in self._particles:
                pt["age"] += dt
                if pt["age"] >= pt["life"]:
                    continue
                pt["x"] += pt["vx"] * dt
                pt["y"] += pt["vy"] * dt
                pt["vx"] *= max(0.0, 1.0 - 2.4 * dt)
                pt["vy"] += 24.0 * dt
                alive.append(pt)
            self._particles = alive

    def _trigger_squash(self, impact: float) -> None:
        if impact <= 0:
            return
        self._squash_amp = max(0.22, min(1.0, impact / 1500.0))
        self._squash_t = SQUASH_TIME

    def _squash_factor(self) -> float:
        """落地挤压系数：落地瞬间最大，随后按余弦曲线回弹到 0。"""
        if self._squash_t <= 0.0:
            return 0.0
        progress = 1.0 - self._squash_t / SQUASH_TIME    # 0 → 1
        return self._squash_amp * math.cos(progress * math.pi * 0.5)

    def _spawn_dust(self, impact: float) -> None:
        """重重落地时在脚边扬起一圈小灰尘。"""
        if impact < 260.0:
            return
        strength = max(0.2, min(1.0, impact / 1500.0))
        count = int(6 + strength * 8)
        cx = self.width() * 0.5
        feet_y = self.height() - 1.0
        for _ in range(count):
            side = random.choice((-1.0, 1.0))
            self._particles.append({
                "x": cx + side * random.uniform(4.0, 30.0) * self.scale,
                "y": feet_y - random.uniform(0.0, 3.0),
                "vx": side * random.uniform(18.0, 95.0) * (0.6 + strength),
                "vy": -random.uniform(4.0, 38.0) * (0.6 + strength),
                "age": 0.0,
                "life": random.uniform(0.38, 0.72),
                "r": random.uniform(2.4, 5.2) * max(0.7, self.scale),
            })

    def _observe_cursor(self, dt: float) -> None:
        """观察鼠标：待机时面向鼠标；很久不动后再次移动就打招呼。"""
        cur = QCursor.pos()
        if cur != self._last_cursor:
            self._last_cursor = cur
            self._cursor_idle = 0.0
            if self._away:
                self._away = False
                if (self.state not in (State.DRAG, State.FALL)
                        and not self._auto_hidden and self.isVisible()):
                    self.quiet_t = 0.0
                    self._reset_chat_timer()
                    if self.state is State.SLEEP:
                        self._set_state(State.HAPPY)
                        self.say(random.choice(BACK_LINES + WAKE_UP_LINES), force=True)
                    else:
                        self.say(random.choice(BACK_LINES), force=True)
        else:
            self._cursor_idle += dt
            if not self._away and self._cursor_idle >= AWAY_AFTER:
                self._away = True

        # 待机 / 短反应状态下面向鼠标（带 48px 迟滞，避免鼠标停在正中时来回翻转）
        if self.state in (State.IDLE, State.SURPRISED, State.HAPPY, State.DIZZY):
            cx = self.x() + self.width() * 0.5
            cy = self.y() + self.height() * 0.55
            dx = cur.x() - cx
            dy = cur.y() - cy
            if abs(dy) < self.height() * 0.9:
                if dx < -48.0 * self.scale:
                    self._face_left = True
                elif dx > 48.0 * self.scale:
                    self._face_left = False

    # =====================================================================
    # 五、台词：时间感知的问候与自言自语
    # =====================================================================
    @staticmethod
    def _time_period() -> str:
        h = time.localtime().tm_hour
        if 5 <= h < 11:
            return "morning"
        if 11 <= h < 14:
            return "noon"
        if 14 <= h < 18:
            return "afternoon"
        if 18 <= h < 23:
            return "evening"
        return "late_night"

    def _greeting_for_now(self) -> str:
        return random.choice(GREETING_LINES + TIME_GREETINGS[self._time_period()])

    def _pick_talk(self) -> str:
        if random.random() < 0.35:
            return random.choice(TIME_TALK_LINES[self._time_period()])
        return random.choice(TALK_LINES)

    def _reset_chat_timer(self) -> None:
        self._next_chat = random.uniform(IDLE_CHAT_MIN, IDLE_CHAT_MAX)

    # =====================================================================
    # 六、专注计时（番茄钟）
    # =====================================================================
    def _start_focus(self, mode: str, minutes: int) -> None:
        """开始一段专注或休息计时。"""
        minutes = max(1, int(minutes))
        self.focus_mode = mode
        self.focus_total = float(minutes * 60)
        self.focus_left = self.focus_total
        self.quiet_t = 0.0
        self._reset_chat_timer()
        if mode == "focus":
            self.stat_focus += 1
            self._save_settings()
            self.say(random.choice(FOCUS_START_LINES), force=True)
        else:
            self.say(random.choice(BREAK_START_LINES), force=True)
        self._sync_overlays()
        self._update_tray_tooltip()

    def _stop_focus(self, announce: bool = True) -> None:
        """提前结束当前计时。"""
        if not self.focus_mode:
            return
        self.focus_mode = None
        self.focus_left = 0.0
        self.focus_total = 0.0
        self._sync_overlays()
        self._update_tray_tooltip()
        if announce:
            self.say(random.choice(FOCUS_STOP_LINES), force=True)

    def _tick_focus(self, dt: float) -> None:
        if not self.focus_mode:
            return
        self.focus_left -= dt
        if self.focus_left > 0:
            return
        if self.focus_mode == "focus":
            # 专注结束 → 通知 + 自动进入短休
            self._notify("专注结束", "辛苦了，休息一下眼睛吧。")
            self._start_focus("break", BREAK_MINUTES)
        else:
            # 休息结束 → 回到普通状态
            self.focus_mode = None
            self.focus_left = 0.0
            self.focus_total = 0.0
            self.quiet_t = 0.0
            if self.state in (State.IDLE, State.WALK, State.SLEEP):
                self._set_state(State.HAPPY)
            self.say(random.choice(BREAK_DONE_LINES), force=True)
            self._notify("休息结束", "状态回满了吗？继续加油吧。")

    def _ask_custom_focus(self) -> None:
        dlg = FocusDurationDialog(CUSTOM_FOCUS_DEFAULT)
        if dlg.exec() == QDialog.Accepted:
            self._start_focus("focus", dlg.minutes())

    def _sync_overlays(self) -> None:
        """让专注浮窗跟随桌宠显示 / 隐藏，并刷新倒计时。"""
        visible = self.isVisible() and not self._auto_hidden
        if self.focus_mode and visible:
            label = FOCUS_LABEL[self.focus_mode]
            left = max(0.0, self.focus_left)
            mm, ss = divmod(int(math.ceil(left)), 60)
            ratio = 1.0 - (left / self.focus_total) if self.focus_total > 0 else 0.0
            self.chip.set_status(f"{label} {mm:02d}:{ss:02d}", ratio)
            self._anchor_chip()
            if not self.chip.isVisible():
                self.chip.show()
            self.chip.raise_()
        elif self.chip.isVisible():
            self.chip.hide()

    def _anchor_chip(self) -> None:
        """把专注浮窗摆到桌宠头顶；有气泡时摆在气泡上方，避免互相遮挡。"""
        ag = self._screen_geom()
        w, h = self.chip.width(), self.chip.height()
        center_x = self.x() + self.width() // 2
        if self.bubble.isVisible():
            y = self.bubble.y() - h - 2
        else:
            y = self.y() - h + 4
        x = max(ag.left() + 4, min(center_x - w // 2, ag.right() - w - 3))
        y = max(ag.top() + 4, y)
        self.chip.move(x, y)

    # =====================================================================
    # 七、定时提醒 / 整点报时
    # =====================================================================
    def _check_clock(self) -> None:
        cur = time.strftime("%H:%M")
        if cur == self._last_minute:
            return
        self._last_minute = cur
        due = [r for r in self.reminders if r["time"] == cur]
        if due:
            self._fire_reminder("；".join(r["text"] for r in due))
        if self.hour_chime and cur.endswith(":00"):
            hour = int(cur[:2])
            if hour in HOUR_CHIME_HOURS:
                self._hour_chime(hour)

    def _fire_reminder(self, text: str) -> None:
        self.quiet_t = 0.0
        self._reset_chat_timer()
        if self.state not in (State.DRAG, State.FALL):
            self._set_state(State.HAPPY)
        self.say(text, force=True)
        self._notify("无名者 · 提醒", text)

    def _hour_chime(self, hour: int) -> None:
        self.quiet_t = 0.0
        text = f"整点啦，现在是 {hour} 点。{random.choice(HOUR_CHIME_TAILS)}"
        self.say(text, force=True)

    def _ask_add_reminder(self) -> None:
        dlg = AddReminderDialog()
        if dlg.exec() != QDialog.Accepted:
            return
        t, text = dlg.values()
        if not any(r["time"] == t and r["text"] == text for r in self.reminders):
            self.reminders.append({"time": t, "text": text})
            self.reminders.sort(key=lambda r: r["time"])
            self._save_settings()
        self.quiet_t = 0.0
        self.say(f"记下了，每天 {t} 我会提醒你的。", force=True)

    def _open_reminders(self) -> None:
        dlg = ManageRemindersDialog(self.reminders)
        dlg.exec()
        new_items = dlg.reminders()
        if new_items != self.reminders:
            self.reminders = new_items
            self._save_settings()

    def _notify(self, title: str, text: str) -> None:
        """系统托盘通知（没有托盘时静默跳过）。"""
        if self.tray is not None:
            self.tray.showMessage(title, text, QSystemTrayIcon.MessageIcon.Information, 5000)

    # =====================================================================
    # 八、全屏自动避让（Windows）
    # =====================================================================
    def _tick_fullscreen(self, dt: float) -> None:
        if not self.auto_hide_fs or sys.platform != "win32":
            return
        self._fs_poll_t -= dt
        if self._fs_poll_t > 0:
            return
        self._fs_poll_t = 0.4
        if self._dragging or self.state is State.DRAG:
            return
        try:
            exclude = {int(self.winId()), int(self.bubble.winId()), int(self.chip.winId())}
        except Exception:
            exclude = None
        full = self._fs_watcher.is_fullscreen(exclude)
        if full and not self._auto_hidden and self.isVisible():
            # 全屏应用（游戏 / 全屏视频）盖住屏幕时暂时躲起来
            self._auto_hidden = True
            self.bubble.hide()
            self.chip.hide()
            self.hide()
        elif not full and self._auto_hidden:
            self._auto_hidden = False
            if not self._user_hidden:
                self.show()
                self._sync_opacity()
                self.raise_()

    # =====================================================================
    # 九、绘制：当前帧 + 程序化的“小动作”（呼吸、颠步、弹跳、抖动、Zzz、倾斜…）
    # =====================================================================
    def _frame(self, name: str) -> QPixmap:
        """按当前面向取帧（朝左时用水平翻转版本）。"""
        return self.frames_flip[name] if self._face_left else self.frames[name]

    def _current_pixmap(self) -> QPixmap:
        st = self.state
        if st is State.IDLE:
            return self._frame("idle_1" if self.blink_left > 0 else "idle_0")
        if st is State.WALK:
            name = "walk_0" if int(self.anim_t * 6.5) % 2 == 0 else "walk_1"
            return self.frames_flip[name] if self.direction < 0 else self.frames[name]
        if st is State.SLEEP:
            return self.frames["sleep"]
        if st is State.SURPRISED:
            return self._frame("surprised")
        if st is State.HAPPY:
            return self._frame("happy")
        if st is State.DIZZY:
            return self._frame("idle_1")          # 闭着眼、晕乎乎的样子
        return self.frames["dragged"]          # DRAG / FALL 都用“被拎起”那一帧

    def _paint_offset(self) -> tuple[float, float]:
        """返回绘制精灵时额外的 (dx, dy) 偏移（像素），全部由时间函数生成。"""
        st, t, k = self.state, self.state_t, self.scale
        if st is State.IDLE:                    # 缓慢呼吸：上下 ±1.6px
            return 0.0, math.sin(self.anim_t * 2.3) * 1.6 * k
        if st is State.WALK:                    # 每一步轻轻弹起
            return 0.0, -abs(math.sin(self.anim_t * 6.5 * math.pi)) * 2.4 * k
        if st is State.SLEEP:                   # 睡着时呼吸更慢更深
            return 0.0, math.sin(self.anim_t * 1.4) * 1.8 * k
        if st is State.SURPRISED:               # 先往上一跳，随后左右哆嗦着停下
            hop = -math.sin(t / 0.38 * math.pi) * 7.0 * k if t < 0.38 else 0.0
            shake = math.sin(t * 48.0) * 2.6 * k * max(0.0, 1.0 - t / 0.95)
            return shake, hop
        if st is State.HAPPY:                   # 开心地上下飘
            return math.sin(t * 5.0) * 2.0 * k, -abs(math.sin(t / 1.9 * math.pi)) * 5.0 * k
        if st is State.DRAG:                    # 被拎着晃来晃去
            return math.sin(t * 9.0) * 5.0 * k, math.sin(t * 9.0 + 1.0) * 2.0 * k
        return 0.0, 0.0

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.setRenderHint(QPainter.Antialiasing, True)
        self._paint_sprite(p)
        if self.state is State.DIZZY:
            self._draw_dizzy_stars(p)
        self._draw_particles(p)
        if self.state is State.SLEEP:
            self._draw_zzz(p)
        p.end()

    def _paint_sprite(self, p: QPainter) -> None:
        """画出精灵本体，并叠加拖拽倾斜、晕眩摇晃和落地挤压。"""
        w, h = self.width(), self.height()
        dx, dy = self._paint_offset()
        p.save()

        angle = self.tilt
        if self.state is State.DIZZY:           # 晕眩时左右摇晃，幅度逐渐收小
            fade = max(0.0, 1.0 - self.state_t / DIZZY_TIME * 0.45)
            angle += math.sin(self.state_t * 13.0) * 9.0 * fade
        if abs(angle) > 0.02:
            px, py = w * 0.5, h * 0.60
            p.translate(px, py)
            p.rotate(angle)
            p.translate(-px, -py)

        sq = self._squash_factor()
        if sq > 0.001:                          # 以脚底为基准：横向略胖、纵向略扁
            p.translate(w * 0.5, h)
            p.scale(1.0 + 0.12 * sq, 1.0 - 0.16 * sq)
            p.translate(-w * 0.5, -h)

        p.drawPixmap(QPointF(dx, dy), self._current_pixmap())
        p.restore()

    def _draw_dizzy_stars(self, p: QPainter) -> None:
        """晕眩时三颗小金星绕着脑袋转圈（近大远小、近亮远暗）。"""
        w, h, k = self.width(), self.height(), self.scale
        cx, cy = w * 0.5, h * 0.21
        rx, ry = w * 0.21, h * 0.045
        for i in range(3):
            ang = self.state_t * 5.4 + i * (2.0 * math.pi / 3.0)
            x = cx + rx * math.cos(ang)
            y = cy + ry * math.sin(ang)
            r_out = (7.4 + 2.0 * math.sin(ang)) * k
            alpha = max(0, min(255, int(170 + 80 * (0.5 + 0.5 * math.sin(ang)))))
            p.setPen(QPen(QColor(120, 86, 18, alpha), max(1.0, 1.1 * k)))
            p.setBrush(QColor(255, 214, 92, alpha))
            p.drawPath(_star_path(x, y, r_out, r_out * 0.46, rot=self.state_t * 2.2 + i))

    def _draw_particles(self, p: QPainter) -> None:
        """落地扬起的灰尘粒子：向外扩散、逐渐变大变淡。"""
        if not self._particles:
            return
        p.setPen(Qt.NoPen)
        for pt in self._particles:
            life_ratio = pt["age"] / pt["life"]
            alpha = int(170 * (1.0 - life_ratio) ** 1.4)
            if alpha <= 2:
                continue
            p.setBrush(QColor(148, 166, 200, alpha))
            r = pt["r"] * (1.0 + 0.8 * life_ratio)
            p.drawEllipse(QPointF(pt["x"], pt["y"]), r, r)

    def _draw_zzz(self, p: QPainter) -> None:
        """睡觉时在帽子右上方画三个往上飘、渐隐的 Z z z。"""
        w, h, k = self.width(), self.height(), self.scale
        for i in range(3):
            phase = (self.state_t * 0.42 + i / 3.0) % 1.0     # 每个 Z 的循环进度 0~1
            alpha = math.sin(phase * math.pi)                 # 淡入再淡出
            if alpha <= 0.04:
                continue
            size = (15.0 + 9.0 * phase) * k
            p.setFont(ui_font(size, bold=True))
            p.setPen(QColor(42, 61, 102, int(235 * alpha)))
            x = w * 0.70 + phase * 16.0 * k + math.sin(phase * 6.283 + i * 2.1) * 3.0 * k
            y = h * 0.36 - phase * 30.0 * k - i * 3.0 * k
            p.drawText(QPointF(x, y), "Z" if i % 2 == 0 else "z")

    # =====================================================================
    # 十、鼠标交互：点、双击、拖、滚轮、右键菜单
    # =====================================================================
    def _is_on_character(self, pos: QPointF) -> bool:
        """透明度命中检测：点在透明区域不算点到她（避免点到空气也有反应）。"""
        pm = self._current_pixmap()
        x, y = int(pos.x()), int(pos.y())
        if 0 <= x < pm.width() and 0 <= y < pm.height():
            return pm.toImage().pixelColor(x, y).alpha() > 24
        return False

    def mousePressEvent(self, e) -> None:
        self._press_ok = False
        if e.button() != Qt.LeftButton or not self._is_on_character(e.position()):
            e.ignore()
            return
        self._press_ok = True
        if self._click_timer.isActive():
            self._click_timer.stop()
            self._pending_click = False
        self._press_global = e.globalPosition().toPoint()
        self._press_win = self.pos()
        self._dragging = False
        self._drag_vx = 0.0
        self._last_move_t = time.perf_counter()
        self._last_gx = float(self._press_global.x())
        self._vel_samples = [(time.perf_counter(), QPoint(self.pos()))]
        self.setCursor(Qt.ClosedHandCursor)
        e.accept()

    def mouseMoveEvent(self, e) -> None:
        if not (e.buttons() & Qt.LeftButton):
            return
        cur = e.globalPosition().toPoint()
        delta = cur - self._press_global
        # 移动超过 6px 才认定为“拖拽”，否则仍然可能是一次点击
        if not self._dragging and delta.manhattanLength() > 6:
            self._dragging = True
            if self._pending_click:
                self._click_timer.stop()
                self._pending_click = False
            self.quiet_t = 0.0
            self._reset_chat_timer()
            self.stat_drag += 1
            self._save_settings()
            self._set_state(State.DRAG)
            now = time.perf_counter()
            if now - self._last_drag_line > 6.0:        # 台词别刷屏
                self._last_drag_line = now
                self.say(random.choice(DRAG_LINES))
        if self._dragging:
            now = time.perf_counter()
            self.move(self._press_win + delta)
            # 平滑估算水平速度，用来驱动身体倾斜
            dt_m = now - self._last_move_t
            if dt_m > 0.001:
                inst_vx = max(-1600.0, min(1600.0, (cur.x() - self._last_gx) / dt_m))
                self._drag_vx = self._drag_vx * 0.7 + inst_vx * 0.3
            self._last_move_t = now
            self._last_gx = float(cur.x())
            self._vel_samples.append((now, QPoint(self.pos())))
            # 只保留最近 0.12 秒的轨迹样本，用来估算松手瞬间的速度
            self._vel_samples = [s for s in self._vel_samples if now - s[0] <= 0.12]
        e.accept()

    def mouseReleaseEvent(self, e) -> None:
        if e.button() != Qt.LeftButton:
            return
        self.setCursor(Qt.ArrowCursor if self.click_through else Qt.PointingHandCursor)
        if self._suppress_release:                      # 双击流程收尾的松手：不当作单击
            self._suppress_release = False
            e.accept()
            return
        if self._dragging:                              # 拖拽结束 → 进入自由落体
            self._dragging = False
            now = time.perf_counter()
            vx = vy = 0.0
            samples = [s for s in self._vel_samples if now - s[0] <= 0.12]
            if len(samples) >= 2:
                (t0, p0), (t1, p1) = samples[0], samples[-1]
                span = max(t1 - t0, 0.001)
                vx = (p1.x() - p0.x()) / span
                vy = (p1.y() - p0.y()) / span
            self.vx = max(-1800.0, min(1800.0, vx)) * 0.8   # 惯性别太夸张，稍微收一点
            self.vy = max(-1400.0, min(1400.0, vy)) * 0.6
            self._drag_vx = 0.0
            self._set_state(State.FALL)
            self._press_ok = False
            e.accept()
            return
        if self._press_ok and self._is_on_character(e.position()):
            # 延迟 0.2s 再响应单击：如果随后来了双击，就取消单击、只执行“摸头”
            self._pending_click = True
            self._click_timer.start(200)
        self._press_ok = False
        e.accept()

    def mouseDoubleClickEvent(self, e) -> None:
        # 注意：双击事件本身替代了第二次按下，所以这里不看 _press_ok，只看落点
        if e.button() == Qt.LeftButton and self._is_on_character(e.position()):
            self._click_timer.stop()
            self._pending_click = False
            self._dragging = False
            self._press_ok = False
            self._suppress_release = True
            self._on_pet()
            e.accept()

    def wheelEvent(self, e) -> None:
        """滚轮缩放：每格 5%。"""
        d = e.angleDelta().y()
        if d:
            self.set_scale(self.scale + (0.05 if d > 0 else -0.05))
            e.accept()

    def contextMenuEvent(self, e) -> None:
        """右键菜单：弹出菜单（菜单内容由 _build_menu 组装，方便单独测试/复用）。"""
        menu = self._build_menu()
        menu.exec(e.globalPos())

    def _build_menu(self) -> QMenu:
        """组装右键菜单：所有常用功能都在这里。"""
        self._last_cursor = QCursor.pos()
        self._cursor_idle = 0.0
        self.quiet_t = 0.0
        menu = QMenu(self)
        menu.setStyleSheet(MENU_QSS)

        act_talk = menu.addAction("让她说句话")
        act_talk.triggered.connect(lambda: self.say(self._pick_talk(), force=True))
        act_pet = menu.addAction("摸摸头")
        act_pet.triggered.connect(self._on_pet)

        if self.state is State.SLEEP:
            act_sleep = menu.addAction("叫醒她")
            act_sleep.triggered.connect(self._wake_up)
        else:
            act_sleep = menu.addAction("哄她睡一会儿")
            act_sleep.triggered.connect(self._go_to_sleep)
        menu.addSeparator()

        self._add_focus_actions(menu)
        self._add_reminder_actions(menu)
        menu.addSeparator()

        act_walk = menu.addAction("自由走动")
        act_walk.setCheckable(True)
        act_walk.setChecked(self.auto_walk)
        act_walk.toggled.connect(self._set_auto_walk)

        act_chat = menu.addAction("偶尔自言自语")
        act_chat.setCheckable(True)
        act_chat.setChecked(self.idle_chat)
        act_chat.toggled.connect(self._set_idle_chat)

        act_through = menu.addAction("鼠标穿透（点不到她）")
        act_through.setCheckable(True)
        act_through.setChecked(self.click_through)
        act_through.toggled.connect(self._set_click_through)

        # 大小档位（互斥单选）
        size_menu = menu.addMenu("大小")
        size_menu.setStyleSheet(MENU_QSS)
        group = QActionGroup(size_menu)
        group.setExclusive(True)
        for label, val in SCALE_PRESET:
            act = size_menu.addAction(f"{label}（{int(val * 100)}%）")
            act.setCheckable(True)
            act.setChecked(abs(self.scale - val) < 0.03)
            act.triggered.connect(lambda _=False, v=val: self.set_scale(v))
            group.addAction(act)

        act_top = menu.addAction("始终置顶")
        act_top.setCheckable(True)
        act_top.setChecked(self.topmost)
        act_top.toggled.connect(self._set_topmost)

        if sys.platform == "win32":
            act_fs = menu.addAction("全屏应用时自动避让")
            act_fs.setCheckable(True)
            act_fs.setChecked(self.auto_hide_fs)
            act_fs.toggled.connect(self._set_auto_hide_fs)

        act_home = menu.addAction("回到屏幕底部")
        act_home.triggered.connect(self._reset_position)

        if sys.platform == "win32":
            act_auto = menu.addAction("开机自启")
            act_auto.setCheckable(True)
            act_auto.setChecked(windows_autostart_enabled())
            act_auto.toggled.connect(self._set_autostart)

        menu.addSeparator()

        act_check = menu.addAction("检查更新…")
        act_check.triggered.connect(lambda: self._check_update(False))
        act_upd_auto = menu.addAction("启动时自动检查更新")
        act_upd_auto.setCheckable(True)
        act_upd_auto.setChecked(self.update_auto)
        act_upd_auto.toggled.connect(self._set_auto_update)

        act_about = menu.addAction("关于")
        act_about.triggered.connect(self._show_about)
        act_quit = menu.addAction("退出")
        act_quit.triggered.connect(self._quit)
        return menu

    def _add_focus_actions(self, parent_menu: QMenu) -> None:
        """往菜单里加“专注计时”子菜单（右键菜单与托盘菜单共用）。"""
        focus_menu = parent_menu.addMenu("专注计时")
        focus_menu.setStyleSheet(MENU_QSS)
        for label, mode, minutes in FOCUS_PRESETS:
            act = focus_menu.addAction(label)
            act.triggered.connect(lambda _=False, m=mode, mins=minutes: self._start_focus(m, mins))
        act_custom = focus_menu.addAction("自定义时长…")
        act_custom.triggered.connect(self._ask_custom_focus)
        focus_menu.addSeparator()
        act_stop = focus_menu.addAction("结束计时")
        act_stop.setEnabled(self.focus_mode is not None)
        act_stop.triggered.connect(lambda: self._stop_focus(True))
        if self.focus_mode:
            left = max(0.0, self.focus_left)
            mm, ss = divmod(int(math.ceil(left)), 60)
            info = focus_menu.addAction(f"{FOCUS_LABEL[self.focus_mode]}中 · 剩余 {mm:02d}:{ss:02d}")
            info.setEnabled(False)

    def _add_reminder_actions(self, parent_menu: QMenu) -> None:
        """往菜单里加“提醒”子菜单。"""
        rem_menu = parent_menu.addMenu("提醒")
        rem_menu.setStyleSheet(MENU_QSS)
        act_add = rem_menu.addAction("添加定时提醒…")
        act_add.triggered.connect(self._ask_add_reminder)
        manage_label = f"管理提醒（{len(self.reminders)}）" if self.reminders else "管理提醒"
        act_manage = rem_menu.addAction(manage_label)
        act_manage.triggered.connect(self._open_reminders)
        rem_menu.addSeparator()
        act_chime = rem_menu.addAction("整点报时（8:00–23:00）")
        act_chime.setCheckable(True)
        act_chime.setChecked(self.hour_chime)
        act_chime.toggled.connect(self._set_hour_chime)

    # =====================================================================
    # 十一、菜单动作
    # =====================================================================
    def set_scale(self, s: float) -> None:
        """改变缩放比例，同时保持“脚底中心”位置不动（原地变大变小）。"""
        s = round(max(MIN_SCALE, min(MAX_SCALE, float(s))), 2)
        if abs(s - self.scale) < 1e-6:
            return
        center_x = self.x() + self.width() // 2
        bottom_y = self.y() + self.height()
        self.scale = s
        self._rebuild_pixmaps()
        self.resize(self.frames["idle_0"].width(), self.frames["idle_0"].height())
        x = self._clamp_x(center_x - self.width() // 2)
        y = bottom_y - self.height() + 1
        self.move(x, y)
        if self.state not in (State.DRAG, State.FALL):
            self.move(self.x(), self._ground_top())
        self._save_settings()

    def _set_auto_walk(self, on: bool) -> None:
        self.auto_walk = bool(on)
        self._save_settings()

    def _set_idle_chat(self, on: bool) -> None:
        self.idle_chat = bool(on)
        if self.idle_chat:
            self._reset_chat_timer()
        self._save_settings()

    def _set_hour_chime(self, on: bool) -> None:
        self.hour_chime = bool(on)
        self._save_settings()

    def _set_auto_hide_fs(self, on: bool) -> None:
        self.auto_hide_fs = bool(on)
        self._fs_poll_t = 0.0
        self._save_settings()
        if not self.auto_hide_fs and self._auto_hidden:
            self._auto_hidden = False
            if not self._user_hidden:
                self.show()
                self.raise_()

    def _set_autostart(self, on: bool) -> None:
        """切换开机自启；失败时弹窗并恢复勾选状态。"""
        if set_windows_autostart(bool(on)):
            return
        QMessageBox.warning(None, "开机自启", "设置开机自启失败，请检查系统权限后再试。")
        act = self.sender()
        if act is not None:
            act.blockSignals(True)
            act.setChecked(not bool(on))
            act.blockSignals(False)

    def _set_click_through(self, on: bool) -> None:
        """切换鼠标穿透：开启后鼠标点击会直接穿过她落到后面的窗口，需从托盘菜单关闭。"""
        on = bool(on)
        if on == self.click_through:
            return
        self.click_through = on
        visible = self.isVisible()
        self._dragging = False
        self._press_ok = False
        self._apply_window_flags()
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        if visible:
            self.show()
        self.setCursor(Qt.ArrowCursor if on else Qt.PointingHandCursor)
        self._sync_opacity()
        if on and self.state is State.DRAG:
            self._set_state(State.IDLE)
        self._save_settings()
        self._update_tray_tooltip()

    def _set_topmost(self, on: bool) -> None:
        """切换置顶。改窗口标志后需要重新 show 一次才会生效。"""
        self.topmost = bool(on)
        visible = self.isVisible()
        self._apply_window_flags()
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        if visible:
            self.show()
        self._sync_opacity()
        self._save_settings()

    def _reset_position(self) -> None:
        """回到主屏底部正中间。"""
        ag = QGuiApplication.primaryScreen().availableGeometry()
        self.move(ag.center().x() - self.width() // 2, ag.bottom() - self.height() + 1)
        if self.state not in (State.DRAG, State.FALL):
            self._set_state(State.IDLE)
        self._save_settings()

    def _show_about(self) -> None:
        lines = [
            f"已陪伴你 {self._companion_days()} 天 · 被戳 {self.stat_poke} 次 · 被摸头 {self.stat_pet} 次",
            f"被拎起 {self.stat_drag} 次 · 专注 {self.stat_focus} 次",
        ]
        AboutDialog(lines).exec()

    def _companion_days(self) -> int:
        try:
            return max(1, (date.today() - date.fromisoformat(self.first_use)).days + 1)
        except ValueError:
            return 1

    # =====================================================================
    # 自动更新：检查 → 提示 → 下载 → 由新 exe 替换旧 exe 并重启
    # =====================================================================
    def _set_auto_update(self, on: bool) -> None:
        self.update_auto = bool(on)
        self._save_settings()

    def _auto_check_update(self) -> None:
        """启动后静默检查更新：开了开关、距上次检查超过间隔才查。"""
        if os.environ.get("MSPET_NO_UPDATE_CHECK") == "1":
            return
        if not self.update_auto or self._update_busy:
            return
        if time.time() - self._update_last_check < UPDATE_CHECK_INTERVAL:
            return
        self._check_update(silent=True)

    def _check_update(self, silent: bool = False) -> None:
        if self._update_busy:
            if not silent:
                self.say("别急，我正在确认版本呢……", force=True)
            return
        self._update_busy = True
        self._update_last_check = time.time()
        self._save_settings()
        if not silent:
            self.quiet_t = 0.0
            self.say("我去看看有没有新版本……", force=True)
        t = UpdateCheckThread(self)
        self._check_thread = t
        t.found.connect(lambda info, s=silent: self._on_update_found(info, s))
        t.failed.connect(lambda msg, s=silent: self._on_update_check_failed(msg, s))
        t.finished.connect(lambda th=t: self._forget_check_thread(th))
        t.start()

    def _forget_check_thread(self, th: QThread) -> None:
        if self._check_thread is th:
            self._check_thread = None

    def _on_update_found(self, info: UpdateInfo, silent: bool) -> None:
        self._update_busy = False
        if not version_is_newer(info.version, VERSION):
            _update_log(f"ui: up-to-date local={VERSION} latest={info.version}")
            if not silent:
                NoticeDialog("检查更新", f"已经是最新版本啦（v{VERSION}）。").exec()
            return
        _update_log(f"ui: newer version v{info.version} available")
        if silent:
            if info.version == self.update_skip:
                return
            if self._auto_hidden or self._user_hidden or not self.isVisible():
                self._notify("发现新版本 v" + info.version, "右键桌宠 →「检查更新…」即可升级。")
                return
        self._prompt_update(info, silent)

    def _on_update_check_failed(self, msg: str, silent: bool) -> None:
        self._update_busy = False
        _update_log(f"ui: check failed {msg}")
        if silent:
            return
        NoticeDialog(
            "检查更新失败",
            f"没能获取到最新版本信息：\n{msg}\n\n可以稍后再试，或直接打开发布页手动下载新版。",
            link_text="打开发布页",
            link_url=UPDATE_RELEASE_PAGE,
        ).exec()

    def _open_release_page(self, url: str = "") -> None:
        self.quiet_t = 0.0
        QDesktopServices.openUrl(QUrl(url or UPDATE_RELEASE_PAGE))

    def _prompt_update(self, info: UpdateInfo, silent: bool) -> None:
        can_auto = bool(getattr(sys, "frozen", False)) and sys.platform == "win32"
        dlg = UpdateDialog(info, can_auto)
        dlg.exec()
        choice = dlg.choice
        if choice == "manual":
            self._open_release_page(info.html_url)
            return
        if choice != "update":
            if silent:
                # 自动检查时点了“稍后再说”：这个版本不再主动打扰，直到出现更新的版本
                self.update_skip = info.version
                self._save_settings()
            return
        if not can_auto or not info.download_url:
            self._open_release_page(info.html_url)
            return
        target = Path(sys.executable).resolve()
        if not _dir_writable(target.parent):
            NoticeDialog(
                "无法自动更新",
                "桌宠所在的文件夹没有写入权限（可能放在 Program Files 等受保护位置）。\n"
                "请把 exe 移到普通文件夹后再更新，或打开发布页手动下载新版替换。",
                link_text="打开发布页",
                link_url=info.html_url or UPDATE_RELEASE_PAGE,
            ).exec()
            return
        dest = app_data_dir() / "update" / f"MsStrangerPet-{info.version}.exe"
        dld = DownloadDialog(info, dest)
        ok = dld.exec() == QDialog.Accepted
        downloaded = dld.downloaded
        if ok and downloaded:
            self._apply_downloaded_update(Path(downloaded))

    def _apply_downloaded_update(self, new_exe: Path) -> None:
        """启动“更新器”（刚下载的新 exe），然后自己退出，让它替换并重启。"""
        target = Path(sys.executable).resolve()
        try:
            subprocess.Popen(
                [str(new_exe), UPDATER_FLAG, "--pid", str(os.getpid()), "--target", str(target)],
                cwd=str(new_exe.parent),
                close_fds=True,
            )
        except OSError as e:
            _update_log(f"ui: spawn updater failed {e!r}")
            self.say("更新程序没能启动……稍后再试试吧。", force=True)
            return
        _update_log("ui: updater spawned, quitting old version")
        self.quiet_t = 0.0
        QTimer.singleShot(250, self, self._quit)

    def _consume_update_markers(self) -> None:
        """启动后处理更新器留下的标记：更新完成 → 冒个泡；更新失败 → 说明原因。"""
        data_dir = app_data_dir()
        done = data_dir / "updated_to.txt"
        err = data_dir / "update_error.txt"
        if done.is_file():
            ver = ""
            try:
                ver = done.read_text(encoding="utf-8").strip() or VERSION
                done.unlink()
            except OSError:
                pass
            if ver:
                self.quiet_t = 0.0
                self.say(random.choice(UPDATE_DONE_LINES).format(ver=ver), force=True)
                self._notify("无名者 · 桌宠", f"已更新到 v{ver}")
                return
        if err.is_file():
            msg = ""
            try:
                msg = err.read_text(encoding="utf-8").strip()
                err.unlink()
            except OSError:
                pass
            if msg:
                NoticeDialog(
                    "自动更新没有完成",
                    f"上次自动更新没能成功：\n{msg}\n\n旧版本还在，你的设置也没有丢。"
                    "可以打开发布页手动下载新版，覆盖旧文件后重启即可。",
                    link_text="打开发布页",
                    link_url=UPDATE_RELEASE_PAGE,
                ).exec()

    def _quit(self) -> None:
        self._quitting = True
        self._save_settings()
        th = self._check_thread
        if th is not None and th.isRunning():
            th.wait(1200)          # 别在线程还没结束时就把程序关了
        QApplication.instance().quit()

    # =====================================================================
    # 十二、对话气泡
    # =====================================================================
    def say(self, text: str, force: bool = False) -> None:
        """显示一句话。force=False 时如果气泡上还有字就不打断；桌宠不可见时不显示气泡。"""
        if self._auto_hidden or not self.isVisible():
            return
        if not force and self.bubble.isVisible():
            return
        self.bubble.show_text(text, self)

    # =====================================================================
    # 十三、系统托盘
    # =====================================================================
    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(QIcon(str(ASSET_DIR / "tray_icon.png")), self)
        menu = QMenu()
        menu.setStyleSheet(MENU_QSS)
        menu.aboutToShow.connect(self._rebuild_tray_menu)
        tray.setContextMenu(menu)
        self._tray_menu = menu
        tray.activated.connect(self._on_tray_activated)
        self._rebuild_tray_menu()
        tray.show()
        self.tray = tray
        self._last_tip = ""
        self._update_tray_tooltip()

    def _rebuild_tray_menu(self) -> None:
        """每次打开托盘菜单前重建，保证勾选状态和专注进度是最新的。"""
        menu = self._tray_menu
        if menu is None:
            return
        menu.clear()
        menu.addAction("显示 / 隐藏").triggered.connect(self._toggle_visible)
        menu.addAction("让她说句话").triggered.connect(lambda: self.say(self._pick_talk(), force=True))
        menu.addAction("摸摸头").triggered.connect(self._on_pet)
        menu.addSeparator()
        self._add_focus_actions(menu)
        menu.addSeparator()
        act_through = menu.addAction("鼠标穿透（点不到她）")
        act_through.setCheckable(True)
        act_through.setChecked(self.click_through)
        act_through.toggled.connect(self._set_click_through)
        menu.addSeparator()
        menu.addAction("检查更新…").triggered.connect(lambda: self._check_update(False))
        menu.addAction("退出").triggered.connect(self._quit)

    def _update_tray_tooltip(self) -> None:
        if self.tray is None:
            return
        if self.focus_mode:
            left = max(0.0, self.focus_left)
            mm, ss = divmod(int(math.ceil(left)), 60)
            tip = f"无名者 · 桌宠\n{FOCUS_LABEL[self.focus_mode]}剩余 {mm:02d}:{ss:02d}"
        elif self.click_through:
            tip = "无名者 · 桌宠\n鼠标穿透中（在托盘菜单里可关闭）"
        else:
            tip = "无名者 · 桌宠\n左键单击显示/隐藏"
        if tip != self._last_tip:
            self._last_tip = tip
            self.tray.setToolTip(tip)

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self._toggle_visible()

    def _toggle_visible(self) -> None:
        if self.isVisible() and not self._auto_hidden:
            self._user_hidden = True
            self.hide()
            self.bubble.hide()
            self.chip.hide()
            self._update_tray_tooltip()
        else:
            self._user_hidden = False
            if not self._auto_hidden:
                self.show()
                self._sync_opacity()
                self.raise_()
            self._update_tray_tooltip()

    # =====================================================================
    # 十四、偏好读写与窗口关闭
    # =====================================================================
    def _load_float(self, key: str, default: float, lo: float, hi: float) -> float:
        try:
            v = float(self.settings.value(key, default))
        except (TypeError, ValueError):
            v = default
        return max(lo, min(hi, v))

    def _load_int(self, key: str, default: int) -> int:
        try:
            return max(0, int(self.settings.value(key, default)))
        except (TypeError, ValueError):
            return default

    def _load_bool(self, key: str, default: bool) -> bool:
        v = self.settings.value(key, default)
        if isinstance(v, bool):
            return v
        return str(v).lower() in ("1", "true", "yes")

    def _load_reminders(self) -> list[dict]:
        """从设置里读回定时提醒列表；数据损坏时安全回退为空列表。"""
        raw = self.settings.value("reminders", "")
        try:
            data = json.loads(raw) if raw else []
        except (TypeError, ValueError):
            data = []
        out: list[dict] = []
        if isinstance(data, list):
            for item in data:
                if not (isinstance(item, dict) and isinstance(item.get("time"), str) and isinstance(item.get("text"), str)):
                    continue
                t = item["time"].strip()
                if len(t) == 5 and t[2] == ":" and t.replace(":", "").isdigit():
                    out.append({"time": t, "text": item["text"][:60]})
        return out

    def _load_first_use(self) -> str:
        raw = str(self.settings.value("first_use", "") or "")
        try:
            date.fromisoformat(raw)
            return raw
        except ValueError:
            today = date.today().isoformat()
            self.settings.setValue("first_use", today)
            return today

    def _save_settings(self) -> None:
        self.settings.setValue("scale", self.scale)
        self.settings.setValue("topmost", self.topmost)
        self.settings.setValue("auto_walk", self.auto_walk)
        self.settings.setValue("click_through", self.click_through)
        self.settings.setValue("idle_chat", self.idle_chat)
        self.settings.setValue("auto_hide_fs", self.auto_hide_fs)
        self.settings.setValue("hour_chime", self.hour_chime)
        self.settings.setValue("reminders", json.dumps(self.reminders, ensure_ascii=False))
        self.settings.setValue("first_use", self.first_use)
        self.settings.setValue("stat_poke", self.stat_poke)
        self.settings.setValue("stat_pet", self.stat_pet)
        self.settings.setValue("stat_drag", self.stat_drag)
        self.settings.setValue("stat_focus", self.stat_focus)
        self.settings.setValue("update_auto", self.update_auto)
        self.settings.setValue("update_skip_version", self.update_skip)
        self.settings.setValue("update_last_check", self._update_last_check)
        self.settings.setValue("pos_x", self.x())
        try:
            scr = QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()
            if scr is not None:
                self.settings.setValue("screen", scr.name())
        except Exception:
            pass

    def closeEvent(self, e) -> None:
        # Alt+F4 / 点关闭：有托盘时缩回托盘，没有托盘才真正退出
        if self.tray is not None and not self._quitting:
            self._user_hidden = True
            self.hide()
            self.bubble.hide()
            self.chip.hide()
            e.ignore()
            return
        self._save_settings()
        e.accept()


# ---------------------------------------------------------------------------
# 程序入口
# ---------------------------------------------------------------------------
def main() -> int:
    # 以更新器身份启动：等旧桌宠退出 → 用自己替换旧 exe → 重启（不创建任何界面）
    if UPDATER_FLAG in sys.argv:
        return run_updater(sys.argv)
    app = QApplication(sys.argv)
    app.setApplicationDisplayName("无名者 · 桌宠")
    app.setQuitOnLastWindowClosed(False)      # 窗口隐藏后程序仍驻留托盘
    pet = DesktopPet()
    app.aboutToQuit.connect(pet._save_settings)
    pet.show()
    pet.raise_()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
