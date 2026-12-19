const BARGE_RE =
  /停止|停下|别动|别说了|等一下|打住|先停|急停|^停[!。]?$|\b(?:stop|wait|hold on|quiet)\b|止まって|止めて|ちょっと待って|ストップ/i
const PURE_STOP_RE =
  /^(?:停止|停下|别动|别说了|等一下|打住|先停|急停|停|stop|wait|hold on|quiet|止まって|止めて|ちょっと待って|ストップ)[!！。.,，\s]*$/i
const PREFERRED_VOICE = /natural|neural|online|google|xiaoxiao|yunxi|tingting|nanami|kyoko|samantha|siri/i

export function speech(send, notice, tr, language, onVoiceState = () => {}) {
  const button = document.querySelector('#talk')
  const liveBtn = document.querySelector('#liveVoice')
  const bargeBox = document.querySelector('#bargeIn')
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
  const synth = window.speechSynthesis

  let input,
    voice,
    released,
    began,
    live = false,
    hearing = false,
    bargeEnabled = bargeBox ? bargeBox.checked : false,
    restartTimer = null,
    endpointTimer = null,
    pendingInterim = '',
    flushing = false,
    errorStreak = 0,
    lastInterimSent = 0,
    lastSentText = '',
    lastSentAt = 0

  if (!Recognition) {
    button.title = tr('micError')
    if (liveBtn) liveBtn.title = tr('micError')
  }

  function pickVoice(lang) {
    if (!synth || typeof synth.getVoices !== 'function') return null
    const voices = synth.getVoices() || []
    if (!voices.length) return null
    const prefix = lang.toLowerCase().split('-')[0]
    const exact = voices.filter((v) => (v.lang || '').toLowerCase() === lang.toLowerCase())
    const pool = exact.length
      ? exact
      : voices.filter((v) => (v.lang || '').toLowerCase().startsWith(prefix))
    if (!pool.length) return null
    return (
      pool.find((v) => PREFERRED_VOICE.test(v.name || '')) ||
      pool.find((v) => v.localService === false) ||
      pool[0]
    )
  }

  function emitVoiceState() {
    let mode = 'idle'
    if (live) {
      if (voice) mode = bargeEnabled ? 'barge_guard' : 'speaking_guard'
      else mode = hearing ? 'hearing' : 'free_listen'
    }
    onVoiceState({ live, mode, hearing, bargeEnabled })
    if (liveBtn) {
      liveBtn.classList.toggle('active', live)
      liveBtn.setAttribute('aria-pressed', String(live))
    }
  }

  function clearTimers() {
    if (restartTimer) {
      clearTimeout(restartTimer)
      restartTimer = null
    }
    if (endpointTimer) {
      clearTimeout(endpointTimer)
      endpointTimer = null
    }
  }

  function mapError(code) {
    if (code === 'not-allowed' || code === 'service-not-allowed') return tr('micDenied')
    if (code === 'network') return tr('micNetwork')
    if (code === 'audio-capture') return tr('micMissing')
    return tr('micError')
  }

  function stopInput() {
    clearTimers()
    pendingInterim = ''
    flushing = false
    hearing = false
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
    emitVoiceState()
  }

  function scheduleLiveRestart(delayMs = 160) {
    if (restartTimer) clearTimeout(restartTimer)
    if (!live) return
    if (voice && !bargeEnabled) return
    restartTimer = setTimeout(() => {
      restartTimer = null
      if (live && (!voice || bargeEnabled) && !input) startLiveRecognition()
    }, delayMs)
  }

  function commitSpeech(text, lang) {
    const cleaned = text.trim()
    if (!cleaned) return false
    const now = performance.now()
    if (cleaned === lastSentText && now - lastSentAt < 1800) return false
    lastSentText = cleaned
    lastSentAt = now
    hearing = false
    notice(cleaned)
    send('user.speech', {
      text: cleaned,
      language: lang,
      asr_latency_ms: Math.round(now - began),
    })
    began = now
    emitVoiceState()
    return true
  }

  function flushInterim(rec) {
    endpointTimer = null
    if (rec !== input || voice || flushing) return
    const text = pendingInterim.trim()
    pendingInterim = ''
    if (!text) {
      hearing = false
      emitVoiceState()
      return
    }
    commitSpeech(text, rec.lang)
    flushing = true
    try {
      rec.stop()
    } catch {
      flushing = false
    }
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
    flushing = false
    pendingInterim = ''
    began = performance.now()

    rec.onresult = (e) => {
      if (rec !== input || flushing) return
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
          const finalJoined = finals.join(' ').trim()
          const combined = (finalJoined || interimText).trim()
          const shouldBarge =
            (combined && BARGE_RE.test(combined)) || (finalJoined && finalJoined.length >= 2)
          if (shouldBarge) {
            stopSpeechOnly()
            send('audio.barge_in', { text: combined, reason: 'voice_barge_in' })
            notice(combined, 1800)
            if (finalJoined && !PURE_STOP_RE.test(finalJoined)) {
              const stripped = finalJoined.replace(BARGE_RE, '').replace(/^[\s,，、!！。]+/, '').trim()
              commitSpeech(stripped || finalJoined, rec.lang)
            }
          }
        }
        return
      }

      if (finals.length) {
        if (endpointTimer) {
          clearTimeout(endpointTimer)
          endpointTimer = null
        }
        pendingInterim = ''
        for (const text of finals) {
          commitSpeech(text, rec.lang)
        }
      }

      if (interimText) {
        if (!hearing) {
          hearing = true
          began = now
          emitVoiceState()
        }
        pendingInterim = interimText
        notice('… ' + interimText, 1800)
        if (now - lastInterimSent > 350) {
          lastInterimSent = now
          send('audio.interim', { text: interimText, language: rec.lang })
        }
        if (endpointTimer) clearTimeout(endpointTimer)
        endpointTimer = setTimeout(() => flushInterim(rec), 720)
      }
    }

    rec.onerror = (e) => {
      if (rec !== input) return
      if (e.error === 'aborted' || e.error === 'no-speech') return
      errorStreak++
      notice(mapError(e.error), 3600)
      clearTimers()
      input = null
      hearing = false
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed' || errorStreak >= 4) {
        setLive(false)
      } else {
        scheduleLiveRestart(Math.min(3000, 500 * errorStreak))
      }
    }

    rec.onend = () => {
      if (rec === input) {
        clearTimers()
        input = null
        hearing = false
        flushing = false
        pendingInterim = ''
      }
      if (live && (!voice || bargeEnabled)) {
        scheduleLiveRestart(140)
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
        barge_in_enabled: bargeEnabled,
      })
    }
    if (live) {
      if (!voice || bargeEnabled) startLiveRecognition()
    } else {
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
        hearing = true
        notice('… ' + interim, 1600)
        const now = performance.now()
        if (now - lastInterimSent > 350) {
          lastInterimSent = now
          send('audio.interim', { text: interim, language: rec.lang })
        }
        return
      }
      if (!finalText) return
      hearing = false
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
      hearing = false
      button.classList.remove('listening')
      if (e.error !== 'aborted') notice(mapError(e.error))
    }
    rec.onend = () => {
      if (rec === input) {
        input = null
        hearing = false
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
    if (!live || !bargeEnabled) stopInput()
    stopSpeechOnly()
    if (live) scheduleLiveRestart(260)
  }

  function say(action, done) {
    if (!live || !bargeEnabled) stopInput()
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
      if (live) scheduleLiveRestart(260)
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
    const chosen = pickVoice(action.language)
    if (chosen) utter.voice = chosen
    utter.rate = 1.05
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
        scheduleLiveRestart(140)
      }
    },
    disconnect() {
      setLive(false, false)
    },
    get speaking() {
      return !!voice
    },
    get hearing() {
      return hearing
    },
  }
}
