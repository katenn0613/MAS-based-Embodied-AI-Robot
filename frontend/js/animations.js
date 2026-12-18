const { PI, sin } = Math
const smooth = (t) => t * t * (3 - 2 * t)

// shoulder pitch, shoulder roll, elbow pitch, elbow roll, head tilt
const frames = {
  idle: [
    [0, 0, 0.12, -0.12, 0, 0],
    [0.5, -0.05, 0.18, -0.18, 0, -0.027],
    [1, 0, 0.12, -0.12, 0, 0],
  ],
  wave: [
    [0, 0, 0.13, -0.13, 0, 0],
    [0.22, 0.34, 1.7, -0.12, 0.58, 0],
    [0.36, 0.34, 1.7, -0.12, 1.29, 0],
    [0.5, 0.34, 1.7, -0.12, 0.58, 0],
    [0.64, 0.34, 1.7, -0.12, 1.29, 0],
    [0.78, 0.34, 1.7, -0.12, 0.58, 0],
    [1, 0, 0.13, -0.13, 0, 0],
  ],
  cheer: [
    [0, 0, 0.13, -0.13, 0, 0],
    [0.32, 0.25, 2.32, -0.26, 0.34, -0.1],
    [0.5, 0.2, 2.08, -0.26, 0.29, 0],
    [0.68, 0.25, 2.32, -0.26, 0.34, -0.1],
    [1, 0, 0.13, -0.13, 0, 0],
  ],
  shrug: [
    [0, 0, 0.13, -0.13, 0, 0],
    [0.27, -0.15, 0.97, -1.03, 0.92, 0.05],
    [0.74, -0.15, 0.97, -1.03, 0.92, 0.05],
    [1, 0, 0.13, -0.13, 0, 0],
  ],
  sad: [
    [0, 0, 0.13, -0.13, 0, 0],
    [0.45, 0.17, 0.05, -0.09, 0, 0.29],
    [0.78, 0.17, 0.05, -0.09, 0, 0.29],
    [1, 0, 0.13, -0.13, 0, 0],
  ],
  comfort: [
    [0, 0, 0.13, -0.13, 0, 0],
    [0.32, -1, 0.25, -0.65, -0.2, 0.09],
    [0.51, -0.76, 0.25, -0.42, -0.2, 0.16],
    [0.71, -1, 0.25, -0.65, -0.2, 0.09],
    [1, 0, 0.13, -0.13, 0, 0],
  ],
}
function interpolate(id, t) {
  const list = frames[id]
  const index = list.findIndex((frame, i) => i > 0 && frame[0] >= t)
  const a = list[index - 1],
    b = list[index],
    u = smooth((t - a[0]) / (b[0] - a[0]))
  return a.slice(1).map((v, i) => v + (b[i + 1] - v) * u)
}

function drawFace({ ctx: c, map }, emotion, t, speaking) {
  c.fillStyle = '#07090b'
  c.fillRect(0, 0, 256, 128)
  c.lineCap = 'round'
  const sad = ['sad', 'concerned'].includes(emotion)
  const blink = t % 3870 > 3730
  function curve(x, y, w, h, width, color = '#fafaf6') {
    c.strokeStyle = color
    c.lineWidth = width
    c.beginPath()
    c.moveTo(x - w, y)
    c.quadraticCurveTo(x, y + h, x + w, y)
    c.stroke()
  }
  for (const s of [-1, 1]) {
    const x = 128 + s * 48

    c.shadowColor = '#e3e6ea'
    c.shadowBlur = 4
    if (blink) curve(x, 61, 14, 2, 6)
    else if (emotion === 'happy') curve(x, 63, 17, -33, 10)
    else {
      const high = emotion === 'curious' && s > 0
      c.fillStyle = '#fafaf6'
      c.beginPath()
      c.roundRect(x - 7, high ? 30 : 36, 14, high ? 40 : 32, 7)
      c.fill()
      if (sad || high) {
        c.strokeStyle = '#f0f0ec'
        c.lineWidth = 5
        c.beginPath()
        c.moveTo(x - 14, 22 - (sad ? s * 7 : 0))
        c.lineTo(x + 14, 22 + (sad ? s * 7 : 0))
        c.stroke()
      }
    }
    c.shadowBlur = 0
  }
  if (speaking || emotion === 'speaking') {
    c.fillStyle = '#eceae8'
    c.beginPath()
    c.ellipse(128, 91, 15, 8 + sin(t * 0.022) * 6, 0, 0, PI * 2)
    c.fill()
  } else curve(128, sad ? 91 : 80, 13, sad ? -14 : 14, 4)
  c.fillStyle = '#181a1e'
  c.beginPath()
  c.arc(128, 14, 5, 0, 2 * PI)
  c.fill()
  c.fillStyle = '#5f6668'
  c.beginPath()
  c.arc(129, 13, 1.4, 0, 2 * PI)
  c.fill()
  map.needsUpdate = true
}

export function animate(robot, t, gesture, emotion, speaking, look = null) {
  const idle = interpolate('idle', (t % 2000) / 2000)
  const pose = gesture
    ? interpolate(gesture.id, Math.max(0, Math.min(1, (t - gesture.start) / gesture.duration)))
    : idle
  robot.torso.position.y = 0.445 + 0.008 * sin(t * 0.00314)
  const targetYaw = look?.active ? Math.max(-0.45, Math.min(0.45, look.x * 0.42)) : 0
  const targetPitch = look?.active ? Math.max(-0.18, Math.min(0.18, look.y * 0.16)) : 0
  robot.head.rotation.y += (targetYaw - robot.head.rotation.y) * 0.14
  const desiredX = pose[4] + targetPitch
  robot.head.rotation.x += (desiredX - robot.head.rotation.x) * 0.25
  robot.head.position.y = 0.717 + Math.abs(robot.head.rotation.x) * 0.052
  const curiosity = emotion === 'curious' ? Math.min(1, pose[1]) : 0
  robot.head.rotation.z = 0.1 * curiosity + sin(t * 0.0017) * 0.016
  for (const { s, shoulder, elbow, palm, fingers, thumb } of robot.arms) {
    const [pitch, roll, bend, swivel] = gesture?.id === 'wave' && s > 0 ? idle : pose
    const raised = Math.max(0, roll - 0.35)
    shoulder.rotation.set(pitch, -s * raised * 0.16, s * roll)
    shoulder.position.x = s * (0.342 + Math.min(0.048, raised * 0.034))
    elbow.rotation.set(bend, 0, s * swivel)
    const open = gesture?.id === 'cheer' ? 0 : smooth(Math.min(1, (raised + Math.max(0, -pitch - 0.1)) * 1.3))
    // Spread the fingers as the arm rises, then rotate the palm toward the viewer.
    palm.rotation.y = -s * open * 1.36
    thumb.rotation.z = -s * (0.57 + open * 0.5)
    thumb.rotation.x = -0.24 - open * 0.56
    for (const { finger, tip, i } of fingers) {
      finger.rotation.x = -open * i * 0.18
      finger.rotation.z = -s * (0.61 - 0.53 * open)
      tip.rotation.z = -s * (1.1 - 0.97 * open)
    }
  }
  const frame = emotion + ':' + (t % 3870 > 3730)
  if (frame !== robot.face.previous || speaking || robot.face.talking || emotion === 'speaking') {
    drawFace(robot.face, emotion, t, speaking)
    robot.face.previous = frame
    robot.face.talking = speaking
  }
}
