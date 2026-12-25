# 无名者 · 桌宠（Ms. Stranger Desktop Pet）

《重返未来：1999》角色 **无名者（Ms. Stranger）** 的同人桌面宠物，基于 Python + PySide6 编写，单文件单类、全中文注释，Windows / macOS / Linux 通用。

![预览](preview.gif)

## 功能一览

| 交互 | 反应 |
| --- | --- |
| 左键单击 | 戳一戳：受惊跳起 + 随机台词（睡着时会把你叫醒） |
| 左键双击 | 摸摸头：开心地飘起来，飞蛾绕着她打转 |
| 按住拖动 | 被拎在半空晃来晃去 + 慌张台词；松手后受重力落地、会弹跳 |
| 鼠标滚轮 | 无级缩放（50%～200%，脚底位置保持不动） |
| 右键 | 说句话 / 摸摸头 / 哄睡·叫醒 / 自由走动开关 / 大小档位 / 始终置顶 / 回到屏幕底部 / 关于 / 退出 |
| 托盘图标 | 左键显示/隐藏，右键菜单可说话、摸头、退出 |

其他细节：

- 透明无边框、始终置顶、不抢焦点、不进任务栏，稳稳站在任务栏上沿（macOS 上是 Dock 上沿）。
- 待机时会呼吸、随机眨眼；没人理她的时候会自己左右散步，偶尔开心一下，静置 45 秒后会坐着打瞌睡（飘出 Zzz）。
- 走路走到屏幕边缘会自动掉头；拖到别的显示器上松手，会落到那块屏幕的地面。
- 对话气泡自动避开屏幕边缘，放不下时会改到脚下并翻转小尾巴。
- 自动记住缩放、置顶、自由走动开关和水平位置（`QSettings`），下次打开原地出现。

## 快速开始

需要 **Python 3.9 及以上**。

```bash
cd desktop_pet
pip install -r requirements.txt
python main.py
```

- **Windows**：也可以直接双击 `启动桌宠.bat`（用 `pythonw` 启动，不带黑框控制台）。
- **macOS**：`python3 main.py`（首次运行若被 Gatekeeper 拦，右键允许即可）。
- **Linux**：`python3 main.py`。Qt 6.5+ 的 xcb 插件需要系统有 `libxcb-cursor0`，没有的话执行 `sudo apt install libxcb-cursor0`。

> 退出方式：右键桌宠 →「退出」，或托盘图标右键 →「退出」。
> 直接关窗口（Alt+F4）在有托盘时会缩回托盘，不会退出程序。

## 目录结构

```
desktop_pet/
├── main.py            # 全部逻辑：窗口、动画、状态机、物理、气泡、菜单、托盘
├── assets/            # 精灵帧素材（432×580 透明 PNG，脚底对齐、身体中线对齐）
│   ├── idle_0.png     # 待机（睁眼）
│   ├── idle_1.png     # 待机（闭眼，眨眼帧）
│   ├── walk_0.png     # 向右行走 第 1 帧（向左走由程序水平翻转）
│   ├── walk_1.png     # 向右行走 第 2 帧
│   ├── sleep.png      # 坐着打瞌睡
│   ├── surprised.png  # 被戳受惊
│   ├── dragged.png    # 被拎起 / 下落
│   ├── happy.png      # 被摸头开心
│   └── tray_icon.png  # 托盘图标（头部特写）
├── requirements.txt
├── 启动桌宠.bat        # Windows 一键启动
├── preview.gif / preview.mp4
└── README.md
```

## 想自己改一改？

`main.py` 顶部集中了所有可调参数和台词，改完保存重启即可：

| 想改什么 | 改哪里 |
| --- | --- |
| 台词 | `TALK_LINES`（自言自语）、`POKE_LINES`（被戳）、`HAPPY_LINES`（摸头）、`DRAG_LINES`（被拎）、`LAND_LINES`（落地）、`WAKE_LINES`（睡醒） |
| 默认大小 | `BASE_PIXEL_SCALE = 0.44`（素材 580px 高，乘完约 255px 高） |
| 走路速度 | `WALK_SPEED = 68.0` |
| 落地手感 | `GRAVITY = 2600.0`（重力加速度）、`_tick_fall` 里的弹跳系数 `0.33` |
| 多久犯困 | `SLEEP_AFTER = 45.0` 秒 |
| 动画帧率 | `FPS = 30` |
| 菜单档位 | `SCALE_PRESET` |

**换素材**：把 `assets/` 里同名 PNG 替换掉即可（建议 432×580、RGBA 透明底，角色脚底贴画布底边、身体中线对齐画布中线）。如果加了新状态，记得同步改 `SPRITE_NAMES` 和 `_current_pixmap()`。

## 打包成免安装 exe（可选）

在 Windows 上执行：

```bash
pip install pyinstaller
pyinstaller -F -w -n 无名者桌宠 --add-data "assets;assets" main.py
```

生成物在 `dist/无名者桌宠.exe`，双击即可运行（`-F` 单文件模式已自动把 `assets` 打进包里）。
macOS / Linux 把 `--add-data` 的分隔符 `;` 换成 `:` 即可。

## 常见问题

- **桌宠被其他窗口挡住？** 请确认右键菜单里「始终置顶」是勾选状态；独占全屏的游戏会盖住所有普通置顶窗口，退出全屏后她会出现。
- **拖到屏幕外了？** 右键 →「回到屏幕底部」。
- **点了没反应？** 只有点在角色身上（非透明像素）才算点中，避免点到空气也触发台词。
- **想开机自启？** Windows：`Win+R` 输入 `shell:startup`，把 `启动桌宠.bat` 的快捷方式放进去即可。

## 版权声明

本项目为《重返未来：1999》角色「无名者（Ms. Stranger）」的**非商业同人二创**，仅供学习与个人使用；角色、名称与相关设定版权归原作权利方（深蓝互动 Bluepoch）所有，请勿用于商业用途，也请勿二次分发素材。