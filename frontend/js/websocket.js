export function connect(onMessage, onStatus, translate) {
  let ws,
    retry = 500,
    ready = false
  function open() {
    ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws')
    ws.onmessage = ({ data }) => {
      const { type, payload } = JSON.parse(data)
      if (type === 'auth.required') {
        const key = prompt(translate('password'))
        if (key === null) ws.close(4403)
        else ws.send(key)
        return
      }
      if (type === 'session.ready') {
        ready = true
        retry = 500
        onStatus('online')
      }
      onMessage(type, payload)
    }
    ws.onclose = ({ code }) => {
      ready = false
      onStatus(code === 4403 ? 'denied' : code === 4429 ? 'busy' : 'reconnect')
      if (code !== 4403) {
        setTimeout(open, retry)
        retry = Math.min(10000, retry * 2)
      }
    }
  }
  open()
  return (type, payload = {}) => {
    if (!ready || ws.readyState !== WebSocket.OPEN) return false
    ws.send(JSON.stringify({ type, payload }))
    return true
  }
}
