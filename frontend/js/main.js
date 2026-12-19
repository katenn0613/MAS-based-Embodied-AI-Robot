import { createScene } from './robot.js'
import { animate } from './animations.js'
import { Motion } from './motion.js'
import { connect } from './websocket.js'
import { camera } from './camera.js'
import { speech } from './speech.js'
import {
  $,
  tr,
  language,
  translate,
  notice,
  connection,
  init,
  ready,
  pose,
  update,
  visionBadge,
  voiceBadge,
} from './dashboard.js'

let motion,
  cap,
  gesture,
  expression,
  stopping = false,
  clockOffset = 0
const active = new Map(),
  seen = new Set()
const robot = createScene($('view'))
const send = connect(receive, connected, tr)
const cam = camera(send, notice, tr, visionBadge)
const voice = speech(send, notice, tr, language, voiceBadge)
init(sendText)

function connected(status) {
  connection(status)
  if (status !== 'online') {
    cancel([])
    cam.disconnect()
    voice.disconnect()
    motion = null
  }
}
function sendText(text) {
  text = text.trim()
  if (text && !send('user.text', { text, language: language() })) notice(tr('reconnect'))
}
function receive(type, p) {
  switch (type) {
    case 'session.ready':
      seen.clear()
      cap = p.capabilities
      clockOffset = (p.server_time_ms ?? Date.now()) - Date.now()
      motion = new Motion(robot, send, cap)
      stopping = false
      ready(p)
      break
    case 'dashboard.update':
      update(p)
      cam.configure(!p.config.offline_mode, {
        used: p.world_state.vision_budget_used,
        limit: p.world_state.vision_budget_limit,
      })
      break
    case 'camera.capture':
      cam.capture(p.request_id, p.reason === 'cue' ? 'cue' : 'auto')
      break
    case 'vision.ack':
      cam.onAck(p)
      break
    case 'robot.stop':
      cancel(p.resources)
      if (!p.resources.length) {
        stopping = false
        notice(tr('stopped'), 1200)
      }
      break
    case 'robot.command':
      if (!stopping) execute(p)
      break
  }
}
function cancel(resources) {
  const all = !resources.length
  for (const [id, item] of active) {
    if (all || item.resources.some((r) => resources.includes(r))) active.delete(id)
  }
  if (all || resources.includes('speaker')) {
    voice.stop()
    notice('')
  }
  if (all || resources.includes('face')) expression = null
  if (all || resources.some((r) => r.endsWith('_arm'))) gesture = null
  if (all || resources.includes('base')) motion?.report()
}
function execute({ action_id, task_id, action: a, expires_at_ms }) {
  if (seen.has(action_id)) return
  seen.add(action_id)
  if (seen.size > 512) seen.delete(seen.values().next().value)
  function feedback(status, reason = '') {
    send('action.feedback', { action_id, task_id, status, state_source: 'virtual', result: { reason } })
  }
  if (Date.now() + clockOffset > expires_at_ms) return feedback('timeout')
  const item = { resources: [] }
  active.set(action_id, item)
  function done(status = 'completed', reason = '') {
    if (!active.delete(action_id)) return
    if (a.type === 'gesture') gesture = null
    if (a.type === 'expression') expression = null
    feedback(status, reason)
  }
  feedback('accepted')
  const start = performance.now()
  if (a.type === 'move' || a.type === 'rotate') {
    item.resources = ['base']
    item.tick = motion.run(a, done)
  } else if (a.type === 'gesture') {
    const g = cap.gestures[a.gesture_id]
    gesture = { id: a.gesture_id, start, duration: g.duration_ms, emotion: g.expression }
    item.resources = g.resources
    item.tick = (t) => {
      if (t - start >= g.duration_ms) done()
    }
  } else if (a.type === 'expression') {
    expression = a.name
    item.resources = ['face']
    item.tick = (t) => {
      if (t - start >= 1800) done()
    }
  } else if (a.type === 'speech') {
    item.resources = ['speaker']
    voice.say(a, done)
  } else return done('failed', 'unsupported')
  if (active.has(action_id)) feedback('running')
}
function render(t) {
  for (const item of active.values()) item.tick?.(t)
  const mood = expression || gesture?.emotion || (voice.hearing ? 'curious' : 'neutral')
  animate(robot, t, gesture, mood, voice.speaking, cam.lookTarget)
  const p = motion?.pose || { x_m: 0, y_m: 0, heading_deg: 0 }
  pose(p)
  robot.render(p)
  requestAnimationFrame(render)
}
requestAnimationFrame(render)

function stop() {
  stopping = true
  cancel([])
  send('user.stop', { reason: 'user' })
  notice(tr('stopped'), 1200)
}
$('stop').onclick = stop
window.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') stop()
})
$('command').onsubmit = (e) => {
  e.preventDefault()
  sendText($('text').value)
  $('text').value = ''
}
$('reset').onclick = () => robot.reset()
$('full').onclick = async () => {
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await $('stage').requestFullscreen()
  } catch {
    notice(tr('error'))
  }
}
$('obstacle').onclick = () => {
  const enabled = !robot.obstacle.visible
  send('config.update', { virtual_obstacle_enabled: enabled })
  motion?.place(enabled)
}
$('cloud').onchange = () => send('config.update', { offline_mode: !$('cloud').checked })
document.querySelectorAll('[data-lang]').forEach(
  (b) =>
    (b.onclick = () => {
      translate(b.dataset.lang)
      voice.onLanguageChange()
      send('config.update', { language: language() })
    }),
)
