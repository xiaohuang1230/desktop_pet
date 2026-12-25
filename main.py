#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
无名者 · 桌宠（Ms. Stranger Desktop Pet）
========================================
《重返未来：1999》角色「无名者（Ms. Stranger）」同人桌宠，基于 PySide6。

核心功能（全部集成在 DesktopPet 一个类里）：
  · 透明无边框、始终置顶的桌面窗口，稳稳站在任务栏上沿
  · 精灵帧动画：待机呼吸 / 自动眨眼 / 左右行走 / 坐着打瞌睡(Zzz) / 受惊 / 开心 / 被拎起
  · 状态机 AI：待机一阵后会自己散步、偶尔开心一下、长时间没人理就犯困睡觉
  · 完整鼠标交互：单击戳一戳、双击摸摸头、按住拖拽、松手后受重力落地并弹跳
  · 对话气泡：按角色口吻随机说话，自动避开屏幕边缘、自动消失
  · 右键菜单：说句话 / 摸头 / 哄睡与叫醒 / 自由走动开关 / 大小 / 置顶 / 回到屏幕底部 / 关于 / 退出
  · 系统托盘常驻、滚轮无级缩放、位置与偏好自动记忆（QSettings）

运行方式：
    pip install -r requirements.txt
    python main.py
"""

from __future__ import annotations

import math
import random
import sys
import time
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import (
    QActionGroup,
    QColor,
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
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
    QWidget,
)

# ---------------------------------------------------------------------------
# 常量配置：想微调桌宠的手感，改这里就够了
# ---------------------------------------------------------------------------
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

POKE_LINES = [
    "呀……！淑女可是不经吓的。",
    "这样突然碰一位女士，可不怎么绅士哦。",
    "嗯？找我有事吗，还是只是手闲？",
    "再戳的话……我可要念咒语了。",
    "唔……被你看穿了？",
    "这位先生／小姐，请注意你的手指。",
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

SLEEPY_LINE = "呼啊……有点困了，稍微眯一会儿……"
WAKE_LINES = [
    "唔……我睡着了吗？刚刚梦到好多蝴蝶……",
    "嗯…？我才没有打瞌睡，只是在闭目养神。",
]
WAKE_UP_LINE = "唔…睡了个好觉。"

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
# 桌宠本体：一个类管完窗口、动画、状态机、物理、交互、托盘、设置
# ---------------------------------------------------------------------------
class DesktopPet(QWidget):

    def __init__(self) -> None:
        super().__init__(None)
        self.settings = QSettings("MsStrangerPet", "DesktopPet")

        # ---------- 1. 读取上次保存的偏好 ----------
        self.scale: float = self._load_float("scale", 1.0, MIN_SCALE, MAX_SCALE)
        self.topmost: bool = self._load_bool("topmost", True)
        self.auto_walk: bool = self._load_bool("auto_walk", True)
        self._quitting = False

        # ---------- 2. 准备窗口：透明、无边框、置顶、不进任务栏、不抢焦点 ----------
        self._apply_window_flags()
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow, True)
        self.setWindowTitle("无名者 · 桌宠")
        self.setCursor(Qt.PointingHandCursor)
        self.setWindowIcon(QIcon(str(ASSET_DIR / "tray_icon.png")))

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

        # ---------- 5. 气泡、初始位置、主循环定时器 ----------
        self.resize(self.frames["idle_0"].width(), self.frames["idle_0"].height())
        self.bubble = SpeechBubble()
        self._place_initially()
        self._last_time = time.perf_counter()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(TICK_MS)

        # ---------- 6. 系统托盘（可用才创建） ----------
        self.tray: QSystemTrayIcon | None = None
        self._setup_tray()

        # 打个招呼
        QTimer.singleShot(700, lambda: self.say(random.choice(GREETING_LINES), force=True))

    # =====================================================================
    # 一、窗口与几何
    # =====================================================================
    def _apply_window_flags(self) -> None:
        """透明无边框 + 工具窗口（不进任务栏）+ 不抢焦点 +（可选）始终置顶。"""
        flags = Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        if self.topmost:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)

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
        """恢复上次的位置；没有记录就放在主屏底部正中间。"""
        scr = QGuiApplication.primaryScreen()
        ag = scr.availableGeometry()
        saved_x = self.settings.value("pos_x", None)
        x = int(saved_x) if saved_x is not None else ag.center().x() - self.width() // 2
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
        self._set_state(State.SURPRISED)
        self.say(random.choice(WAKE_LINES))

    def _on_click(self) -> None:
        """左键单击（延迟 0.2s 执行，好给双击留出判断时间）。"""
        self._pending_click = False
        if self.state is State.SLEEP:
            self._wake_up()
            return
        if self.state in (State.DRAG, State.FALL):
            return
        self.quiet_t = 0.0
        self._set_state(State.SURPRISED)
        self.say(random.choice(POKE_LINES))

    def _on_pet(self) -> None:
        """双击 = 摸摸头。"""
        if self.state in (State.DRAG, State.FALL):
            return
        self.quiet_t = 0.0
        self._set_state(State.HAPPY)
        self.say(random.choice(HAPPY_LINES))

    # =====================================================================
    # 三、主循环：每个 tick 根据状态推进动画与物理
    # =====================================================================
    def _tick(self) -> None:
        now = time.perf_counter()
        dt = min(max(now - self._last_time, 0.0), 0.1)   # 卡顿/休眠唤醒时限制最大步长，防止“瞬移”
        self._last_time = now
        self.state_t += dt
        self.anim_t += dt
        if self.state not in (State.DRAG, State.FALL):
            self.quiet_t += dt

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
        elif st is State.FALL:
            self._tick_fall(dt)
        # DRAG 状态的位移由鼠标事件直接驱动，这里不需要做什么

        self.update()                                    # 触发重绘
        if self.bubble.isVisible():
            self.bubble.anchor_to(self)                  # 气泡跟着桌宠走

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
            if self.vy > 620.0 * max(0.8, self.scale):   # 摔得够重 → 弹一下再落地
                self.vy = -self.vy * 0.33
                self.vx *= 0.5
            else:                                        # 稳稳落地
                self.move(int(self.fx), int(self.fy))
                self._set_state(State.IDLE)
                if self._fall_height > 110.0 * self.scale:   # 被拎得够高才吐槽一句
                    self.say(random.choice(LAND_LINES))
                return
        self.move(int(self.fx), int(self.fy))

    # =====================================================================
    # 四、绘制：当前帧 + 程序化的“小动作”（呼吸、颠步、弹跳、抖动、Zzz）
    # =====================================================================
    def _current_pixmap(self) -> QPixmap:
        st = self.state
        if st is State.IDLE:
            return self.frames["idle_1"] if self.blink_left > 0 else self.frames["idle_0"]
        if st is State.WALK:
            name = "walk_0" if int(self.anim_t * 6.5) % 2 == 0 else "walk_1"
            return self.frames_flip[name] if self.direction < 0 else self.frames[name]
        if st is State.SLEEP:
            return self.frames["sleep"]
        if st is State.SURPRISED:
            return self.frames["surprised"]
        if st is State.HAPPY:
            return self.frames["happy"]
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
        dx, dy = self._paint_offset()
        p.drawPixmap(QPointF(dx, dy), self._current_pixmap())
        if self.state is State.SLEEP:
            self._draw_zzz(p)
        p.end()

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
    # 五、鼠标交互：点、双击、拖、滚轮、右键菜单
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
            self._set_state(State.DRAG)
            now = time.perf_counter()
            if now - self._last_drag_line > 6.0:        # 台词别刷屏
                self._last_drag_line = now
                self.say(random.choice(DRAG_LINES))
        if self._dragging:
            self.move(self._press_win + delta)
            now = time.perf_counter()
            self._vel_samples.append((now, QPoint(self.pos())))
            # 只保留最近 0.12 秒的轨迹样本，用来估算松手瞬间的速度
            self._vel_samples = [s for s in self._vel_samples if now - s[0] <= 0.12]
        e.accept()

    def mouseReleaseEvent(self, e) -> None:
        if e.button() != Qt.LeftButton:
            return
        self.setCursor(Qt.PointingHandCursor)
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
        self.quiet_t = 0.0
        menu = QMenu(self)
        menu.setStyleSheet(MENU_QSS)

        act_talk = menu.addAction("让她说句话")
        act_talk.triggered.connect(lambda: self.say(random.choice(TALK_LINES), force=True))
        act_pet = menu.addAction("摸摸头")
        act_pet.triggered.connect(self._on_pet)

        if self.state is State.SLEEP:
            act_sleep = menu.addAction("叫醒她")
            act_sleep.triggered.connect(self._wake_up)
        else:
            act_sleep = menu.addAction("哄她睡一会儿")
            act_sleep.triggered.connect(lambda: (setattr(self, "quiet_t", SLEEP_AFTER + 1.0), self._set_state(State.SLEEP)))
        menu.addSeparator()

        act_walk = menu.addAction("自由走动")
        act_walk.setCheckable(True)
        act_walk.setChecked(self.auto_walk)
        act_walk.toggled.connect(self._set_auto_walk)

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

        act_home = menu.addAction("回到屏幕底部")
        act_home.triggered.connect(self._reset_position)
        menu.addSeparator()

        act_about = menu.addAction("关于")
        act_about.triggered.connect(self._show_about)
        act_quit = menu.addAction("退出")
        act_quit.triggered.connect(self._quit)
        return menu

    # =====================================================================
    # 六、菜单动作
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

    def _set_topmost(self, on: bool) -> None:
        """切换置顶。改窗口标志后需要重新 show 一次才会生效。"""
        self.topmost = bool(on)
        visible = self.isVisible()
        self._apply_window_flags()
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        if visible:
            self.show()

    def _reset_position(self) -> None:
        """回到主屏底部正中间。"""
        ag = QGuiApplication.primaryScreen().availableGeometry()
        self.move(ag.center().x() - self.width() // 2, ag.bottom() - self.height() + 1)
        self._save_settings()

    def _show_about(self) -> None:
        QMessageBox.information(
            None,
            "关于 · 无名者桌宠",
            "无名者 · 桌宠  v1.0\n"
            "——「这不是我们第一次见面了，但请容我重新自我介绍——无名者。」\n\n"
            "操作说明：\n"
            "· 左键单击：戳一戳        · 左键双击：摸摸头\n"
            "· 按住拖动：松手会自由落体 · 滚轮：缩放大小\n"
            "· 右键：更多选项          · 托盘图标：显示/隐藏、退出\n\n"
            "本作为《重返未来：1999》角色「无名者（Ms. Stranger）」的\n"
            "非商业同人二创，角色与设定版权归原作权利方所有，请勿商用。",
        )

    def _quit(self) -> None:
        self._quitting = True
        self._save_settings()
        QApplication.instance().quit()

    # =====================================================================
    # 七、对话气泡
    # =====================================================================
    def say(self, text: str, force: bool = False) -> None:
        """显示一句话。force=False 时如果气泡上还有字就不打断（避免睡觉台词盖掉点击台词）。"""
        if not force and self.bubble.isVisible():
            return
        self.bubble.show_text(text, self)

    # =====================================================================
    # 八、系统托盘
    # =====================================================================
    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(QIcon(str(ASSET_DIR / "tray_icon.png")), self)
        tray.setToolTip("无名者 · 桌宠\n左键单击显示/隐藏")
        menu = QMenu()
        menu.setStyleSheet(MENU_QSS)
        menu.addAction("显示 / 隐藏").triggered.connect(self._toggle_visible)
        menu.addAction("让她说句话").triggered.connect(lambda: self.say(random.choice(TALK_LINES), force=True))
        menu.addAction("摸摸头").triggered.connect(self._on_pet)
        menu.addSeparator()
        menu.addAction("退出").triggered.connect(self._quit)
        tray.setContextMenu(menu)
        self._tray_menu = menu          # 必须持有引用，否则 Python 垃圾回收会连菜单一起删掉
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self.tray = tray

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self._toggle_visible()

    def _toggle_visible(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()

    # =====================================================================
    # 九、偏好读写与窗口关闭
    # =====================================================================
    def _load_float(self, key: str, default: float, lo: float, hi: float) -> float:
        try:
            v = float(self.settings.value(key, default))
        except (TypeError, ValueError):
            v = default
        return max(lo, min(hi, v))

    def _load_bool(self, key: str, default: bool) -> bool:
        v = self.settings.value(key, default)
        if isinstance(v, bool):
            return v
        return str(v).lower() in ("1", "true", "yes")

    def _save_settings(self) -> None:
        self.settings.setValue("scale", self.scale)
        self.settings.setValue("topmost", self.topmost)
        self.settings.setValue("auto_walk", self.auto_walk)
        self.settings.setValue("pos_x", self.x())

    def closeEvent(self, e) -> None:
        # Alt+F4 / 点关闭：有托盘时缩回托盘，没有托盘才真正退出
        if self.tray is not None and not self._quitting:
            self.hide()
            e.ignore()
            return
        self._save_settings()
        e.accept()


# ---------------------------------------------------------------------------
# 程序入口
# ---------------------------------------------------------------------------
def main() -> int:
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