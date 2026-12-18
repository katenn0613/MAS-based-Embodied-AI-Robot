export function camera(send, notice, tr) {
  const video = document.querySelector('video'),
    button = document.querySelector('#camToggle')
  const observe = document.querySelector('#observe')
  let stream,
    cloud = false
  function refresh() {
    const label = button.querySelector('span')
    label.dataset.t = stream ? 'disable' : 'enable'
    label.textContent = tr(label.dataset.t)
    video.hidden = !stream
    observe.disabled = !stream || !cloud
    observe.title = tr(cloud ? 'observe' : 'needCloud')
  }
  function close() {
    stream?.getTracks().forEach((track) => track.stop())
    video.srcObject = null
    stream = null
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
      if (trigger === 'auto') send('vision.error', { reason: 'camera' })
      return
    }
    const canvas = document.createElement('canvas')
    const ratio = Math.min(1, 512 / Math.max(video.videoWidth, video.videoHeight))
    const width = (canvas.width = Math.round(video.videoWidth * ratio))
    const height = (canvas.height = Math.round(video.videoHeight * ratio))
    canvas.getContext('2d').drawImage(video, 0, 0, width, height)
    const image_b64 = canvas.toDataURL('image/jpeg', 0.8).split(',')[1]
    send('vision.frame', { request_id, image_b64, width, height, trigger })
  }
  observe.onclick = () => capture(crypto.randomUUID(), 'manual')
  window.addEventListener('pagehide', close)
  return {
    capture,
    configure(enabled) {
      cloud = enabled
      refresh()
    },
  }
}
