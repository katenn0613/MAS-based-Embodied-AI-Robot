# V0.1 DLC1：网页端实时语音与实时视觉 MAS 交互技术方案

> **适用范围**：在现有 V0.1 网页虚拟具身智能机器人基础上，升级实现**全双工感实时语音互动**（默认唤醒词 `“嘿，机器人”` + 20 秒连续对话窗 + 可选自由对话 + 语音打断）与**三层漏斗实时视觉互动**（浏览器本地 MediaPipe 人脸/手势 + Canvas 变化门控 + 云端按需增量理解），同时保持零风险向后兼容（保留原有“按住说话”与“观察”按钮作演示兜底）。  
> **架构原则**：严格遵循六层 MAS 架构（感知 → 认知与共享状态 → 行为协调 → 执行 → 身体接口），浏览器仅作为 Layer 5 硬件感知替代前端，所有决策、协作与预算控制均由后端 Agent + EventBus + WorldState + BehaviorCoordinator 完成，确保 V0.3 实体机器人与 V0.5 本地离线化阶段零重构复用。

---

## 一、核心工作原理（一句话版）

把实时交互拆成**“本地快反射（0 额度、毫秒级）”**与**“云端慢思考（按需触发、严控额度）”**两层，并通过 `EventBus` 让听觉与视觉 Agent 自主接力：

1. **实时语音（听觉智能体 `AudioAgent`）**：持续监听但平时只本地检测唤醒词 **“嘿，机器人”**（0 额度）；唤醒后打开 **20 秒连续对话窗**免唤醒自由对话；说话时机器人自动闭麦防回声，支持语音喊停/打断；一旦听到“看看 / 手里 / 这个”等视觉线索，立即通过 `EventBus` 唤醒 `VisionAgent` 提前抓帧，隐藏拍照延迟。
2. **实时视觉（视觉智能体 `VisionAgent`）**：不按固定帧率盲目烧额度，而是走**三层漏斗**：
   - **第 0 层（本地 0 额度，10~15 FPS）**：浏览器本地跑 **MediaPipe（人脸检测 + 手势识别）** 与 **64×48 Canvas 帧差**（离线自动降级），直接驱动 3D 机器人 60fps 眼神/头部跟随；看到挥手/点赞直接触发 `System 1` 秒回。
   - **第 1 层（事件门控抽帧）**：仅当画面发生显著变化且稳定 `600ms` 后，才压缩 1 张 `320px / JPEG 0.65` 低清帧发给后端，静止时 **0 云端消耗**。
   - **第 2 层（低优主动语义理解）**：后端以低优先级（`priority=30`）调用精简增量 Prompt，只有发现新物品/新动作时才开口互动（`should_react=true`），绝不打断用户对话，并受严格单会话预算保护。

---

## 二、系统总体架构与数据流

```mermaid
flowchart LR
    subgraph Browser["浏览器感知前端（Layer 5 硬件替代层 + Layer 1 虚拟身体）"]
        MIC["Web Speech API<br/>continuous + interim + 自动续听"]
        WAKE["本地唤醒门控<br/>默认：嘿，机器人 + 20s 对话窗"]
        CAM["摄像头 30fps 视频流"]
        MP["本地视觉感知 (0额度)<br/>MediaPipe Face/Gesture<br/>(自动降级 Canvas 64×48 帧差)"]
        GATE["4状态变化抽帧门控<br/>IDLE→MOVING→SETTLED→COOLDOWN"]
        THREE["Three.js 虚拟身体<br/>60fps 头部注视跟随 + 动作/表情/TTS"]
    end

    subgraph Backend["FastAPI 单进程 MAS（按会话隔离 SessionRuntime）"]
        EB["EventBus (统一事件总线 + JSONL 指标日志)"]
        WSB["WorldState (区分 physical_camera / virtual_scene)"]

        subgraph L5["Layer 5 感知智能体"]
            AA["AudioAgent<br/>状态机 / 视觉线索检测 / 打断判断"]
            VA["VisionAgent<br/>事件订阅 / 2.5s帧缓存 / VisionBudget"]
        end

        subgraph L4["Layer 4 认知智能体"]
            S1["System1Agent<br/>急停(100) / 打断(80) / 规则(70) / 本地手势(30)"]
            S2["System2Agent<br/>显式规划 planning(50) / 主动观察 ambient(30)"]
            MA["MemoryAgent (对话 + 视觉变化历史)"]
        end

        subgraph L3["Layer 3 协调与安全"]
            BC["BehaviorCoordinator (7级优先级 + 5资源锁)"]
            SA["SafetyAgent"]
        end
    end

    MIC --> WAKE -->|audio.interim / user.speech / audio.barge_in| AA
    CAM --> MP -->|60fps 本地注视坐标| THREE
    MP -->|vision.local| VA
    CAM --> GATE -->|320px proactive 帧| VA

    AA -->|audio.vision_cue| EB
    EB -->|唤醒预拉帧| VA
    VA -->|vision.ready / vision.updated| EB
    AA & VA <--> WSB
    EB --> S1 & S2
    S2 <--> MA
    S1 & S2 --> BC
    BC <--> SA
    BC -->|VirtualBodyAdapter| THREE
```

---

## 三、实时语音子方案（AudioAgent）

### 3.1 前端听觉状态机与模式设计（`frontend/js/speech.js`）

保留现有 `#talk`（按住说话）按钮作为演示兜底，新增 **“实时语音（Live Mic）”** 开关及 **“唤醒词模式”** 开关（默认开启唤醒词）：

| 状态 | 含义 | 行为 |
| --- | --- | --- |
| `IDLE` | 实时语音未开启 | 仅支持按住说话（PTT） |
| `WAKE_STANDBY` | 等待唤醒词（默认进入） | 持续本地识别，**0 后端推理消耗**；检测到唤醒词立即切换 `ACTIVE_WINDOW` 并给轻提示音/表情反馈 |
| `ACTIVE_WINDOW` | 20 秒连续对话窗 | 自由说话自动发送；每次有效交互重置 20 秒倒计时；超时自动退回 `WAKE_STANDBY` |
| `SPEAKING_GUARD` | 机器人 TTS 播放期 | 默认暂停普通收音防回声，TTS 结束 `350ms` 后自动恢复；开启“允许语音打断”时仅放行高置信打断词 |

#### 唤醒词与多语种匹配规则
- **默认中文唤醒词**：`嘿，机器人`（兼容 ASR 标点/谐音变体：`嘿机器人`、`嗨机器人`、`黑机器人`、`hey机器人`、`机器人`）。
- **多语言同步支持**：日语 `ねえロボット` / `ヘイロボット`；英语 `hey robot`。
- **一体句直通**：如果用户直接说 `“嘿，机器人，看看我手里是什么”`，剥离唤醒词前缀后**直接把后半句作为本轮指令发送**，同时开启 20 秒连续对话窗；如果只说 `“嘿，机器人”`，触发 `System 1` 快速回应（如抬头微笑 + “我在，请说”），不消耗大模型额度。

#### 工程稳定性保障
1. **自动续听看门狗（Auto-Restart Watchdog）**：Chrome `continuous=true` 在长时间静音后会触发 `onend` 自动断开；开启实时语音时监听 `onend`，在 `250ms` 后自动重启，连续失败采用指数退避（`500ms → 1500ms → 3000ms`）并在字幕区展示精确错误码（如 `network`、`not-allowed`、`audio-capture`），彻底解决静默卡死问题。
2. **流式临时字幕 + 静音成句（Endpointing）**：开启 `interimResults=true`，说话时实时显示半透明识别文本；同时节流（`400ms`）向后端发送 `audio.interim`，供 `AudioAgent` 提前检测视觉线索；检测到 `isFinal` 或临时文本停顿 `750ms` 自动封句提交。
3. **修复旧版长按 Bug**：`onerror` 必清理 `input` 状态，移除 `onlostpointercapture` 粗暴掐断，避免首次权限弹窗中断录音。

### 3.2 后端 AudioAgent 自主协作设计（`backend/agents/audio_agent.py`）

- **职责升级**：
  1. `normalize(text, speaking)`：文本规范化与回声抑制；过滤单字杂音（如“嗯”“啊”）。
  2. `detect_barge_in(text)`：检测紧急打断词（“停 / 别说了 / 等一下 / stop / 止まって”），发布 `audio.barge_in`（Priority 80）或交由 `SafetyAgent`（Priority 100）。
  3. `detect_vision_cue(text, camera_active)`：0 额度本地检测视觉线索：
     - 显式视觉词（始终触发）：`看看|这是什么|手里|手上|面前|识别|看见|看一下|what is|look at|これ[は何]|見て`
     - 上下文指示词（仅摄像头开启时触发）：`这个|那个|好看不|颜色|像什么|长什么样|我看起来|怎么样|拿的`
  4. **EventBus 解耦协作**：命中视觉线索时发布 `audio.vision_cue`（携带 `turn_id` / `reason` / `is_interim`），**不直接调用 `VisionAgent` 实例方法**。

---

## 四、实时视觉子方案（VisionAgent + MediaPipe + Canvas 降级）

### 4.1 第 0 层：浏览器本地实时感知（0 API 额度，10~15 FPS）

新增前端模块 `frontend/js/local_vision.js`（由 `camera.js` 管理生命周期）：

- **主引擎：MediaPipe Tasks Vision（按需懒加载 ESM + WASM）**
  - 加载轻量 `FaceDetector`（BlazeFace short-range）与 `GestureRecognizer`（手势识别），全本地 WebGL/CPU 推理，**完全不发网络请求给大模型**。
  - **人脸追踪**：输出主脸部归一化中心坐标 `(focus_x, focus_y)` 与 `person_present`，直接以 60fps 阻尼插值驱动 `robot.head.rotation.y`（左右转头）与 `robot.head.rotation.x`（俯仰），实现“眼睛一直看着你”。
  - **手势快反射**：识别到 `Open_Palm`（挥手/打招呼）、`Thumb_Up`（点赞/欢呼）、`Victory`（开心）且连续稳定 3 帧（防误检）时，向后端发送 `vision.local` 事件（节流冷却），直连 `System 1` 秒回对应动作与表情。
- **自动降级引擎：纯 Canvas 64×48 灰度帧差（零外部依赖）**
  - 若离线、CDN 不可达、或无头测试环境（如 Playwright），自动无缝退化为纯 Canvas 64×48 帧差计算 `motion_score` 与变化质心 `(focus_x, focus_y)`，依然支持**头部视线跟随**与**变化门控抽帧**，确保系统 100% 不崩溃。

### 4.2 第 1 层：4 状态变化门控抽帧机（省 90%+ 云端额度）

在 `frontend/js/camera.js` 中独立运行于 `200ms` 节拍（5 FPS 帧差分析，CPU 占用极低）：

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> MOVING: motion_score > 0.08 或人数/手势突变
    MOVING --> SETTLED: motion_score < 0.03 持续 600ms (画面已稳)
    MOVING --> IDLE: 超过 4s 仍未显著变化
    SETTLED --> COOLDOWN: 发送 320px JPEG(0.65) proactive 帧\n置 inFlight = true
    COOLDOWN --> IDLE: 冷却结束 (默认 8s，连续无反应退避至 15s→30s)
```

- **节流与防偷跑保护**：
  - `document.hidden === true`（切换标签页）立刻暂停所有分析与发帧；
  - `inFlight === true`（上一主动帧未收到后端 `vision.ack`）禁止重入；
  - 静止画面（如人坐着不动或空场景）下云端调用数为 **0**。

### 4.3 第 2 层：后端 VisionAgent 与额度守卫（`backend/agents/vision_agent.py`）

1. **订阅事件与预拉帧缓存**：
   - 订阅 `audio.vision_cue`：当 `AudioAgent` 在流式语音或最终句中发现视觉诉求时，`VisionAgent` 立刻触发一次 `camera.capture (reason="cue")`，将结果存入 `fresh_frame` 缓存（有效期 `2500ms`）。
   - `capture(turn)` 优先检查 `fresh_frame` 是否在 `2500ms` 内，命中则直接复用（记录 `vision_cache_hits`），零等待进入 `System 2`。
2. **硬性额度守卫 `VisionBudget`**：
   - 配置项写入 [backend/config.py](file:///Users/Zhuanz1/代码/MAS-based%20robot/backend/config.py)：
     - `vision_live_min_interval_sec: float = 8.0`（主动云端观察最小间隔）
     - `vision_live_max_per_min: int = 6`（每分钟主动调用上限）
     - `vision_live_max_per_session: int = 60`（单会话主动观察总额度上限，达到后自动关闭主动云端调用并在 UI 提示）
     - `vision_fresh_cache_ms: int = 2500`（音视预取缓存复用窗口）
3. **增量对比主动观察（`backend/providers/llm/deepseek.py`）**：
   - 新增 `plan_proactive(language, context, image)`，使用精简 `PROACTIVE_PROMPT`（`max_tokens=300`），将上次的 `scene_summary`、`detected_objects` 与最近 3 条视觉变化历史传入模型。
   - 输出结构 `ProactiveObservation`：
     - `should_react: bool`（是否值得主动说话/做动作）
     - `detected_objects: list[str]`、`scene_summary: str`
     - `actions: list[AtomicAction | Parallel]`（允许为空，仅当 `should_react=true` 时非空）
   - 若 `should_react=false`，仅静默更新 `WorldState` 供后续对话使用，并通知前端退避拉长冷却时间。

---

## 五、协议扩展与并发仲裁设计

### 5.1 新增/扩展 WebSocket 消息协议（`backend/core/schemas.py`）

| 方向 | 消息类型 | 关键字段 | 说明 |
| --- | --- | --- | --- |
| Client → Server | `audio.interim` | `text, language` | 流式语音中间文本，供 `AudioAgent` 预检测视觉线索 |
| Client → Server | `audio.barge_in` | `text, reason` | 语音打断事件（Priority 80） |
| Client → Server | `vision.local` | `person_present, motion_score, focus_x, focus_y, gesture, detector` | 本地 0 额度感知结果，驱动 `System 1` 快反射与状态板 |
| Client → Server | `vision.frame` | `trigger: "manual" \| "auto" \| "cue" \| "proactive"` | 扩展 `cue`（听觉预取）与 `proactive`（主动变化帧） |
| Client → Server | `config.update` | 新增 `live_voice_enabled, wake_word_enabled, barge_in_enabled, live_vision_enabled, camera_active` | 同步实时互动配置与摄像头在线状态 |
| Server → Client | `vision.ack` | `request_id, accepted, reacted, cooldown_ms, budget_used, budget_limit` | 解除前端 `inFlight`、同步退避冷却与已用额度 |

### 5.2 后端双任务槽位隔离（`backend/core/session.py`）

- `self.planning`：**用户显式任务槽位**（文字 / 语音 / 手动观察，Priority `50~70`）。任何新显式输入都会立即取消正在运行的 `self.ambient_task`。
- `self.ambient_task`：**后台主动观察槽位**（Priority `30`）。收到 `proactive` 帧时，若满足以下任一条件直接静默丢弃并回 `vision.ack(accepted=False)`：
  1. 离线模式或 `live_vision_enabled == False`；
  2. `self.planning` 或 `self.ambient_task` 正在运行；
  3. `self.world.locks` 非空（机器人正在说话、移动或做手势，绝不打断）；
  4. `VisionBudget` 冷却期未过或额度已用完。

### 5.3 7 级优先级与科研埋点对齐

- 优先级严格保持原方案 4.3 节：`100 急停` > `90 安全避障` > `80 语音打断(barge-in)` > `70 System 1 显式指令` > `50 System 2 显式规划` > `30 主动交互(主动视觉/本地手势反射)` > `10 待机`。
- JSONL 日志自动记录科研评估字段：`vision_cache_hit`、`proactive_suppressed`、`proactive_reacted`、`budget_used`、`detector`（`mediapipe`/`canvas`）、`barge_in_ms`、`audio_cue_triggered`。

---

## 六、代码改造文件清单与验收标准

### 6.1 改造文件清单（零新增 Python 依赖）

1. **后端**：
   - `backend/config.py`：新增视觉预算与缓存配置项。
   - `backend/core/schemas.py`：扩展 `Frame`、`ConfigUpdate`、`WorldState`，新增 `AudioInterim`、`BargeIn`、`LocalVision`、`ProactiveObservation`。
   - `backend/core/world_state.py`：记录 `camera_active`、`recent_scenes`（最近 3 条变化摘要）、`person_present`、`last_gesture`、`vision_budget_used/limit`，实时模式下延长 `ttl_ms=30000`。
   - `backend/agents/audio_agent.py`：升级为带视觉线索检测（发布 `audio.vision_cue`）、打断检测与状态管理的听觉智能体。
   - `backend/agents/vision_agent.py`：订阅 `audio.vision_cue` 预拉帧 + `2.5s` 缓存复用 + `VisionBudget` 守卫 + `vision.local` 处理。
   - `backend/agents/system1_agent.py`：新增唤醒词即时应答（“我在，请说”）与本地手势快反射（`Open_Palm` → `wave`、`Thumb_Up` → `cheer`）。
   - `backend/agents/system2_agent.py` & `backend/providers/llm/deepseek.py`：新增 `plan_proactive()` 增量对比接口。
   - `backend/core/session.py`：双槽位隔离、EventBus 订阅编排、处理 `audio.interim` / `audio.barge_in` / `vision.local` / `vision.frame(cue/proactive)`。
2. **前端**：
   - `frontend/js/local_vision.js`（新建）：封装 MediaPipe FaceDetector + GestureRecognizer（按需加载 + 自动降级 Canvas 64×48 帧差）。
   - `frontend/js/camera.js`：接入本地感知环、4 状态抽帧门控、320px 主动压缩、`vision.ack` 退避同步、页面后台暂停。
   - `frontend/js/speech.js`：实时免提模式、默认唤醒词 `“嘿，机器人”` + 20s 对话窗、流式 interim、TTS 防回声保护、可选语音打断、自动续听看门狗、精确报错提示。
   - `frontend/js/animations.js`：支持 60fps 头部平滑注视追踪（`lookTarget`）。
   - `frontend/index.html`、`frontend/style.css`、`frontend/js/dashboard.js`、`frontend/js/main.js`：新增“实时语音 / 唤醒词 / 实时视觉”开关、实时状态徽标、已用视觉额度显示与事件流中文标签。
3. **测试**：
   - `tests/` 新增单测覆盖：唤醒词与视觉线索触发 `audio.vision_cue` → `VisionAgent` 预拉帧复用、`VisionBudget` 冷却与上限拦截、双槽位优先级隔离（用户对话不被 `proactive` 打断）、本地手势 `System 1` 快反射。
   - 保持现有全部 `pytest` 测试与 `scripts/media_check.py` 100% 通过。

### 6.2 验收指标
- **语音**：开启实时语音后喊 `“嘿，机器人”` 立刻回应并进入 20s 连续对话窗；说 `“看看我手里是什么”` 时，右侧事件流清晰可见 `听觉(audio.vision_cue) → 视觉(预拉帧) → System 2` 接力；机器人说话不触发回声死循环。
- **视觉**：开启实时视觉后，人脸移动时机器人 60fps 平滑转头注视；对着镜头挥手/点赞由本地 MediaPipe + System 1 毫秒级响应（0 云端调用）；举起新物体并停稳约 0.6s 后主动识别并简短互动；画面静止时 0 云端调用。
- **额度与稳定性**：主动视觉单次冷却 ≥8s，每分钟 ≤6 次，单会话 ≤60 次，切后台自动暂停；断网/MediaPipe 加载失败时自动降级 Canvas 帧差，不报错、不阻塞演示。
