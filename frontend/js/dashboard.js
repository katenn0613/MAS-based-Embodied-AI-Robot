const icons = {
  cube: 'M12 2 2.8 7v10l9.2 5 9.2-5V7L12 2Zm0 20V12L3 7m9 5 9-5M7.5 4.5l9.2 5',
  focus: 'M3 9V4h5m8 0h5v5m0 6v5h-5M8 20H3v-5M8 12a4 4 0 1 0 8 0 4 4 0 1 0-8 0',
  full: 'M3 9V3h6m6 0h6v6m0 6v6h-6M9 21H3v-6',
  obstacle: 'M4 6h16v9H4ZM7 15v5m10-5v5M4 12l5-6m-1 9 7-9m-1 9 6-7',
  send: 'm3 4 18 8-18 8 3-8-3-8Zm3 8h14',
  mic: 'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0ZM5 10v2a7 7 0 0 0 14 0v-2m-7 9v3m-3 0h6',
  stop: 'M5 5h14v14H5Z',
  camera: 'M3 7h4l2-3h6l2 3h4v13H3ZM8 13a4 4 0 1 0 8 0 4 4 0 1 0-8 0',
  scan: 'M3 8V4h5m8 0h5v4m0 8v4h-5M8 20H3v-4M2 12h20',
  video: 'M3 6h12v12H3ZM15 10l6-3v10l-6-3',
  network: 'M9 3h6v5H9Zm3 5v4m-7 4v-4h14v4M2 16h6v5H2Zm14 0h6v5h-6Z',
  pulse: 'M2 12h5l3-9 4 18 3-9h5',
  cloud: 'M7 18a5 5 0 1 1-.5-10A6 6 0 0 1 18 10a4 4 0 1 1 0 8Z',
  list: 'M3 6h1m4 0h13M3 12h1m4 0h13M3 18h1m4 0h13',
  download: 'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
  wave: 'M5 12 3 9a1.4 1.4 0 0 1 2-2l4 5-4-7a1.4 1.4 0 0 1 2-1l5 7-3-7a1.4 1.4 0 0 1 2-1l5 9 1-4a1.6 1.6 0 0 1 3 1l-1 8a7 7 0 0 1-12 2L3 14a1.5 1.5 0 0 1 2-2l3 3M16 2l3 2M2 19l2 2',
  forward: 'M12 21V3m-7 7 7-7 7 7',
  turn: 'M4 8h9a7 7 0 0 1 7 7v5M10 2 4 8l6 6',
  cheer: 'm12 2 3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1Z',
  eye: 'M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7Zm10 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z',
  radio: 'M4.9 19.1a10 10 0 0 1 0-14.2m14.2 0a10 10 0 0 1 0 14.2M7.8 16.2a6 6 0 0 1 0-8.4m8.4 0a6 6 0 0 1 0 8.4M12 13a1 1 0 1 0 0-2 1 1 0 0 0 0 2Z',
}
const words = {
  active: ['运行', '実行', 'Active'],
  caption_only: ['语音不可用，已显示字幕', '字幕のみ', 'Captions only'],
  'vision.expired': ['画面已过期', '画像期限切れ', 'Frame expired'],
  'planning.completed': ['规划完成', '計画完了', 'Plan ready'],
  'action.started': ['开始', '開始', 'Start'],
  'action.completed': ['完成', '完了', 'Done'],
  'action.failed': ['失败', '失敗', 'Failed'],
  'action.cancelled': ['取消', '中止', 'Cancelled'],
  'behavior.approved': ['执行计划', '計画を実行', 'Approved'],
  'behavior.proposed': ['动作提案', '計画案', 'Proposed'],
  'intent.detected': ['识别指令', '認識', 'Intent'],
  'config.updated': ['设置已更新', '設定更新', 'Settings changed'],
  'safety.stop': ['安全停止', '安全停止', 'Safety stop'],
  'session.stopped': ['已急停', '緊急停止', 'Stopped'],
  'sensor.obstacle': ['检测到障碍物', '障害物検知', 'Obstacle detected'],
  'sensor.changed': ['传感器更新', 'センサー更新', 'Sensor update'],
  'text.received': ['文字输入', '入力', 'Text'],
  'speech.recognized': ['语音识别', '音声入力', 'Voice'],
  'behavior.rejected': ['未执行', '実行不可', 'Rejected'],
  'planning.failed': ['规划失败', '計画失敗', 'Planning failed'],
  'vision.requested': ['请求画面', '撮影要求', 'Frame requested'],
  'vision.updated': ['视觉更新', '視覚更新', 'Vision updated'],
  'vision.ready': ['预取画面就绪', '先読み画像準備完了', 'Prefetch ready'],
  'vision.cache_hit': ['复用新鲜帧', 'キャッシュ再利用', 'Cache hit'],
  'vision.gesture': ['本地手势', 'ローカルジェスチャー', 'Local gesture'],
  'vision.presence': ['人物状态变化', '人物検知変化', 'Presence changed'],
  'vision.proactive_done': ['主动观察完成', '能動観察完了', 'Proactive vision'],
  'vision.proactive_skipped': ['省额跳过', '節約スキップ', 'Skipped'],
  'audio.vision_cue': ['听觉唤醒视觉', '音声→視覚連携', 'Audio→Vision cue'],
  'audio.barge_in': ['语音打断', '音声割り込み', 'Voice barge-in'],
  explicit: ['显式视觉指令', '明示視覚指示', 'Explicit cue'],
  context: ['上下文视觉线索', '文脈視覚手がかり', 'Context cue'],
  Open_Palm: ['张手/挥手', '手を振る', 'Open palm'],
  Thumb_Up: ['点赞', 'いいね', 'Thumbs up'],
  Victory: ['比耶', 'ピース', 'Victory'],
  cooldown: ['冷却中', 'クールダウン', 'Cooldown'],
  session_limit: ['已达额度上限', '上限到達', 'Budget cap'],
  wake: ['唤醒应答', 'ウェイク応答', 'Wake reply'],
  seen_wave: ['挥手回应', '手振り応答', 'Wave reply'],
  seen_thumb: ['点赞回应', 'いいね応答', 'Thumbs-up reply'],
  seen_victory: ['比耶回应', 'ピース応答', 'Victory reply'],
  liveVoice: ['实时语音', '常時音声', 'Live Voice'],
  wakeWord: ['唤醒「嘿，机器人」', '起動語', 'Wake word'],
  bargeIn: ['允许打断', '割り込み可', 'Barge-in'],
  liveVision: ['实时互动', 'ライブ視覚', 'Live'],
  liveVisionTip: [
    '开启实时视觉互动（本地人脸/手势 + 变化触发省额理解）',
    'リアルタイム視覚インタラクションを切り替え',
    'Toggle live vision (local tracking + change-gated VLM)',
  ],
  visionBudgetReached: [
    '本会话主动视觉额度已达上限，已保留本地头部跟随',
    'セッションの能動視覚上限に達しました（ローカル追跡は継続）',
    'Proactive vision session cap reached (local tracking stays active)',
  ],
  voiceWakeStandby: ['待唤醒「嘿，机器人」', '待機「ねえロボット」', 'Say "Hey Robot"'],
  voiceActiveWindow: ['连续对话', '連続会話', 'Active'],
  voiceFreeListen: ['自由聆听中', '常時リスニング', 'Listening'],
  voiceSpeakingGuard: ['防回声保护', 'エコー防止', 'Echo guard'],
  voiceBargeGuard: ['可语音打断', '割り込み待機', 'Barge-in ready'],
  micDenied: [
    '麦克风权限被拒绝，请在浏览器地址栏允许麦克风',
    'マイク権限が拒否されました',
    'Microphone permission denied',
  ],
  micNetwork: [
    '浏览器语音服务网络不可达（Chrome 需访问语音识别服务）',
    '音声認識ネットワークに接続できません',
    'Browser speech service unreachable',
  ],
  micMissing: [
    '未检测到可用麦克风设备',
    'マイクが見つかりません',
    'No microphone detected',
  ],
  rotate: ['转向', '回転', 'Rotate'],
  move: ['移动', '移動', 'Move'],
  speech: ['语音', '発話', 'Speech'],
  session: ['会话', '接続', 'Session'],
  coordinator: ['协调', '調整', 'Coordinator'],
  obstacle: ['障碍物', '障害物', 'Obstacle'],
  user: ['用户', 'ユーザー', 'User'],
  title: ['具身智能工作台', 'ロボット操作卓', 'Robot Workspace'],
  online: ['已连接', '接続済み', 'Connected'],
  reconnect: ['连接中…', '接続中…', 'Connecting…'],
  busy: ['会话已满', '接続上限', 'Busy'],
  denied: ['口令错误，请刷新', '認証失敗', 'Access denied'],
  cloud: ['云端模型', 'クラウド', 'Cloud'],
  password: ['输入访问口令', 'パスワード', 'Passphrase'],
  scene: ['虚拟场地', 'シミュレーション', 'Virtual arena'],
  reset: ['重置视角', '視点リセット', 'Reset view'],
  full: ['全屏', '全画面', 'Fullscreen'],
  idle: ['待机', '待機', 'Idle'],
  running: ['执行中', '実行中', 'Running'],
  planning: ['规划中', '計画中', 'Planning'],
  blocked: ['前方障碍', '障害物', 'Obstacle'],
  place: ['放置障碍物', '障害物を置く', 'Add obstacle'],
  remove: ['清除障碍物', '障害物を消す', 'Clear obstacle'],
  quick: ['快捷指令', 'コマンド', 'Presets'],
  send: ['发送', '送信', 'Send'],
  talk: ['按住说话', '押して話す', 'Hold to talk'],
  stop: ['急停', '緊急停止', 'Stop'],
  placeholder: ['输入指令，例如「前进 20 厘米」', '例「前進 20 cm」', 'Try “move forward 20 cm”'],
  wave: ['挥手', '手を振る', 'Wave'],
  forward: ['前进 20 厘米', '前進 20 cm', 'Forward 20 cm'],
  turn: ['左转 90°', '左に 90°', 'Left 90°'],
  cheer: ['欢呼', '万歳', 'Cheer'],
  camera: ['视觉感知', 'カメラ', 'Vision'],
  observe: ['观察', '観察', 'Observe'],
  enable: ['开启摄像头', 'カメラをオン', 'Enable camera'],
  disable: ['关闭', 'オフ', 'Close'],
  agents: ['智能体状态', 'エージェント', 'Agents'],
  latency: ['响应延迟', '遅延', 'Latency'],
  events: ['实时事件流', 'イベント', 'Event stream'],
  export: ['导出日志', 'ログ出力', 'Export'],
  needCloud: ['观察需要开启云端模型', 'クラウド接続が必要です', 'Enable cloud first'],
  needKey: ['未配置 DEEPSEEK_API_KEY，使用本地规则', 'API キー未設定', 'No API key configured'],
  camError: ['请开启摄像头并允许访问', 'カメラを許可してください', 'Allow camera access'],
  micError: [
    '语音识别不可用，请检查浏览器和麦克风权限',
    'マイク設定を確認してください',
    'Check browser and microphone permissions',
  ],
  error: ['操作失败', '操作失敗', 'Operation failed'],
  offline: ['离线规则', 'オフライン', 'Offline'],
  stopped: ['已急停', '停止しました', 'Stopped'],
  ready: ['会话已建立', '接続しました', 'Session ready'],
  invalid_action: ['动作参数超限', '範囲外です', 'Out of range'],
  boundary: ['已到场地边界', '境界に到達', 'Arena boundary'],
  rate_limit: ['请求过于频繁', '回数制限', 'Rate limit'],
  startup: ['动作启动', '動作開始', 'Start'],
  audio: ['听觉', '音声', 'Audio'],
  vision: ['视觉', '視覚', 'Vision'],
  memory: ['记忆', '記憶', 'Memory'],
  system1: ['System 1'],
  system2: ['System 2'],
  safety: ['安全', '安全', 'Safety'],
  motion: ['运动', '移動', 'Motion'],
  gesture: ['手势', '動作', 'Gesture'],
  expression: ['表情语音', '表情・発話', 'Face / TTS'],
}
export const $ = (id) => document.getElementById(id)
let lang = 'zh-CN',
  status = 'reconnect',
  last,
  alertTimer,
  token
export const language = () => lang
export const tr = (key) => words[key]?.[['zh-CN', 'ja-JP', 'en-US'].indexOf(lang)] ?? words[key]?.[0] ?? key
export function notice(text, duration = 3200) {
  clearTimeout(alertTimer)
  $('caption').textContent = text
  $('caption').hidden = !text
  alertTimer = setTimeout(() => ($('caption').hidden = true), duration)
}
export function connection(s) {
  status = s
  $('connection').textContent = tr(s)
  $('connection').parentElement.classList.toggle('online', s === 'online')
  for (const id of ['text', 'send', 'export', 'obstacle']) $(id).disabled = s !== 'online'
}
export function translate(value) {
  lang = value
  document.documentElement.lang = lang
  document.querySelectorAll('[data-t]').forEach((el) => (el.textContent = tr(el.dataset.t)))
  document.querySelectorAll('[data-label]').forEach((el) => {
    el.title = tr(el.dataset.label)
    el.setAttribute('aria-label', el.title)
  })
  document
    .querySelectorAll('[data-lang]')
    .forEach((b) => b.classList.toggle('selected', b.dataset.lang === lang))
  $('text').placeholder = tr('placeholder')
  $('text').setAttribute('aria-label', tr('send'))
  connection(status)
  if (last) update(last, false)
}
export function init(sendText) {
  const controls = $('shortcuts').querySelector('.voice-controls')
  for (const key of ['wave', 'forward', 'turn', 'cheer']) {
    const b = document.createElement('button')
    b.innerHTML = '<i data-icon="' + key + '"></i><span data-t="' + key + '"></span>'
    b.onclick = () => sendText(tr(key))
    if (controls) $('shortcuts').insertBefore(b, controls)
    else $('shortcuts').append(b)
  }
  for (const key of [
    'audio',
    'vision',
    'memory',
    'system1',
    'system2',
    'safety',
    'motion',
    'gesture',
    'expression',
  ]) {
    const row = document.createElement('div')
    row.id = 'agent-' + key
    row.innerHTML = '<b class="dot"></b><span data-t="' + key + '"></span>'
    $('agents').append(row)
  }
  for (const [key, title] of Object.entries({
    asr_ms: 'ASR',
    vision_ms: 'Vision',
    llm_ms: 'LLM',
    startup_ms: 'startup',
  })) {
    const metric = document.createElement('div')
    metric.innerHTML = '<span data-t="' + title + '"></span><b id="' + key + '">—</b>'
    $('metrics').append(metric)
  }
  document.querySelectorAll('[data-icon]').forEach((el) => {
    el.innerHTML =
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + icons[el.dataset.icon] + '"/></svg>'
  })
  $('export').onclick = async () => {
    try {
      const result = await fetch('/api/logs/export', { headers: { Authorization: 'Bearer ' + token } })
      if (!result.ok) throw Error()
      const a = document.createElement('a')
      a.href = URL.createObjectURL(await result.blob())
      a.download = 'robolab-' + Date.now() + '.jsonl'
      a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 2000)
    } catch {
      notice(tr('error'))
    }
  }
  translate(lang)
}
export function ready(data) {
  token = data.export_token
  last = null
  $('feed').replaceChildren()
  translate(data.config.language)
}
export function visionBadge(state) {
  const el = $('visionStatus')
  if (!el) return
  if (!state.active || !state.live) {
    el.hidden = true
    return
  }
  el.hidden = false
  const engine = state.detector === 'mediapipe' ? 'MP' : state.detector === 'loading' ? 'MP…' : 'CV'
  const cap = state.budgetLimit ? `${state.budgetUsed}/${state.budgetLimit}` : `${state.budgetUsed}`
  el.textContent = `${engine} · ${state.gate} · ${cap}`
}
export function voiceBadge(state) {
  const el = $('voiceBadge')
  if (!el) return
  if (!state.live) {
    el.hidden = true
    return
  }
  el.hidden = false
  el.classList.toggle('hot', state.mode === 'active_window' || state.mode === 'free_listen')
  if (state.mode === 'wake_standby') el.textContent = tr('voiceWakeStandby')
  else if (state.mode === 'active_window') el.textContent = `${tr('voiceActiveWindow')} ${state.remSec}s`
  else if (state.mode === 'free_listen') el.textContent = tr('voiceFreeListen')
  else if (state.mode === 'barge_guard') el.textContent = tr('voiceBargeGuard')
  else el.textContent = tr('voiceSpeakingGuard')
}
let displayedPose
export function pose(p) {
  if (displayedPose === p) return
  displayedPose = p
  $('x').textContent = p.x_m.toFixed(2)
  $('y').textContent = p.y_m.toFixed(2)
  $('heading').textContent = Math.round(p.heading_deg % 360)
}
function log(event) {
  const { type, source, payload, timestamp_ms } = event
  if (type === 'agent.status' || type === 'action.accepted' || type === 'action.running') return
  const line = document.createElement('div')
  const time = document.createElement('time'),
    who = document.createElement('em'),
    label = document.createElement('span')
  time.textContent = new Date(timestamp_ms).toTimeString().slice(0, 8)
  who.textContent = tr(source)
  const detail = payload.action?.type || payload.type || payload.intent || payload.gesture || payload.reason
  label.textContent =
    type === 'session.started'
      ? tr('ready')
      : payload.text || [tr(type), tr(detail)].filter(Boolean).join(' · ')
  if (payload.reason === 'caption_only') label.textContent = tr('caption_only')
  line.title = source + ' / ' + type
  if (/failed|rejected|stop/.test(type)) line.className = 'warn'
  if (['invalid_action', 'boundary', 'rate_limit'].includes(payload.reason)) notice(tr(payload.reason))
  line.append(time, who, label)
  const feed = $('feed')
  feed.prepend(line)
  if (feed.childElementCount > 150) feed.lastChild.remove()
}
export function update(data, append = true) {
  last = data
  const { event, config, world_state: w, metrics, agents_status: agents } = data
  if (append) log(event)
  $('cloud').disabled = !config.cloud_available
  $('cloud').checked = !config.offline_mode
  $('cloudLabel').title = tr(config.cloud_available ? 'cloud' : 'needKey')
  $('obstacle').setAttribute('aria-pressed', String(config.virtual_obstacle_enabled))
  const place = $('obstacle').querySelector('span')
  place.dataset.t = config.virtual_obstacle_enabled ? 'remove' : 'place'
  place.textContent = tr(place.dataset.t)
  const busy = Object.keys(w.locks).length
  $('state').textContent = tr(
    w.obstacle_ahead
      ? 'blocked'
      : busy
        ? 'running'
        : agents.system2 === 'running' || agents.vision === 'running'
          ? 'planning'
          : 'idle',
  )
  $('state').classList.toggle('alert', w.obstacle_ahead)
  $('state').classList.toggle('active', !!busy)
  const route = config.offline_mode && w.route !== 'system1' ? 'offline' : w.route
  $('route').textContent = tr(route)
  $('route').classList.toggle('offline', route === 'offline')
  $('objects').hidden = !w.detected_objects.length
  $('objects').textContent = w.detected_objects.join(' · ')
  $('objects').title = w.scene_summary
  for (const key of ['asr_ms', 'vision_ms', 'llm_ms', 'startup_ms']) {
    const value = metrics[key]
    $(key).textContent =
      value == null
        ? '—'
        : value >= 1000
          ? (value / 1000).toFixed(2) + ' s'
          : (value < 1 ? '<1' : Math.round(value)) + ' ms'
  }
  let count = 0
  for (const [name, state] of Object.entries(agents)) {
    const node = $('agent-' + name)
    node.title = tr(state)
    node.classList.toggle('lit', state === 'running')
    if (state === 'running') count++
  }
  $('count').textContent = tr('active') + ' ' + count + ' / 9'
}
