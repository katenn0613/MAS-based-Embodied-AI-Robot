const WAKE_RE =
  /(?:(?:嘿|嗨|黑|喂|hey|hi)[\s,，、!！。.]*(?:机器人|小\s*r|robot)|(?:ねえ|ヘイ)[\s,，、!！。.]*ロボット)/i
const BARGE_RE =
  /停止|停下|别动|别说了|等一下|打住|先停|急停|^停[!。]?$|\b(?:stop|wait|hold on|quiet)\b|止まって|止めて|ちょっと待って|ストップ/i

export function speech(send, notice, tr, language, onVoiceState = () => {}) {
  const button = document.querySelector('#talk')
  const liveBtn = document.querySelector('#liveVoice')
  const wakeBox = document.querySelector('#wakeWord')
  const bargeBox = document.querySelector('#bargeIn')
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
  const synth = window.speechSynthesis

  let input,
    voice,
    released,
    began,
    live = false,
    wakeEnabled = wakeBox ? wakeBox.checked : true,
    bargeEnabled = bargeBox ? bargeBox.checked : false,
    activeUntil = 0,
    restartTimer = null,
    windowTicker = null,
    errorStreak = 0,
    lastInterimSent = 0

  if (!Recognition) {
    button.title = tr('micError')
    if (liveBtn) liveBtn.title = tr('micError')
  }

  function isActiveWindow(now = performance.now()) {
    return !wakeEnabled || now < activeUntil
  }

  function emitVoiceState() {
    const now = performance.now()
    const remSec = Math.max(0, Math.ceil((activeUntil - now) / 1000))
    let mode = 'idle'
    if (live) {
      if (voice) mode = bargeEnabled ? 'barge_guard' : 'speaking_guard'
      else if (isActiveWindow(now)) mode = wakeEnabled ? 'active_window' : 'free_listen'
      else mode = 'wake_standby'
    }
    onVoiceState({ live, mode, remSec, wakeEnabled, bargeEnabled })
    if (liveBtn) {
      liveBtn.classList.toggle('active', live)
      liveBtn.setAttribute('aria-pressed', String(live))
    }
  }

  function extendWindow(durationMs = 20000) {
    activeUntil = performance.now() + durationMs
    emitVoiceState()
  }

  function clearRestart() {
    if (restartTimer) {
      clearTimeout(restartTimer)
      restartTimer = null
    }
  }

  function mapError(code) {
    if (code === 'not-allowed' || code === 'service-not-allowed') return tr('micDenied')
    if (code === 'network') return tr('micNetwork')
    if (code === 'audio-capture') return tr('micMissing')
    return tr('micError')
  }

  function stopInput() {
    clearRestart()
    if (input) {
      const rec = input
      input = null
      try {
        rec.abort()
      } catch {
        // ignore abort errors
      }
      button.classList.remove('listening')
    }
  }

  function scheduleLiveRestart(delayMs = 260) {
    clearRestart()
    if (!live) return
    if (voice && !bargeEnabled) return
    restartTimer = setTimeout(() => {
      restartTimer = null
      if (live && (!voice || bargeEnabled) && !input) startLiveRecognition()
    }, delayMs)
  }

  function startLiveRecognition() {
    if (!Recognition) {
      setLive(false)
      return notice(tr('micError'))
    }
    if (input) return
    const rec = (input = new Recognition())
    rec.lang = language()
    rec.continuous = true
    rec.interimResults = true
    began = performance.now()

    rec.onresult = (e) => {
      if (rec !== input) return
      errorStreak = 0
      const now = performance.now()
      let interimText = ''
      const finals = []
      for (let i = e.resultIndex ?? 0; i < e.results.length; i++) {
        const res = e.results[i]
        const transcript = (res?.[0]?.transcript || '').trim()
        if (!transcript) continue
        if (res.isFinal !== false) finals.push(transcript)
        else interimText += transcript
      }

      if (voice) {
        if (bargeEnabled) {
          const combined = (finals.join(' ') + ' ' + interimText).trim()
          if (combined && BARGE_RE.test(combined)) {
            stopSpeechOnly()
            send('audio.barge_in', { text: combined, reason: 'voice_barge_in' })
            notice(combined, 1800)
            extendWindow()
          }
        }
        return
      }

      if (interimText) {
        const wakeHit = WAKE_RE.test(interimText)
        if (isActiveWindow(now) || wakeHit) {
          notice('… ' + interimText, 1800)
          if (now - lastInterimSent > 400) {
            lastInterimSent = now
            send('audio.interim', { text: interimText, language: rec.lang })
          }
        }
      }

      for (const text of finals) {
        if (!text) continue
        if (!isActiveWindow(now)) {
          const match = WAKE_RE.exec(text)
          if (!match) continue
          extendWindow()
          const payloadText = text.slice(match.index).trim()
          notice(payloadText)
          send('user.speech', {
            text: payloadText,
            language: rec.lang,
            asr_latency_ms: Math.round(performance.now() - began),
          })
          began = performance.now()
        } else {
          if (wakeEnabled) extendWindow()
          notice(text)
          send('user.speech', {
            text,
            language: rec.lang,
            asr_latency_ms: Math.round(performance.now() - began),
          })
          began = performance.now()
        }
      }
    }

    rec.onerror = (e) => {
      if (rec !== input) return
      if (e.error === 'aborted' || e.error === 'no-speech') return
      errorStreak++
      notice(mapError(e.error), 3600)
      input = null
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed' || errorStreak >= 4) {
        setLive(false)
      } else {
        scheduleLiveRestart(Math.min(3000, 500 * errorStreak))
      }
    }

    rec.onend = () => {
      if (rec === input) input = null
      if (live && (!voice || bargeEnabled)) {
        scheduleLiveRestart(260)
      }
      emitVoiceState()
    }

    try {
      rec.start()
      emitVoiceState()
    } catch {
      input = null
      notice(tr('micError'))
      setLive(false)
    }
  }

  function setLive(enabled, notifyBackend = true) {
    const next = Boolean(enabled)
    if (next && !Recognition) {
      notice(tr('micError'))
      return
    }
    if (live === next) {
      emitVoiceState()
      return
    }
    live = next
    errorStreak = 0
    if (notifyBackend) {
      send('config.update', {
        live_voice_enabled: live,
        wake_word_enabled: wakeEnabled,
        barge_in_enabled: bargeEnabled,
      })
    }
    if (live) {
      activeUntil = wakeEnabled ? 0 : Infinity
      if (!windowTicker) windowTicker = setInterval(emitVoiceState, 1000)
      if (!voice || bargeEnabled) startLiveRecognition()
    } else {
      if (windowTicker) {
        clearInterval(windowTicker)
        windowTicker = null
      }
      activeUntil = 0
      stopInput()
    }
    emitVoiceState()
  }

  function listen() {
    if (!Recognition) return notice(tr('micError'))
    if (live) setLive(false)
    if (input || voice) return
    const rec = (input = new Recognition())
    rec.lang = language()
    rec.interimResults = true
    released = null
    began = performance.now()
    rec.onresult = (e) => {
      if (rec !== input || voice) return
      let interim = ''
      let finalText = ''
      for (let i = 0; i < e.results.length; i++) {
        const res = e.results[i]
        const t = (res?.[0]?.transcript || '').trim()
        if (!t) continue
        if (res.isFinal !== false) finalText += (finalText ? ' ' : '') + t
        else interim += t
      }
      if (interim && !finalText) {
        notice('… ' + interim, 1600)
        const now = performance.now()
        if (now - lastInterimSent > 400) {
          lastInterimSent = now
          send('audio.interim', { text: interim, language: rec.lang })
        }
        return
      }
      if (!finalText) return
      notice(finalText)
      send('user.speech', {
        text: finalText,
        language: rec.lang,
        asr_latency_ms: Math.round(performance.now() - (released ?? began)),
      })
    }
    rec.onerror = (e) => {
      if (rec !== input) return
      input = null
      button.classList.remove('listening')
      if (e.error !== 'aborted') notice(mapError(e.error))
    }
    rec.onend = () => {
      if (rec === input) {
        input = null
        button.classList.remove('listening')
      }
    }
    try {
      rec.start()
      button.classList.add('listening')
    } catch {
      input = null
      notice(tr('micError'))
    }
  }

  function release() {
    if (live || !input || released !== null) return
    released = performance.now()
    input.stop()
  }

  button.onpointerdown = (e) => {
    e.preventDefault()
    try {
      button.setPointerCapture(e.pointerId)
    } catch {
      // ignore pointer capture failure on synthetic events
    }
    listen()
  }
  button.onpointerup = button.onpointercancel = release
  button.onkeydown = (e) => {
    if (e.code === 'Space' && !e.repeat) {
      e.preventDefault()
      listen()
    }
  }
  button.onkeyup = (e) => {
    if (e.code === 'Space') release()
  }

  if (liveBtn) {
    liveBtn.onclick = () => setLive(!live)
  }
  if (wakeBox) {
    wakeBox.onchange = () => {
      wakeEnabled = wakeBox.checked
      activeUntil = wakeEnabled ? 0 : Infinity
      send('config.update', { wake_word_enabled: wakeEnabled })
      emitVoiceState()
    }
  }
  if (bargeBox) {
    bargeBox.onchange = () => {
      bargeEnabled = bargeBox.checked
      send('config.update', { barge_in_enabled: bargeEnabled })
      emitVoiceState()
    }
  }

  function stopSpeechOnly() {
    if (voice) {
      clearInterval(voice.timer)
      voice = null
      synth?.cancel()
    }
    button.disabled = false
    emitVoiceState()
  }

  function stop() {
    if (!live) stopInput()
    else if (!bargeEnabled) stopInput()
    stopSpeechOnly()
    if (live) scheduleLiveRestart(350)
  }

  function say(action, done) {
    if (live && !bargeEnabled) stopInput()
    else if (!live) stopInput()
    stopSpeechOnly()
    button.disabled = true
    notice(action.text, Math.max(3400, action.text.length * 225))
    const token = (voice = {})
    emitVoiceState()
    const start = performance.now()
    const limit = 3500 + action.text.length * 360
    function finish(reason = '') {
      if (voice !== token) return
      stopSpeechOnly()
      if (live) {
        if (wakeEnabled && isActiveWindow()) extendWindow()
        scheduleLiveRestart(350)
      }
      // A browser without system voices can still present the full reply.
      if (reason === 'tts_unavailable') done('completed', 'caption_only')
      else done(reason ? 'failed' : 'completed', reason)
    }
    if (!synth || !window.SpeechSynthesisUtterance) {
      queueMicrotask(() => finish('tts_unavailable'))
      return
    }
    const utter = new SpeechSynthesisUtterance(action.text)
    utter.lang = action.language
    utter.onend = () => finish()
    utter.onerror = () => finish('tts_unavailable')
    token.timer = setInterval(() => {
      const ms = performance.now() - start
      if (ms >= limit) finish('tts_timeout')
      else if (ms > 750 && !synth.speaking && !synth.pending) finish()
    }, 125)
    try {
      synth.speak(utter)
    } catch {
      finish('tts_unavailable')
    }
  }

  emitVoiceState()

  return {
    say,
    stop,
    onLanguageChange() {
      if (live && input) {
        stopInput()
        scheduleLiveRestart(150)
      }
    },
    disconnect() {
      setLive(false, false)
    },
    get speaking() {
      return !!voice
    },
  }
}
