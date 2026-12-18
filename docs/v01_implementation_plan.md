# V0.1 网页虚拟具身智能机器人：完整线上实现方案

> **适用范围**：整合原方案前四天全部功能（P0 + P1），按 **M1 → M6 纵向里程碑** 组织，支持 **1 天内高强度完整落地**，也可按里程碑分步验收；最终交付 12 月 22 日组会可在线演示的 V0.1 原型。  
> **核心选型确认**：
> - **云端 LLM / VLM**：DeepSeek 官方 API（`https://api.deepseek.com`，OpenAI 兼容 SDK；单一 `DEEPSEEK_API_KEY` 统一驱动文本推理与摄像头视觉识别）
> - **默认界面与交互语言**：**中文界面 + 默认中文（`zh-CN`）文字/语音交互**（顶部保留 `中文 / 日本語 / EN` 一键切换，方便按需演示）
> - **公网访问策略**：保留**会话隔离（`SessionRuntime`）**防止多人/多标签串台；访问口令与限流设为 `.env` 可选开关（**默认关闭**，公网链接即开即用）

---

## 一、系统总体架构与关键优化

所有后端组件运行在单个 Python 3.12 FastAPI 进程中，同源托管 `frontend/` 静态页面与 `/ws` WebSocket（零 CORS、无需 Node.js 构建、Cloudflare Tunnel 单端口映射）：

```mermaid
flowchart LR
    subgraph Browser["浏览器端（中文实验室看板 + Three.js 3D 身体）"]
        UI["控制区：文字 / 按键说话 / 急停 / 障碍物 / 离线模拟"]
        CAM["摄像头预览 + 512px JPEG 抓帧"]
        ASR["Web Speech ASR (默认 zh-CN)"]
        TTS["SpeechSynthesis TTS + 看门狗"]
        THREE["Three.js 3D 机器人 + 虚拟场地与障碍物"]
        DASH["右侧实时看板：Agent 状态 / 路由 / 延迟 / 事件流"]
    end

    subgraph Backend["FastAPI 单进程（按 WebSocket 会话隔离 SessionRuntime）"]
        WS["WS 网关（可选口令校验）"]
        EB["EventBus (asyncio + JSONL 审计日志)"]
        WSTATE["WorldState (共享世界状态板)"]

        subgraph Perception["感知层 Layer 5"]
            AA["AudioAgent (回声锁/归一化)"]
            VA["VisionAgent (抓帧调度/TTL/VLM)"]
        end

        subgraph Cognition["认知层 Layer 4"]
            S1["System1Agent (中文快路径规则 + 离线降级)"]
            S2["System2Agent (DeepSeek JSON 结构化规划)"]
            MA["MemoryAgent (当前任务 + 5轮滑动窗口)"]
        end

        subgraph Coord["协调与安全层 Layer 3"]
            BC["BehaviorCoordinator (优先级仲裁 + 5资源锁 + TaskRunner)"]
            SA["SafetyAgent (执行前校验 + 90避障/100急停)"]
        end

        subgraph Exec["执行与身体层 Layer 2 & 1"]
            EX["Motion / Gesture / Expression Agents"]
            VBA["VirtualBodyAdapter (BodyAdapter 实现)"]
        end
    end

    UI & ASR & CAM -->|WebSocket| WS
    WS --> AA & VA
    AA & VA --> EB
    EB <--> WSTATE
    EB --> S1
    S1 -->|快路径命中| BC
    S1 -->|复杂推理| S2
    S2 <--> MA
    S2 -->|ActionPlan| BC
    BC --> SA
    SA -->|通过校验| EX
    EX --> VBA
    VBA -->|robot.command| WS
    WS --> THREE & TTS & DASH
    THREE & TTS -->|action.feedback / sensor.update| WS
```

### 相比原草案的 7 项核心工程优化

1. **会话级隔离（`SessionRuntime`）**：每个 WebSocket 连接独立持有 `EventBus`、`WorldState`、`Coordinator`、全部 Agent 和 `VirtualBodyAdapter`，刷新浏览器或多人同时访问公网链接互不干扰。
2. **协调与执行职责收口**：`BehaviorCoordinator` 统一负责优先级仲裁、5 类身体资源锁（`base`, `left_arm`, `right_arm`, `face`, `speaker`）与 `TaskRunner`（串行 + 并行任务调度）；`SafetyAgent` 作为执行前同步校验钩子 + 紧急中断订阅者；`Motion / Gesture / Expression` 三个执行 Agent 负责参数/能力校验、动作库解析与 `action_id` 生命周期追踪。既保留真实 MAS 事件流，又杜绝并发死锁与 `STOP` 残留。
3. **DeepSeek 单密钥统一多模态 + 单次合流**：
   - 文本规划默认 `deepseek-chat`（或 `deepseek-flash`），视觉理解默认 `deepseek-flash`（原生支持 `image_url` Base64 JPEG 输入），均通过 `.env` 配置。
   - **视觉问答单次调用**：用户问“我手里拿的是什么”时，前端抓帧后直接送入 `System 2` 的 `deepseek-flash` 一次返回 `reply + actions + detected_objects` 并回写 `WorldState`，省去 1.5–2.5s 二次往返延迟。
4. **DeepSeek JSON 模式防坑**：严格使用 `response_format={"type": "json_object"}` + 提示词内显式包含 `JSON` 与结构样例 + `max_tokens=1024`，并在 `DeepSeekProvider` 中处理 DeepSeek JSON 模式偶发返回全空格（`content.strip() == ""`）的边界情况（自动重试 1 次 + 失败安全兜底）。
5. **TTS 防卡死看门狗与防回声**：浏览器 `SpeechSynthesis` 在 Chrome 下偶发不触发 `onend`，前端增加时长兜底定时器 + `speaking` 状态轮询，保证 `speaker` 锁 100% 释放；播放语音期间锁定常规 ASR，但急停按钮与 `Esc` 快捷键永远生效。
6. **Three.js 本地 Vendor（免 Node.js、防外网 CDN 抖动）**：将 `three.module.min.js` 与 `OrbitControls.js` 直接存放在 `frontend/vendor/`，由 FastAPI 本地静态托管，零构建步骤且演示不受 CDN 影响。
7. **可演示的安全与离线抓手**：前端内置**“放置/清除虚拟障碍物”**按钮（触发 `SafetyAgent` 90 级避障拦截）和**“云端大模型开关”**（一键模拟断网，验证 `System 1` 本地规则依然可用）。

---

## 二、核心协议与数据契约（直接用于编码）

### 2.1 环境配置（`.env.example`）

```env
# DeepSeek API 配置
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxx
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_TEXT_MODEL=deepseek-chat
DEEPSEEK_VISION_MODEL=deepseek-flash
DEEPSEEK_TIMEOUT_SEC=10.0

# 服务配置
HOST=0.0.0.0
PORT=8000
DEFAULT_LANGUAGE=zh-CN

# 可选公网保护（默认留空/0 表示关闭，不拦截访问）
ACCESS_PASSPHRASE=
MAX_SESSIONS=10
RATE_LIMIT_PER_MIN=0
```

### 2.2 Python 依赖（`requirements.txt`）

```text
fastapi>=0.115.0
uvicorn[standard]>=0.32.0
pydantic>=2.9.0
pydantic-settings>=2.6.0
openai>=1.55.0
pyyaml>=6.0.2
pytest>=8.3.0
pytest-asyncio>=0.24.0
httpx>=0.27.0
```

### 2.3 统一事件信封（`Event`）

```json
{
  "version": "1.0",
  "event_id": "evt_001a2b",
  "timestamp_ms": 1797561600123,
  "session_id": "sess_9c1e",
  "task_id": "task_001",
  "correlation_id": "turn_001",
  "source": "system1_agent",
  "type": "behavior.proposed",
  "priority": 70,
  "payload": {}
}
```

**核心事件类型**：
`speech.recognized`、`vision.requested`、`vision.updated`、`intent.detected`、`behavior.proposed`、`behavior.approved`、`behavior.rejected`、`action.started`、`action.completed`、`action.failed`、`action.cancelled`、`safety.stop`、`agent.status`

### 2.4 动作计划协议（`ActionPlan` & Pydantic 强校验）

无论来自 `System 1` 还是 `System 2`（DeepSeek JSON），所有行为必须通过 Pydantic 校验与 `SafetyAgent` 检查：

| 动作类型 `type` | 必填与范围约束 | 占用资源 |
|---|---|---|
| `move` | `distance_m: [-2.0, 2.0]`，`speed_mps: [0.05, 0.5]`（默认 `0.25`） | `base` |
| `rotate` | `angle_deg: [-360.0, 360.0]`（正值左转，负值右转） | `base` |
| `gesture` | `gesture_id: "idle" \| "wave" \| "cheer" \| "shrug" \| "sad" \| "comfort"` | 由 `gestures.json` 决定（`left_arm`/`right_arm`） |
| `expression` | `name: "neutral" \| "happy" \| "curious" \| "sad" \| "concerned" \| "speaking"` | `face` |
| `speech` | `text: str`（1–240 字），`language: "zh-CN" \| "ja-JP" \| "en-US"` | `speaker` |
| `parallel` | `actions: list[AtomicAction]`（不允许嵌套 `parallel`，不允许组内资源冲突） | 并集 |

**DeepSeek 结构化输出 JSON 格式约定**：

```json
{
  "intent": "comfort_user",
  "emotion": "concerned",
  "detected_objects": [],
  "scene_summary": "",
  "actions": [
    {
      "type": "parallel",
      "actions": [
        { "type": "expression", "name": "concerned" },
        { "type": "gesture", "gesture_id": "comfort" },
        { "type": "speech", "text": "实验跑崩确实很让人沮丧，别着急，我们一起看看日志里是哪一步出了问题。", "language": "zh-CN" }
      ]
    }
  ]
}
```

### 2.5 WebSocket 双向消息协议（`/ws`）

- **前端 → 后端**：
  - `user.text`: `{text, language}`
  - `user.speech`: `{text, language, asr_latency_ms}`
  - `user.stop`: `{reason}`（急停按钮或 `Esc` 键）
  - `vision.frame`: `{request_id, image_b64, width, height, trigger}`（`trigger: "manual" | "auto"`）
  - `action.feedback`: `{task_id, action_id, status, state_source, result}`（状态：`accepted | running | completed | failed | cancelled | timeout`）
  - `sensor.update`: `{pose, obstacle_ahead, obstacle_distance_m, state_source}`
  - `config.update`: `{language, offline_mode, virtual_obstacle_enabled}`
- **后端 → 前端**：
  - `session.ready`: `{session_id, capabilities, world_state, config}`
  - `robot.command`: `{task_id, action_id, action, expires_at_ms}`
  - `robot.stop`: `{reason, resources}`（`resources` 为空表示停止全部）
  - `camera.capture`: `{request_id, reason}`
  - `dashboard.update`: `{event, agents_status, world_state, metrics}`

### 2.6 ROS 右手坐标系 ↔ Three.js 精确映射

后端、协议和 `WorldState` 统一采用 **ROS 右手系（米 / 秒 / 毫秒 / 度，X前、Y左、Z上、+angle 左转）**，`frontend/js/robot.js` 内做唯一确定性映射：

| 逻辑方向 | ROS / 后端 | Three.js 场景 | 校验 |
|---|---|---|---|
| 前方 | `+X` (`x_m`) | `+Z` (`three.z = x_m`) | 初始朝向视角前侧 |
| 左方 | `+Y` (`y_m`) | `+X` (`three.x = y_m`) | `(0,0,1) × (1,0,0) = (0,1,0)` 严格右手系 |
| 上方 | `+Z` (`z_m`) | `+Y` (`three.y = z_m`) | Three.js Y-Up |
| 航向角 | `+heading_deg`（左转） | `robotRoot.rotation.y = degToRad(heading_deg)` | `+90°` 旋转 `+Z` 到 `+X`（即左转），无符号翻转 |

---

## 三、MAS 行为规则与虚拟身体详细规格

### 3.1 System 1 中文快路径规则表（响应目标 `≤200ms`）

> 同时兼容常见英文/日语短指令，以下为中文默认规则；**多步骤复合句**（含“先…再…”、“然后”、“接着”、“并且”）自动放行给 `System 2` 进行任务规划。

| 匹配模式示例 | 优先级 | 直接生成动作 |
|---|---|---|
| `停止 / 停下 / 别动 / 急停 / stop` | 100 | 触发 `safety.stop`，立即清空队列并中止全部动作 |
| `你好 / 哈喽 / 嗨 / 打个招呼 / hello` | 70 | `parallel[expression(happy), gesture(wave), speech("你好！我是具身智能虚拟机器人，很高兴见到你。")]` |
| `挥手 / 挥一下手 / 招手 / 再见` | 70 | `parallel[expression(happy), gesture(wave), speech("好的，向你挥挥手！")]` |
| `举起双手 / 欢呼 / 开心一点 / 太棒了` | 70 | `parallel[expression(happy), gesture(cheer), speech("太棒啦！")]` |
| `疑惑 / 摊手 / 耸肩 / 怎么了` | 70 | `parallel[expression(curious), gesture(shrug), speech("嗯？有什么我可以帮忙的吗？")]` |
| `前进/向前(移动)? X 厘米/米` | 70 | `move(distance_m=+X)`（默认 `0.2m`，自动将厘米除以 100） |
| `后退/向后(移动)? X 厘米/米` | 70 | `move(distance_m=-X)`（默认 `-0.2m`） |
| `向左转/左转 X 度` | 70 | `rotate(angle_deg=+X)`（默认 `+90°`） |
| `向右转/右转 X 度` | 70 | `rotate(angle_deg=-X)`（默认 `-90°`） |
| `转身 / 向后转` | 70 | `rotate(angle_deg=180)` |
| 视觉意图触发词（`这是什么 / 看看 / 手里 / 面前 / 识别一下`） | 50 | 标记 `needs_vision=true` → 触发 `VisionAgent` 抓帧 → 转交 `System 2` 单次多模态推理 |
| 离线模式未命中任意规则 | 50 | 本地规则兜底：`parallel[expression(curious), gesture(shrug), speech("当前处于离线规则模式，我只能执行移动、转向、挥手和停止等基础指令。")]` |

### 3.2 虚拟机器人层次结构与 6 种标准动作库（`config/gestures.json`）

```text
RobotRoot (位姿 x_m, y_m, heading_deg)
├── Chassis (圆角底盘 + 状态灯环)
│   ├── LeftWheel / RightWheel (随线/角速度同步旋转)
│   └── CasterWheel (后方辅助万向轮)
└── Torso (躯干外壳 + 胸口状态指示条)
    ├── Head
    │   └── FaceDisplay (256x128 CanvasTexture：眼睛、眨眼、眉毛、动态口型)
    ├── LeftShoulder (pitch/roll) → LeftUpperArm → LeftElbow (pitch) → LeftForearm
    └── RightShoulder (pitch/roll) → RightUpperArm → RightElbow (pitch) → RightForearm
```

| `gesture_id` | 占用资源 | 时长 (ms) | 双臂姿态特征 | 联动默认表情 |
|---|---|---|---|---|
| `idle` | `["left_arm", "right_arm"]` | 2000（循环） | 双臂自然下垂微幅呼吸摆动 | `neutral` |
| `wave` | `["right_arm"]` | 1800 | 右肩抬起 + 右肘左右摆动 2 次 | `happy` |
| `cheer` | `["left_arm", "right_arm"]` | 1600 | 双肩高举 + 双肘微屈欢呼 | `happy` |
| `shrug` | `["left_arm", "right_arm"]` | 1400 | 双肩外展摊开 + 双肘弯曲 | `curious` |
| `sad` | `["left_arm", "right_arm"]` | 2000 | 双臂缓慢低垂 + 头部微低 | `sad` |
| `comfort` | `["left_arm", "right_arm"]` | 2000 | 双臂轻柔前伸做安抚姿态 | `concerned` |

### 3.3 优先级与资源抢占规则

- **优先级**：紧急停止 `100` > 避障与硬件保护 `90` > 用户中断 `80` > 用户明确指令 `70` > 大模型生成任务 `50` > 主动交互 `30` > 待机动画 `10`。
- **仲裁规则**：
  - `100`（急停）：清空待执行任务、取消当前 `TaskRunner`、广播 `robot.stop`（清空全部资源）、立刻释放 5 把锁。
  - `90`（避障）：只取消占用 `base` 的前进任务并发出语音提示，不打断表情与语音播报。
  - 同资源冲突时，新请求优先级 `>=` 当前占用者则抢占（先向前端发送对应资源取消指令，再派发新动作）；无资源冲突则并行执行。

---

## 四、完整项目目录结构

```text
/home/xiazhan/code/robot/
├── backend/
│   ├── main.py                  # FastAPI 入口、静态资源、/ws、/api/logs/export、/health
│   ├── config.py                # Pydantic Settings（加载 .env）
│   ├── core/
│   │   ├── schemas.py           # Event / ActionPlan / WorldState / WS 消息模型
│   │   ├── event_bus.py         # asyncio EventBus + JSONL 审计落盘
│   │   ├── world_state.py       # 共享状态板（带 state_source 与观测 TTL）
│   │   ├── agent.py             # BaseAgent 抽象基类与状态推送
│   │   ├── coordinator.py       # 优先级仲裁 + 5资源锁 + TaskRunner（顺序/并行/取消）
│   │   └── session.py           # SessionManager & SessionRuntime（每连接独立 MAS）
│   ├── agents/
│   │   ├── audio_agent.py       # 听觉事件归一化与回声抑制锁
│   │   ├── vision_agent.py      # 抓帧调度、新鲜度检查与 DeepSeek VLM 观测
│   │   ├── memory_agent.py      # 当前任务 + 最近 5 轮对话滑动窗口
│   │   ├── system1_agent.py     # 中文快路径规则引擎 + 视觉触发检测 + 离线兜底
│   │   ├── system2_agent.py     # DeepSeek 结构化多模态任务规划
│   │   ├── safety_agent.py      # 执行前安全校验 + 90 避障 / 100 急停
│   │   ├── motion_agent.py      # 底盘移动/转向执行与状态追踪
│   │   ├── gesture_agent.py     # 双臂动作库执行与资源映射
│   │   └── expression_agent.py  # 表情 + TTS 语音协同执行
│   ├── providers/
│   │   └── llm/
│   │       ├── base.py          # LLMProvider 抽象基类
│   │       ├── deepseek.py      # AsyncOpenAI -> api.deepseek.com（文本 + VLM + JSON 重试）
│   │       └── local.py         # V0.5 本地模型预留接口
│   └── body/
│       ├── base.py              # 统一 BodyAdapter 抽象（含 get_capabilities）
│       ├── virtual.py           # VirtualBodyAdapter（WS 下发 + action_id 去重与超时）
│       └── esp32.py             # V0.3 实体机器人预留接口
├── frontend/
│   ├── index.html               # 中文主界面（左侧 3D 视口 + 右侧摄像头/Agent/指标/日志 + 底部输入栏）
│   ├── style.css                # 现代暗色实验室看板样式
│   ├── vendor/
│   │   ├── three.module.min.js  # 本地 Three.js 核心库
│   │   └── OrbitControls.js     # 本地轨道相机控制
│   └── js/
│       ├── main.js              # 入口组装、语言/离线/障碍物开关、快捷键（Esc 急停）
│       ├── websocket.js         # WS 连接、断线重连与状态提示
│       ├── robot.js             # 层次化 3D 机器人建模 + ROS↔Three.js 映射 + 虚拟障碍物
│       ├── animations.js        # 6 种情绪动作关键帧插值 + 待机呼吸/眨眼 + CanvasTexture 面部
│       ├── motion.js            # 虚拟底盘平滑移动/转向 + 车轮转动 + 障碍物/边界检测
│       ├── camera.js            # getUserMedia 实时预览 + 512px JPEG 抓帧
│       ├── speech.js            # Web Speech PTT 语音输入 + SpeechSynthesis 看门狗
│       └── dashboard.js         # Agent 状态灯、System1/2 徽章、延迟统计、事件流、日志导出
├── config/
│   ├── gestures.json            # 6 种动作库定义
│   └── robot.yaml               # 虚拟场地尺寸、速度/距离限制、能力声明
├── tests/
│   ├── test_event_bus.py
│   ├── test_protocol.py
│   ├── test_system1.py
│   └── test_coordinator.py
├── logs/                        # 运行期 JSONL 交互与延迟日志
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

---

## 五、全量实施里程碑（M1 → M6，可 1 天冲刺完成）

按纵向闭环顺序推进，每个里程碑均可独立启动验证：

| 里程碑 | 核心实施内容 | 完成验收标准 |
|---|---|---|
| **M1：工程底座与 MAS 内核** | 初始化 Git、虚拟环境与依赖；下载 Three.js 本地 vendor；编写 `config.py`、`schemas.py`、`event_bus.py`、`world_state.py`、`agent.py`、`session.py`、`coordinator.py`、`safety_agent.py`、`VirtualBodyAdapter`、`main.py` | FastAPI 正常启动；`test_event_bus.py`、`test_protocol.py`、`test_coordinator.py` 全部通过 |
| **M2：认知与执行 Agent 全家桶** | 实现 `DeepSeekProvider`（`deepseek-chat` + `deepseek-flash` 多模态 + JSON 空响应重试）、`System1Agent`（中文快路径 + 离线降级）、`System2Agent`、`MemoryAgent`、`VisionAgent`、`AudioAgent`、`Motion / Gesture / Expression Agents` | `test_system1.py` 通过；通过接口模拟文字/图片输入能稳定输出合法 `ActionPlan` 并在断网开关下自动降级 |
| **M3：3D 虚拟机器人与全身控制** | 实现 `robot.js`（分层关节 + 坐标映射 + 虚拟障碍物）、`motion.js`（平滑移动/转向/车轮旋转/碰撞检测）、`animations.js`（6 种动作插值 + CanvasTexture 表情/眨眼/口型）、`websocket.js` | 输入“你好，挥挥手”、“前进20厘米”、“先左转90度，再后退，最后挥手”流畅完成；移动中点停止或遇虚拟障碍物 `≤200ms` 急停 |
| **M4：摄像头视觉与中文语音整合** | 实现 `camera.js`（512px JPEG 压缩 + 手动“观察”按钮 + 后端按需抓帧）、`speech.js`（Web Speech PTT 默认 `zh-CN` + SpeechSynthesis 看门狗 + 回声锁 + `JA/ZH/EN` 切换） | 举起常见物品问“这是什么” 5 秒内识别回答；按住说话→机器人边做动作边语音回复，不自我收音，点停止立刻闭嘴 |
| **M5：中文实验室看板与指标日志** | 完善 `index.html`、`style.css`、`dashboard.js`：实时摄像头窗、9 个 Agent 运行灯、`System 1 / System 2 / 离线` 路由标签、分阶段延迟显示（ASR / Vision / LLM / 动作启动）、事件流、JSONL 日志导出、虚拟障碍物与云端开关 | 所有界面元素与后端真实事件 1:1 同步；无前端报错 |
| **M6：公网部署、定量验收与彩排** | 安装 `cloudflared` 启动 HTTPS Quick Tunnel；用另一设备测试公网摄像头/麦克风/WSS；执行 20 物品识别 + 20 简单指令 + 10 多步任务 + 连续运行与断网测试；录制备用演示视频并打 `v0.1-demo` Tag | 达成全部 P0/P1 验收指标，公网链接稳定可用 |

---

## 六、验收标准与组会 5+1 中文演示脚本

### 6.1 核心定量验收目标

| 指标 | 目标值 | 说明 |
|---|---|---|
| 常见物品识别正确率 | `≥90%` | 20 组桌面常见物品测试 |
| 简单指令执行正确率 | `≥95%` | 20 条 System 1 基础指令 |
| 多步骤任务成功率 | `≥80%` | 10 条顺序+并行复合指令 |
| System 1 文字至动作启动 | `≤200ms` | 后端路由 + WS 下发实测 |
| System 2 语音识别完成至首响 | `≤5s` | 拆分记录 `vision_ms` 与 `llm_ms` |
| 停止按钮至动作/语音中断 | `≤200ms` | 同步取消动画与 TTS |
| 连续稳定性 | `≥20次交互 / ≥30分钟` | 0 非法动作、0 断网崩溃 |

### 6.2 组会 5+1 演示脚本（约 5 分钟，Chrome + 中文界面）

1. **System 1 快速反应**：说「你好，挥挥手」→ 看板高亮 `System 1`（`<200ms`），机器人微笑挥手。
2. **视觉理解（Vision + System 2）**：举起水杯问「我手里拿的是什么？」→ 自动抓帧，单次 `deepseek-flash` 识别并更新 `WorldState`。
3. **情绪与多模态表达**：说「我今天实验数据跑崩了，能安慰我一下吗？」→ 并发执行关心表情 + 双臂安抚动作 + 语音安慰。
4. **多步骤任务规划**：说「先向左转90度，再后退20厘米，最后挥手说再见」→ 顺序执行转向与后退，再并行挥手+道别。
5. **行为仲裁与安全控制**：发送「向前移动1米」，途中点击红色 **停止** 按钮（并可切换 **虚拟障碍物** 演示 `SafetyAgent` 自动截停）。
6. **分层离线价值**：关闭页面上的 **云端模型开关**，继续发送「向左转90度」「挥手」→ 证明大模型断开后本地规则层与身体控制依然可用。

### 6.3 Cloudflare Tunnel 快速公网命令（M6 使用）

```bash
# 启动本地后端（同时托管前端与 WebSocket）
uvicorn backend.main:app --host 0.0.0.0 --port 8000

# 另开终端映射为公网 HTTPS（满足浏览器摄像头与麦克风安全上下文要求）
cloudflared tunnel --url http://localhost:8000
```
