# R–01 运行指南

本指南适用于 macOS 和 Linux。所有命令均应在项目根目录执行。项目使用 Python 3.12，前端由 FastAPI 直接提供，无需执行 npm 安装或构建。

## 1. 快速启动

首次运行：

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m backend.main
```

终端出现 `Uvicorn running on ...` 后，使用支持 WebGL 2 的 Chrome 打开：

- 操作页面：<http://127.0.0.1:8000>
- 健康检查：<http://127.0.0.1:8000/health>

健康检查正常时返回：

```json
{"status":"ok","version":"0.1"}
```

按 `Ctrl+C` 停止服务。

## 2. 环境准备

### 2.1 确认 Python 版本

```bash
python3.12 --version
```

预期为 `Python 3.12.x`。如果系统找不到 `python3.12`，需先安装 Python 3.12，不建议直接用未经验证的其他主版本代替。

### 2.2 创建虚拟环境

```bash
python3.12 -m venv .venv
```

本项目可以不激活虚拟环境，直接使用 `.venv/bin/python` 能更明确地避免调用系统 Python。如需激活：

```bash
source .venv/bin/activate
```

激活后可用 `deactivate` 退出。

### 2.3 安装运行依赖

```bash
.venv/bin/python -m pip install -r requirements.txt
```

`requirements.txt` 包含 FastAPI、Uvicorn、Pydantic、OpenAI SDK 和 PyYAML 等运行依赖。

## 3. 启动和使用

### 3.1 启动后端与页面

```bash
.venv/bin/python -m backend.main
```

默认监听 `0.0.0.0:8000`。页面、Three.js 机器人、WebSocket 通信和日志接口由同一进程提供。

### 3.2 基本功能检查

打开页面后，可按顺序尝试：

1. 输入“你好，挥挥手”，检查表情、动作和文字回复。
2. 输入“前进 20 厘米”，检查机器人位移。
3. 输入“先左转 90 度，再后退 20 厘米，最后挥手说再见”，检查多步任务。
4. 按 `Esc` 或点击“急停”，检查动画、规划和语音是否立即取消。

未配置云端密钥时，项目仍可使用本地规则执行可完整解析的指令。

## 4. 配置云端模型

复制环境变量模板：

```bash
cp .env.example .env
```

编辑 `.env`，至少填写：

```dotenv
DEEPSEEK_API_KEY=你的_API_密钥
```

保存后重启服务。`.env` 已被 Git 忽略，不应将真实密钥写入代码、文档或提交记录。

可用配置如下：

| 变量 | 默认值 | 用途 |
| --- | --- | --- |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | DeepSeek API 地址 |
| `DEEPSEEK_TEXT_MODEL` | `deepseek-flash` | 文本任务模型 |
| `DEEPSEEK_VISION_MODEL` | `deepseek-flash` | 视觉任务模型 |
| `DEEPSEEK_TIMEOUT_SEC` | `10` | 模型请求超时时间，单位为秒 |
| `HOST` | `0.0.0.0` | 服务监听地址 |
| `PORT` | `8000` | 服务端口 |
| `DEFAULT_LANGUAGE` | `zh-CN` | 默认语言，可选 `zh-CN`、`ja-JP` 或 `en-US` |
| `ACCESS_PASSPHRASE` | 空 | WebSocket 会话口令 |
| `MAX_SESSIONS` | `10` | 最大同时会话数，`0` 表示不限制 |
| `RATE_LIMIT_PER_MIN` | `0` | 每会话每分钟请求上限，`0` 表示不限制 |

## 5. 摄像头和语音

- 摄像头功能需通过 `localhost` 或 HTTPS 访问页面，并在浏览器中授权。
- 开启云端模型后，点击“观察”或输入视觉问题才会发送一张压缩图像。
- 语音输入使用浏览器的语音识别能力，实际可用性受浏览器、网络和系统权限影响。
- 语音合成不可用时，页面会降级为字幕，不代表后端启动失败。

## 6. 日志和会话

- 每个浏览器标签页都有独立会话。刷新或重连会创建新会话。
- 日志按会话写入 `logs/` 目录，格式为 JSONL。
- 日志可包含文字输入、语音转写、模型计划、物品描述和计时信息，但不写入图片或音频。
- 页面中的“导出日志”只导出当前会话。
- 日志不会自动删除，其中可能存在隐私内容。

## 7. 运行测试与验收

### 7.1 安装开发依赖

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
```

### 7.2 运行单元和集成测试

```bash
.venv/bin/python -m pytest -q
```

此步不需要 API 密钥。

### 7.3 安装浏览器测试环境

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.tools/browsers"
.venv/bin/playwright install chromium --only-shell
```

`PLAYWRIGHT_BROWSERS_PATH` 只对当前终端会话生效。以后在新终端运行浏览器测试时，需再次设置。

### 7.4 运行检查脚本

先保持主服务运行，再在另一个终端执行：

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.tools/browsers"
.venv/bin/python scripts/smoke.py http://127.0.0.1:8000
.venv/bin/python scripts/browser_check.py
.venv/bin/python -m scripts.acceptance
.venv/bin/python scripts/soak.py
```

`scripts/media_check.py` 会自行启动临时服务，可单独运行：

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.tools/browsers"
.venv/bin/python scripts/media_check.py
```

如果配置了 `ACCESS_PASSPHRASE`，运行页面测试的终端也必须设置相同变量：

```bash
export ACCESS_PASSPHRASE='与 .env 相同的口令'
```

## 8. 公网演示

当本地服务已启动时，可在另一个终端通过 Cloudflare Tunnel 暴露临时 HTTPS 地址：

```bash
.tools/cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8000
```

如果当前检出中没有 `.tools/cloudflared`，需先安装 `cloudflared`，再执行：

```bash
cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8000
```

终端输出的 HTTPS 地址只在当前隧道进程存活期间有效。公开地址前，应在 `.env` 中设置 `ACCESS_PASSPHRASE` 和合理的 `RATE_LIMIT_PER_MIN`，否则获得链接的人都能向机器人发送指令。

## 9. 常见问题

### `python3.12: command not found`

系统未安装 Python 3.12，或解释器不在 `PATH` 中。先用以下命令确认可用解释器：

```bash
command -v python3.12
```

### `No module named ...`

通常是依赖未安装到项目虚拟环境。重新执行：

```bash
.venv/bin/python -m pip install -r requirements.txt
```

### 端口 8000 已被占用

可在 `.env` 中改用其他端口，例如：

```dotenv
PORT=8001
```

重启服务后访问 <http://127.0.0.1:8001>。

### 页面能打开，但机器人不显示

检查浏览器是否支持并开启 WebGL 2。优先使用新版 Chrome，并检查浏览器的硬件加速设置。

### 摄像头或麦克风无法使用

确认页面通过 `localhost` 或 HTTPS 打开，并检查浏览器与系统的摄像头、麦克风权限。通过普通 HTTP 访问局域网 IP 时，浏览器可能禁止媒体设备 API。

### 浏览器测试报告找不到 Chromium

确认安装和运行时使用了同一个 `PLAYWRIGHT_BROWSERS_PATH`：

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.tools/browsers"
.venv/bin/playwright install chromium --only-shell
```

## 10. 日常启动命令

完成首次安装后，每次开发只需：

```bash
cd "/path/to/MAS-based-Embodied-AI-Robot"
.venv/bin/python -m backend.main
```
