export function speech(send, notice, tr, language) {
  const button = document.querySelector('#talk')
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
  const synth = window.speechSynthesis
  let input, voice, released, began
  if (!Recognition) button.title = tr('micError')
  function listen() {
    if (!Recognition) return notice(tr('micError'))
    if (input || voice) return
    const rec = (input = new Recognition())
    rec.lang = language()
    released = null
    began = performance.now()
    rec.onresult = (e) => {
      if (rec !== input || voice) return
      const text = e.results[0][0].transcript
      notice(text)
      send('user.speech', {
        text,
        language: rec.lang,
        asr_latency_ms: Math.round(performance.now() - (released ?? began)),
      })
    }
    rec.onerror = (e) => {
      if (rec === input && e.error !== 'aborted') notice(tr('micError'))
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
    if (!input || released !== null) return
    released = performance.now()
    input.stop()
  }
  button.onpointerdown = (e) => {
    e.preventDefault()
    button.setPointerCapture(e.pointerId)
    listen()
  }
  button.onpointerup = button.onpointercancel = button.onlostpointercapture = release
  button.onkeydown = (e) => {
    if (e.code === 'Space' && !e.repeat) {
      e.preventDefault()
      listen()
    }
  }
  button.onkeyup = (e) => {
    if (e.code === 'Space') release()
  }
  function stop() {
    if (input) {
      const rec = input
      input = null
      rec.abort()
      button.classList.remove('listening')
    }
    if (voice) {
      clearInterval(voice.timer)
      voice = null
      synth?.cancel()
    }
    button.disabled = false
  }
  function say(action, done) {
    stop()
    button.disabled = true
    notice(action.text, Math.max(3400, action.text.length * 225))
    const token = (voice = {})
    const start = performance.now()
    const limit = 3500 + action.text.length * 360
    function finish(reason = '') {
      if (voice !== token) return
      stop()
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
  return {
    say,
    stop,
    get speaking() {
      return !!voice
    },
  }
}
