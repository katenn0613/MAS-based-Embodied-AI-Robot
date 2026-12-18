import { createLocalVision } from './local_vision.js'

export function camera(send, notice, tr, onStatus = () => {}) {
  const video = document.querySelector('video'),
    button = document.querySelector('#camToggle')
  const observe = document.querySelector('#observe')
  const liveBtn = document.querySelector('#liveVision')
  const local = createLocalVision()
  let stream,
    cloud = false,
    live = false,
    loop = null,
    inFlight = false,
    gate = 'IDLE', // IDLE | MOVING | COOLDOWN
    movingSince = 0,
    settledSince = 0,
    cooldownUntil = 0,
    cooldownMs = 8000,
    budgetUsed = 0,
    budgetLimit = 60,
    lastPresence = null,
    lastPresenceSent = 0,
    lastGestureSent = 0,
    lastDetector = 'canvas',
    lookTarget = { active: false, x: 0, y: 0 }

  function emitStatus() {
    onStatus({
      active: !!stream,
      live,
      detector: local.state === 'loading' ? 'loading' : lastDetector,
      gate,
      budgetUsed,
      budgetLimit,
    })
  }

  function refresh() {
    const label = button.querySelector('span')
    label.dataset.t = stream ? 'disable' : 'enable'
    label.textContent = tr(label.dataset.t)
    video.hidden = !stream
    observe.disabled = !stream || !cloud
    observe.title = tr(cloud ? 'observe' : 'needCloud')
    if (liveBtn) {
      liveBtn.disabled = !stream
      liveBtn.classList.toggle('active', live && !!stream)
      liveBtn.setAttribute('aria-pressed', String(live && !!stream))
      liveBtn.title = tr(stream ? 'liveVisionTip' : 'camError')
    }
    emitStatus()
  }

  function stopLoop() {
    if (loop) {
      clearInterval(loop)
      loop = null
    }
    inFlight = false
    gate = 'IDLE'
    movingSince = 0
    settledSince = 0
    lookTarget = { active: false, x: 0, y: 0 }
    local.reset()
  }

  function setLive(enabled, notifyBackend = true) {
    const next = Boolean(enabled && stream)
    if (live === next) {
      refresh()
      return
    }
    live = next
    if (notifyBackend) send('config.update', { live_vision_enabled: live })
    if (live) {
      local.loadMediaPipe().then(() => emitStatus())
      startLoop()
    } else {
      stopLoop()
    }
    refresh()
  }

  function startLoop() {
    stopLoop()
    if (!live || !stream) return
    loop = setInterval(tick, 180)
  }

  function captureFrame(request_id, trigger = 'auto', maxSize = 512, quality = 0.8) {
    if (!stream || !video.videoWidth) return false
    const canvas = document.createElement('canvas')
    const ratio = Math.min(1, maxSize / Math.max(video.videoWidth, video.videoHeight))
    const width = (canvas.width = Math.round(video.videoWidth * ratio))
    const height = (canvas.height = Math.round(video.videoHeight * ratio))
    canvas.getContext('2d').drawImage(video, 0, 0, width, height)
    const image_b64 = canvas.toDataURL('image/jpeg', quality).split(',')[1]
    return send('vision.frame', { request_id, image_b64, width, height, trigger })
  }

  function tick() {
    if (!live || !stream || !video.videoWidth || document.hidden) return
    const now = performance.now()
    const res = local.analyze(video, now)
    lastDetector = res.detector
    lookTarget = {
      active: res.person_present || res.motion_score > 0.04,
      x: res.focus_x,
      y: res.focus_y,
    }

    const presenceChanged = lastPresence !== null && lastPresence !== res.person_present
    const newlyArrived = lastPresence === false && res.person_present
    const shouldSendGesture = res.gesture !== 'none' && now - lastGestureSent > 1400
    const shouldSendPresence = presenceChanged && now - lastPresenceSent > 1000
    if (shouldSendGesture || shouldSendPresence) {
      if (shouldSendGesture) lastGestureSent = now
      if (shouldSendPresence) lastPresenceSent = now
      send('vision.local', res)
    }
    lastPresence = res.person_present

    if (!cloud || inFlight || (budgetLimit > 0 && budgetUsed >= budgetLimit)) {
      emitStatus()
      return
    }

    if (gate === 'COOLDOWN') {
      if (now >= cooldownUntil) gate = 'IDLE'
    } else if (gate === 'IDLE') {
      if (res.motion_score > 0.075 || newlyArrived) {
        gate = 'MOVING'
        movingSince = now
        settledSince = 0
      }
    } else if (gate === 'MOVING') {
      if (res.motion_score < 0.032) {
        if (!settledSince) settledSince = now
        if (now - settledSince >= 600) {
          sendProactive(now)
        }
      } else {
        settledSince = 0
        if (now - movingSince >= 4000) {
          sendProactive(now)
        }
      }
    }
    emitStatus()
  }

  function sendProactive(now) {
    const id = crypto.randomUUID()
    if (captureFrame(id, 'proactive', 320, 0.65)) {
      inFlight = true
      gate = 'COOLDOWN'
      cooldownUntil = now + cooldownMs
    } else {
      gate = 'IDLE'
    }
  }

  function close() {
    const wasOpen = !!stream
    setLive(false, wasOpen)
    stream?.getTracks().forEach((track) => track.stop())
    video.srcObject = null
    stream = null
    lastPresence = null
    if (wasOpen) send('config.update', { camera_active: false })
    refresh()
  }

  button.onclick = async () => {
    if (stream) return close()
    button.disabled = true
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, facingMode: 'user' },
        audio: false,
      })
      video.srcObject = stream
      stream.getVideoTracks()[0].onended = close
      await video.play()
      send('config.update', { camera_active: true })
    } catch {
      close()
      notice(tr('camError'))
    } finally {
      refresh()
      button.disabled = false
    }
  }

  function capture(request_id, trigger = 'auto') {
    if (!cloud || !stream || !video.videoWidth) {
      notice(tr('camError'))
      if (trigger === 'auto' || trigger === 'cue') send('vision.error', { reason: 'camera' })
      return
    }
    captureFrame(request_id, trigger, 512, 0.8)
  }

  function onAck(ack) {
    inFlight = false
    if (typeof ack.cooldown_ms === 'number') cooldownMs = ack.cooldown_ms
    cooldownUntil = performance.now() + cooldownMs
    if (typeof ack.budget_used === 'number') budgetUsed = ack.budget_used
    if (typeof ack.budget_limit === 'number') budgetLimit = ack.budget_limit
    if (ack.reason === 'session_limit') {
      notice(tr('visionBudgetReached'), 4000)
    }
    emitStatus()
  }

  observe.onclick = () => capture(crypto.randomUUID(), 'manual')
  if (liveBtn) {
    liveBtn.onclick = () => setLive(!live)
  }
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      local.reset()
      gate = 'IDLE'
      lookTarget = { active: false, x: 0, y: 0 }
    }
  })
  window.addEventListener('pagehide', () => {
    close()
    local.close()
  })

  return {
    capture,
    onAck,
    get lookTarget() {
      return lookTarget
    },
    configure(enabled, budget) {
      cloud = enabled
      if (budget) {
        budgetUsed = budget.used ?? budgetUsed
        budgetLimit = budget.limit ?? budgetLimit
      }
      refresh()
    },
    disconnect() {
      cloud = false
      setLive(false, false)
    },
  }
}
