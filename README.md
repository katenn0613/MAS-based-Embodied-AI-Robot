# R–01 具身智能工作台

一个可在浏览器操作的虚拟机器人。FastAPI 同源提供页面、Three.js 模型、WebSocket 和会话日志。无需前端构建。默认中文，顶部可切换日语和英语。

## 运行

在项目根目录使用 Python 3.12。已有 `.venv` 且依赖齐全时，直接执行最后一行。

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m backend.main
```

在支持 WebGL 2 的 Chrome 打开 [http://127.0.0.1:8000](http://127.0.0.1:8000)。拖动场地旋转视角，滚轮缩放，右上角可复位。首次启动无需密钥。每个标签页有独立的机器人、任务、最近五轮记录和日志。刷新或重连会创建新会话。

| 试试输入或操作 | 预期效果 |
| --- | --- |
| 你好，挥挥手 | 笑脸、挥手、中文回复同时开始 |
| 前进 20 厘米 | 初始朝向下 X 增加 0.20 m |
| 先左转90度，再后退20厘米，最后挥手说再见 | 转向、移动、并行道别。离线时仅支持可完整解析的规则组合 |
| 我今天实验数据跑崩了，能安慰我一下吗？ | 云端生成回复，离线时使用固定台词和安抚动作 |
| 做个难过的表情 | 离线时低头垂臂，显示难过表情 |
| 输入「前进1米」，途中点击放置障碍物 | 停止向前移动，保留其他动作，等扬声器空闲再提示 |
| 开启「实时语音」，喊「嘿，机器人」 | System 1 本地应答并开启 20 秒连续对话窗；支持一体句如「嘿，机器人，看看我手里是什么」 |
| 开启摄像头与「实时互动」 | 头部 60fps 跟随人脸/运动；挥手/点赞由本地 MediaPipe + System 1 零额度秒回；新物品停稳约 0.6s 后主动识别 |
| 点击急停或按 Esc | 本页立即取消动画、识别和语音，后端中断执行和未完成的规划 |
| 右上角关闭云端模型 | 取消等待中的模型请求，保留本地规则。此开关不控制浏览器的语音识别服务 |

## 开启云端和摄像头

将 `.env.example` 复制为 `.env`，填写 `DEEPSEEK_API_KEY` 后重启。密钥仅放在服务端。文本与视觉默认共用 `deepseek-flash`，可分别设置 `DEEPSEEK_TEXT_MODEL` 和 `DEEPSEEK_VISION_MODEL`。模型依据 [DeepSeek 模型列表](https://api-docs.deepseek.com/quick_start/pricing/)、[视觉输入](https://api-docs.deepseek.com/guides/vision/) 和 [JSON 输出](https://api-docs.deepseek.com/guides/json_mode/) 选用。空白响应自动重试一次，请求失败时回退到本地规则。

- 使用 localhost 或 HTTPS 打开页面，点击「开启摄像头」并授权。预览在浏览器内完成。手动点击「观察」或询问「我手里拿的是什么？」会发送一张最长边 512 像素的 JPEG。图片、问题和上下文会交给配置的模型服务，单次请求返回动作、语音文本和物品列表。单帧场景观测默认 15 秒失效（开启实时视觉时延长至 30 秒并保留最近 3 条场景变化摘要）。
- 按住「按住说话」输入，松开结束（作演示兜底）。浏览器可能使用在线语音识别。语音合成不可用时显示字幕，日志标为 `caption_only`。
- `logs/` 按会话写入 JSONL，包含文字输入、转写、模型计划、物品描述和计时，不写入图片或音频。点击「导出日志」仅下载当前会话。日志不会自动删除，注意清理含隐私的内容。

## 实时语音与实时视觉（V0.1 DLC1）

在保留「按住说话」与手动「观察」的基础上，新增面向真实具身交互与额度控制的实时双向感知：

- **实时语音（AudioAgent）**：点击控制栏「实时语音」开启持续监听，默认勾选 **唤醒「嘿，机器人」**（兼容日语 `ねえロボット` 与英语 `hey robot`）。平时仅在本地匹配唤醒词（0 云端调用）；唤醒后打开 **20 秒连续对话窗**，期间可自由连续对话，也可直接说一体句（如「嘿，机器人，左转 90 度」）。播放语音期间默认启用防回声保护；勾选「允许打断」后可在机器人说话时通过打断词（Priority 80）直接插话。
- **MAS 音视事件协作**：`AudioAgent` 在流式识别或成句阶段一旦检测到显式视觉词（「看看」「手里」「这是什么」）或摄像头开启时的上下文指示词（「这个」「好看不」「颜色」），会通过 `EventBus` 发布 `audio.vision_cue` 事件，唤醒 `VisionAgent` 提前抓帧并在 `2.5s` 内复用缓存，隐藏拍照延迟。
- **实时视觉三层漏斗（VisionAgent + 本地感知）**：开启摄像头后点击「实时互动」启用：
  1. **第 0 层（本地 0 额度，10~15 FPS）**：浏览器懒加载 MediaPipe `FaceDetector` + `GestureRecognizer`（离线或加载失败自动无感降级为 `64×48` Canvas 帧差），60fps 驱动机器人头部注视跟随，并将挥手（`Open_Palm`）、点赞（`Thumb_Up`）、比耶（`Victory`）直连 `System 1` 做零额度快反射。
  2. **第 1 层（变化门控抽帧）**：不按固定帧率盲目烧额度，仅当画面显著变化且稳定 `600ms` 后才压缩 1 张 `320px / JPEG 0.65` 主动帧；静止画面与切后台时均为 0 云端调用。
  3. **第 2 层（低优主动观察与额度守卫）**：以低优先级（Priority 30）调用精简增量 Prompt（`max_tokens=320`），仅出现新物品/新动作时开口（`should_react=true`），绝不打断用户对话。可在 `.env` 中配置硬性预算参数：`VISION_LIVE_MIN_INTERVAL_SEC`（默认 `8`）、`VISION_LIVE_MAX_PER_MIN`（默认 `6`）、`VISION_LIVE_MAX_PER_SESSION`（默认 `60`）、`VISION_FRESH_CACHE_MS`（默认 `2500`）。

详见完整运行指南 [running_guide.md](docs/running_guide.md) 与实时方案文档 [v01_dlc1_implementation_plan.md](docs/v01_dlc1_implementation_plan.md)。

## 公网演示

本地服务启动后，另开终端执行下面的命令。当前工作区已将 Linux x86-64 版 cloudflared 放在 `.tools/`。新检出可使用已安装的 `cloudflared` 代替 `.tools/cloudflared`。

```bash
.tools/cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8000
```

访问终端输出的临时 HTTPS 地址。服务和隧道需同时保持运行。隧道重启会生成新地址。使用单个后端进程，避免导出日志时命中其他进程。默认服务监听 `0.0.0.0:8000`，只需本机与隧道访问时可设 `HOST=127.0.0.1`。

默认 `ACCESS_PASSPHRASE` 为空，`RATE_LIMIT_PER_MIN=0`，`MAX_SESSIONS=10`。任何拿到地址的人都可以发指令。接入付费密钥并分享链接前，建议设置口令和每会话每分钟请求数。口令保护 WebSocket 会话，静态首页和健康检查公开。急停不计入限流。

## 程序结构

- `backend/core/session.py` 管理每条连接的运行时，并隔离用户显式规划槽位（`planning`）与后台主动观察槽位（`ambient_task`）。JSON 消息统一为 `{"type":"user.text","payload":{"text":"挥手","language":"zh-CN"}}`。可选口令通过 `auth.required` 后的第一条文本帧提交。日志接口使用 `session.ready` 中的临时令牌作为 Bearer 凭据，断开即失效。
- `backend/agents/` 包含九个 Agent。`AudioAgent` 负责规范化、打断判断与视觉线索广播；`VisionAgent` 订阅事件预拉帧并维护新鲜帧缓存与 `VisionBudget` 额度守卫；`System 1` 处理短指令、唤醒应答与本地手势快反射；复杂句与增量主动观察交给 `System 2`。Pydantic 在派发前检查动作范围、可用能力、并行冲突和嵌套。
- `backend/core/coordinator.py` 同步申请每一步的资源，等所有并行动作完成后才启动下一步。高优先级和同优先级冲突会抢占。失败、超时和取消阻止后续步骤。优先级：急停 100，避障 90，语音打断 80，明确指令 70，云端和离线回退 50，主动交互（主动视觉/本地手势反射）30。
- `frontend/js/robot.js` 与 `frontend/js/animations.js` 生成机身曲面、面屏、关节、场地与 60fps 头部视线跟随；`frontend/js/local_vision.js` 封装 MediaPipe 与 Canvas 帧差降级引擎。ROS 的前、左、上分别映射到 Three.js 的 +Z、+X、+Y。正角度左转。动作和场地参数位于 `config/`。Three.js r170 及附加模块随项目提供，见 [MIT 许可](frontend/vendor/LICENSE)。
- `GET /health` 返回服务状态，`GET /api/logs/export` 返回当前会话的 JSONL。ESP32 和本地模型接口仅为后续版本预留。

## 验收

运行单元和网关测试不需要密钥。浏览器脚本需启动上面的服务，`media_check.py` 自带临时服务。当前工作区已有测试依赖与 Chromium。

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.tools/browsers"
.venv/bin/playwright install chromium --only-shell
.venv/bin/python -m pytest -q
.venv/bin/python scripts/smoke.py http://127.0.0.1:8000
.venv/bin/python scripts/browser_check.py
.venv/bin/python scripts/media_check.py
.venv/bin/python -m scripts.acceptance
.venv/bin/python scripts/soak.py
```

- 支持 Vulkan 的 Linux 主机可以给 `scripts/browser_check.py` 追加 `--vulkan`，开启硬件加速。
- 浏览器用例默认以中文运行。启用了口令时给测试终端设置同名环境变量 `ACCESS_PASSPHRASE`。验收脚本使用实际页面，检查动作参数、顺序和完成回执。普通模式执行离线用例，`-m scripts.acceptance --cloud` 会把多步任务发给配置的付费模型。
- `media_check.py` 使用合成摄像头和模拟语音、模型服务，验证按键输入、抓帧、回声锁、播放看门狗、急停和 503 降级。长测脚本使用真实 WebSocket 与模拟身体回执，每分钟交互一次，默认 30 分钟。
- 物品实测时打开新会话，按 [清单](docs/vision_labels.txt) 的顺序展示 20 件物品。每次问同一个视觉问题，等回复结束再换下一件。导出后运行 `.venv/bin/python scripts/score_vision.py /path/to/session.jsonl`。每行竖线分隔的别名任选其一，按 detected_objects 完整名称匹配。满分 20，至少 18 件为达标。失败或未回答也占一次。语音首响还需在目标设备上核对。
- `artifacts/` 下保存截图和验收结果。日志、密钥、浏览器、隧道二进制及生成物均不进入 Git。见 [验收记录](docs/v01_acceptance.md)、[原实施计划](docs/v01_implementation_plan.md) 与 [V0.1 DLC1 实时交互方案](docs/v01_dlc1_implementation_plan.md)；实时语音、音视协作与额度守卫单测位于 `tests/test_realtime_mas.py`。
