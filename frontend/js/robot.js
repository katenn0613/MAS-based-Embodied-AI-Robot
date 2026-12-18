import * as T from 'three'
import { OrbitControls } from '../vendor/OrbitControls.js'
import { RoundedBoxGeometry } from '../vendor/RoundedBoxGeometry.js'
import { RoomEnvironment } from '../vendor/RoomEnvironment.js'

const { PI, cos, sin, pow, abs } = Math
const material = (color, roughness = 0.45, metalness = 0.06) =>
  new T.MeshStandardMaterial({ color, roughness, metalness })
const ceramic = material(0xfffdf6, 0.32)
const pearl = material(0xe6e5df, 0.46)
const rubber = material(0x242527, 0.72)
const graphite = material(0x37393d, 0.35, 0.45)
const alloy = material(0xb0b0a9, 0.27, 0.8)
const orange = material(0xff5006, 0.49, 0.15)
const black = material(0x101116, 0.4, 0.15)
const lens = material(0x1a2530, 0.13, 0.63)
const beacon = new T.MeshBasicMaterial({ color: 0xff702b })
const power = (v, n) => Math.sign(v) * pow(abs(v), n)

function add(parent, obj, x = 0, y = 0, z = 0) {
  obj.position.set(x, y, z)
  parent.add(obj)
  return obj
}
const group = (p, ...pos) => add(p, new T.Group(), ...pos)
function mesh(p, g, m, ...pos) {
  const object = add(p, new T.Mesh(g, m), ...pos)
  object.castShadow = object.receiveShadow = true
  return object
}
const box = (p, m, w, h, d, r, ...pos) => mesh(p, new RoundedBoxGeometry(w, h, d, 4, r), m, ...pos)
const cyl = (p, m, r, h, ...pos) => mesh(p, new T.CylinderGeometry(r, r, h, 64), m, ...pos)
function disc(parent, m, r, depth, x, y, z, axis = 'x') {
  const part = cyl(parent, m, r, depth, x, y, z)
  part.rotation[axis === 'x' ? 'z' : 'x'] = PI / 2
  return part
}
function ring(p, m, r, tube, x, y, z) {
  const part = mesh(p, new T.TorusGeometry(r, tube, 12, 64), m, x, y, z)
  part.rotation.y = PI / 2
  return part
}

// Revolve a variable oval section along the Y axis. Shared vertices give smooth
// longitudinal highlights, while repeated control rows preserve machined edges.
function shell(parent, m, profile, n = 2.5, ...pos) {
  const curve = new T.CatmullRomCurve3(profile.map(([y, w, d = w]) => new T.Vector3(w, y, d)))
  const rows = curve.getPoints((profile.length - 1) * 5)
  const verts = [],
    indices = [],
    segments = 80
  rows.forEach(({ x: w, y, z: d }, i) => {
    for (let j = 0; j < segments; j++) {
      const a = (j * 2 * PI) / segments
      verts.push(w * power(sin(a), 2 / n), y, d * power(cos(a), 2 / n))
      if (i) {
        const a = (i - 1) * segments + j,
          b = (i - 1) * segments + ((j + 1) % segments)
        indices.push(a, b, a + segments, b, b + segments, a + segments)
      }
    }
  })
  const geometry = new T.BufferGeometry()
  geometry.setAttribute('position', new T.Float32BufferAttribute(verts, 3))
  geometry.setIndex(indices)
  geometry.computeVertexNormals()
  return mesh(parent, geometry, m, ...pos)
}

function surface(width, height = width) {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const map = new T.CanvasTexture(canvas)
  map.colorSpace = T.SRGBColorSpace
  map.anisotropy = 4
  return { map, ctx: canvas.getContext('2d') }
}

// A curved display with rounded corners. UVs follow the front projection so
// the eyes stay readable even where the glass rolls into the side bezels.
function visor(head, face) {
  const vertices = [],
    uv = [],
    indices = []
  const segments = 96,
    rows = 36
  for (let i = 0; i <= rows; i++) {
    for (let j = 0; j < segments; j++) {
      const t = i / rows,
        a = (j * 2 * PI) / segments
      const u = t * power(cos(a), 0.57),
        v = t * power(sin(a), 0.69)
      const z = 0.368 - 0.076 * u * u - 0.042 * v * v - 0.075 * pow(t, 13)
      vertices.push(0.421 * u, 0.207 * v, z)
      uv.push(0.5 + u * 0.5, 0.5 + v * 0.5)
      if (i) {
        const b = (i - 1) * segments + j,
          c = (i - 1) * segments + ((j + 1) % segments)
        indices.push(b, b + segments, c, c, b + segments, c + segments)
      }
    }
  }
  const geometry = new T.BufferGeometry()
  geometry.setAttribute('position', new T.Float32BufferAttribute(vertices, 3))
  geometry.setAttribute('uv', new T.Float32BufferAttribute(uv, 2))
  geometry.setIndex(indices)
  geometry.computeVertexNormals()
  const screen = material(0x101317, 0.24, 0.4)
  screen.emissive.set(0xffffff)
  screen.emissiveMap = face.map
  screen.envMapIntensity = 0.26
  mesh(head, geometry, screen, 0, 0.275, 0)
}

function buildHead(torso) {
  const head = group(torso, 0, 0.717, 0)
  const face = surface(256, 128)
  // Clamshell with a thin reveal around its perimeter.
  shell(
    head,
    ceramic,
    [
      [0, 0, 0],
      [0.008, 0.22, 0.165],
      [0.031, 0.337, 0.239],
      [0.074, 0.406, 0.285],
      [0.152, 0.447, 0.319],
      [0.282, 0.46, 0.33],
      [0.409, 0.444, 0.319],
      [0.481, 0.399, 0.286],
      [0.522, 0.32, 0.225],
      [0.544, 0.179, 0.131],
      [0.55, 0, 0],
    ],
    3.12,
    0,
    0,
    -0.041,
  )
  visor(head, face)
  for (const s of [-1, 1]) {
    // Flush auditory ports in a recessed annular mount.
    disc(head, graphite, 0.128, 0.042, s * 0.447, 0.256, -0.054)
    ring(head, alloy, 0.114, 0.005, s * 0.469, 0.256, -0.054)
    disc(head, pearl, 0.101, 0.019, s * 0.471, 0.256, -0.054)
    disc(head, ceramic, 0.096, 0.017, s * 0.477, 0.256, -0.054)
    for (let j = -2; j <= 2; j++) {
      for (let k = -2; k <= 2; k++) {
        if (j * j + k * k > 5) continue
        disc(head, graphite, 0.0055, 0.003, s * 0.486, 0.256 + 0.018 * j, -0.054 + 0.018 * k)
      }
    }
    box(head, orange, 0.012, 0.014, 0.041, 0.005, s * 0.487, 0.186, -0.054)
  }
  return { head, face }
}

function label(torso) {
  const tex = surface(512, 160),
    c = tex.ctx
  c.fillStyle = '#202324'
  c.font = 'bold 116px Arial'
  c.fillText('R–01', 8, 127)
  c.fillStyle = '#fa5a16'
  c.fillRect(350, 40, 22, 88)
  c.fillRect(388, 40, 22, 88)
  const mat = new T.MeshBasicMaterial({ map: tex.map, transparent: true, depthWrite: false })
  const decal = mesh(torso, new T.PlaneGeometry(0.171, 0.053), mat, 0.012, 0.353, 0.219)
  decal.castShadow = false
  decal.rotation.x = 0.025
}

function buildTorso(root) {
  const torso = group(root, 0, 0.445, 0)
  // Central spine and two isolated shells, with a floating neck bearing.
  cyl(torso, graphite, 0.163, 0.16, 0, 0.607, 0)
  cyl(torso, alloy, 0.166, 0.023, 0, 0.643, 0)
  cyl(torso, black, 0.149, 0.059, 0, 0.683, 0)
  cyl(torso, orange, 0.15, 0.012, 0, 0.7, 0)
  shell(
    torso,
    ceramic,
    [
      [0.042, 0, 0],
      [0.046, 0.157, 0.149],
      [0.069, 0.203, 0.174],
      [0.17, 0.238, 0.203],
      [0.37, 0.273, 0.219],
      [0.489, 0.281, 0.214],
      [0.549, 0.256, 0.193],
      [0.583, 0.191, 0.155],
      [0.6, 0.131, 0.118],
      [0.601, 0, 0],
    ],
    2.65,
  )
  label(torso)
  // A vertical inlay with status LED and optical range sensor.
  box(torso, graphite, 0.073, 0.119, 0.034, 0.016, 0, 0.2, 0.199)
  disc(torso, black, 0.025, 0.011, 0, 0.222, 0.215, 'z')
  disc(torso, lens, 0.017, 0.01, 0, 0.222, 0.219, 'z')
  box(torso, beacon, 0.026, 0.007, 0.005, 0.002, 0, 0.169, 0.218)
  for (const s of [-1, 1]) {
    for (let i = 0; i < 4; i++)
      box(torso, graphite, 0.007, 0.06, 0.012, 0.003, s * (0.051 + i * 0.018), 0.391, -0.213)
  }
  return torso
}

function buildArm(torso, s) {
  const shoulder = group(torso, s * 0.342, 0.477, 0)
  disc(torso, graphite, 0.081, 0.106, s * 0.299, 0.477, 0)
  mesh(shoulder, new T.SphereGeometry(0.108, 32, 20), graphite)
  disc(shoulder, graphite, 0.102, 0.074, s * 0.018, 0, 0)
  disc(shoulder, black, 0.103, 0.021, s * 0.062, 0, 0)
  disc(shoulder, orange, 0.096, 0.014, s * 0.077, 0, 0)
  disc(shoulder, ceramic, 0.094, 0.039, s * 0.099, 0, 0)
  ring(shoulder, pearl, 0.081, 0.008, s * 0.114, 0, 0)
  disc(shoulder, alloy, 0.036, 0.007, s * 0.12, 0, 0)
  disc(shoulder, graphite, 0.027, 0.009, s * 0.122, 0, 0)
  shell(
    shoulder,
    pearl,
    [
      [-0.205, 0],
      [-0.202, 0.062],
      [-0.18, 0.074],
      [-0.077, 0.091],
      [-0.045, 0.069],
      [-0.042, 0],
    ],
    2.3,
  )
  const elbow = group(shoulder, 0, -0.25, 0)
  disc(elbow, graphite, 0.075, 0.151, 0, 0, 0)
  disc(elbow, black, 0.06, 0.012, s * 0.076, 0, 0)
  disc(elbow, alloy, 0.044, 0.013, s * 0.081, 0, 0)
  disc(elbow, graphite, 0.033, 0.016, s * 0.082, 0, 0)
  shell(
    elbow,
    ceramic,
    [
      [-0.272, 0],
      [-0.27, 0.057],
      [-0.248, 0.073],
      [-0.148, 0.092],
      [-0.088, 0.089],
      [-0.066, 0.074],
      [-0.064, 0],
    ],
    2.35,
  )
  cyl(elbow, graphite, 0.061, 0.034, 0, -0.281, 0)
  cyl(elbow, orange, 0.062, 0.009, 0, -0.291, 0)
  const palm = group(elbow, 0, -0.335, 0),
    fingers = []
  box(palm, rubber, 0.088, 0.096, 0.138, 0.028)
  box(palm, graphite, 0.022, 0.063, 0.109, 0.011, s * 0.04, 0, 0)
  for (let i = -1; i <= 1; i++) {
    const finger = group(palm, 0, -0.038, i * 0.043)
    const tip = group(finger, 0, -0.047, 0)
    box(finger, graphite, 0.041, 0.055, 0.035, 0.012, 0, -0.022, 0)
    box(tip, rubber, 0.038, 0.047, 0.034, 0.012, 0, -0.018, 0)
    fingers.push({ finger, tip, i })
  }
  const thumb = group(palm, -s * 0.032, -0.005, 0.048)
  box(thumb, graphite, 0.04, 0.08, 0.043, 0.019, 0, -0.03, 0)
  return { s, shoulder, elbow, palm, fingers, thumb }
}

function buildBase(root) {
  const base = group(root)
  const wheels = []
  cyl(base, black, 0.228, 0.126, 0, 0.116, 0)
  cyl(base, graphite, 0.157, 0.129, 0, 0.439, 0)
  cyl(base, alloy, 0.178, 0.022, 0, 0.455, 0)
  cyl(base, graphite, 0.189, 0.018, 0, 0.483, 0)
  shell(
    base,
    rubber,
    [
      [0.065, 0, 0],
      [0.077, 0.213, 0.23],
      [0.128, 0.245, 0.297],
      [0.222, 0.252, 0.335],
      [0.245, 0.253, 0.344],
      [0.248, 0, 0],
    ],
    2.52,
  )
  shell(
    base,
    graphite,
    [
      [0.23, 0, 0],
      [0.236, 0.251, 0.345],
      [0.275, 0.269, 0.351],
      [0.294, 0.27, 0.351],
      [0.295, 0, 0],
    ],
    2.52,
  )
  shell(
    base,
    ceramic,
    [
      [0.297, 0, 0],
      [0.298, 0.281, 0.35],
      [0.316, 0.289, 0.354],
      [0.36, 0.28, 0.333],
      [0.402, 0.233, 0.272],
      [0.426, 0.182, 0.189],
      [0.432, 0, 0],
    ],
    2.52,
  )
  box(base, black, 0.212, 0.076, 0.046, 0.022, 0, 0.155, 0.304)
  for (const s of [-1, 1]) {
    disc(base, lens, 0.023, 0.014, s * 0.067, 0.156, 0.325, 'z')
    box(base, beacon, 0.046, 0.009, 0.007, 0.003, s * 0.13, 0.265, 0.333)
    const w = group(base, s * 0.277, 0.163, 0)
    const tyre = mesh(w, new T.TorusGeometry(0.118, 0.045, 22, 64), rubber)
    tyre.rotation.y = PI / 2
    disc(w, rubber, 0.149, 0.089, 0, 0, 0)
    disc(w, graphite, 0.132, 0.104, 0, 0, 0)
    ring(w, alloy, 0.126, 0.006, s * 0.053, 0, 0)
    disc(w, pearl, 0.113, 0.108, 0, 0, 0)
    disc(w, ceramic, 0.105, 0.118, 0, 0, 0)
    disc(w, graphite, 0.053, 0.124, 0, 0, 0)
    disc(w, orange, 0.03, 0.127, 0, 0, 0)
    for (let j = 0; j < 6; j++) {
      const a = (2 * PI * j) / 6
      disc(w, graphite, 0.007, 0.005, s * 0.059, 0.083 * cos(a), 0.083 * sin(a))
    }
    wheels.push(w)
  }
  disc(base, rubber, 0.07, 0.058, 0, 0.07, -0.222)
  return wheels
}

function floor(parent, texture, size, height, x = 0, z = 0) {
  const mat = new T.MeshBasicMaterial({ map: texture.map, transparent: true, depthWrite: false })
  const plane = mesh(parent, new T.PlaneGeometry(size, size), mat, x, height, z)
  plane.rotation.x = -PI / 2
  plane.renderOrder = height * 1000
  plane.castShadow = plane.receiveShadow = false
  return plane
}

function arena(scene, root, size) {
  const grid = surface(2048),
    c = grid.ctx
  c.translate(1024, 1024)
  for (let i = -1024; i <= 1024; i += 64) {
    c.strokeStyle = i % 256 === 0 ? '#71767063' : '#76787230'
    c.lineWidth = i % 256 === 0 ? 1.65 : 1
    c.beginPath()
    c.moveTo(-1024, i)
    c.lineTo(1024, i)
    c.moveTo(i, -1024)
    c.lineTo(i, 1024)
    c.stroke()
    if (i % 256 === 0)
      for (let j = -1024; j <= 1024; j += 256) {
        c.fillStyle = '#73756e91'
        c.fillRect(i - 7, j - 1, 14, 2)
        c.fillRect(i - 1, j - 7, 2, 14)
      }
  }
  const fade = c.createRadialGradient(0, 0, 235, 0, 0, 1050)
  fade.addColorStop(0, 'white')
  fade.addColorStop(0.82, '#ffffff60')
  fade.addColorStop(1, 'transparent')
  c.globalCompositeOperation = 'destination-in'
  c.fillStyle = fade
  c.fillRect(-1024, -1024, 2048, 2048)
  c.globalCompositeOperation = 'source-over'
  c.strokeStyle = '#d8794970'
  c.lineWidth = 4
  c.strokeRect(-1022, -1022, 2044, 2044)
  floor(scene, grid, size, 0)
  const ground = mesh(
    scene,
    new T.PlaneGeometry(40, 40),
    new T.ShadowMaterial({ opacity: 0.06 }),
    0,
    0.0001,
    0,
  )
  ground.rotation.x = -PI / 2
  ground.castShadow = false
  const shade = surface(512),
    pen = shade.ctx
  const ao = pen.createRadialGradient(256, 256, 0, 256, 256, 256)
  for (const [t, a] of [
    [0, 0.78],
    [0.28, 0.54],
    [0.58, 0.19],
    [0.83, 0.042],
    [1, 0],
  ])
    ao.addColorStop(t, 'rgba(29,29,23,' + a + ')')
  pen.fillStyle = ao
  pen.fillRect(0, 0, 512, 512)
  floor(root, shade, 1.67, 0.001).scale.y = 0.87
  for (const side of [-1, 1]) floor(root, shade, 0.32, 0.002, 0.277 * side).scale.y = 1.25
  floor(root, shade, 0.24, 0.002, 0, -0.222)
  const soft = floor(root, shade, 2.2, 0.0005, -0.39, -0.18)
  soft.scale.y = 0.57
  soft.rotation.order = 'YXZ'
  soft.rotation.y = -0.41
  soft.material.opacity = 0.35
}

export function createScene(host) {
  const renderer = new T.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
  renderer.toneMapping = T.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.02
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = T.PCFSoftShadowMap
  host.append(renderer.domElement)
  const scene = new T.Scene(),
    camera = new T.PerspectiveCamera(32, 1, 0.04, 50)
  const env = new RoomEnvironment()
  const generator = new T.PMREMGenerator(renderer)
  scene.environment = generator.fromScene(env, 0.025).texture
  generator.dispose()
  env.dispose()
  scene.environmentIntensity = 0.58
  const controls = new OrbitControls(camera, renderer.domElement)
  let baseFov = 32
  const axes = [...document.querySelectorAll('#pose path')]
  let lastAzimuth, lastPolar
  controls.enableDamping = true
  controls.enablePan = false
  controls.minDistance = 2.45
  controls.maxDistance = 10
  controls.maxPolarAngle = PI * 0.491
  const root = group(scene),
    wheels = buildBase(root),
    torso = buildTorso(root)
  const { head, face } = buildHead(torso)
  const arms = [-1, 1].map((side) => buildArm(torso, side))
  const obstacle = group(scene)
  box(obstacle, orange, 0.52, 0.49, 0.42, 0.044, 0, 0.25, 0)
  for (let i = -1; i <= 1; i++)
    box(obstacle, graphite, 0.082, 0.37, 0.432, 0.008, i * 0.14, 0.25, 0).rotation.z = -0.34
  box(obstacle, rubber, 0.55, 0.054, 0.45, 0.025, 0, 0.037, 0)
  obstacle.visible = false
  arena(scene, root, 8)
  scene.add(new T.HemisphereLight(0xfffcf8, 0xe2dfdb, 0.64))
  const sun = add(scene, new T.DirectionalLight(0xfffaf5, 1.62), 3.8, 7, 4)
  sun.castShadow = true
  sun.shadow.mapSize.set(1024, 1024)
  Object.assign(sun.shadow.camera, { left: -1.85, right: 1.85, top: 1.85, bottom: -1.85, near: 3, far: 14 })
  sun.shadow.normalBias = 0.011
  sun.shadow.bias = -0.0004
  scene.add(sun.target)
  add(scene, new T.DirectionalLight(0xf5f9ff, 2.35), -4, 5, -5)
  function reset() {
    controls.target.set(root.position.x, 0.845, root.position.z)
    camera.position.copy(controls.target).add(new T.Vector3(1.97, 1.12, 3.72))
    controls.update()
  }
  function resize() {
    const { clientWidth: w, clientHeight: h } = host
    if (!w || !h) return
    renderer.setSize(w, h, false)
    camera.aspect = w / h
    camera.fov = baseFov = Math.max(32, Math.min(65, 31 / camera.aspect))
    camera.updateProjectionMatrix()
  }
  new ResizeObserver(resize).observe(host)
  resize()
  reset()
  return {
    root,
    torso,
    head,
    face,
    arms,
    wheels,
    reset,
    obstacle,
    render(pose) {
      // ROS X forward, Y left, positive yaw left.
      const dx = pose.y_m - root.position.x,
        dz = pose.x_m - root.position.z
      root.position.set(pose.y_m, 0, pose.x_m)
      root.rotation.y = T.MathUtils.degToRad(pose.heading_deg)
      controls.target.x += dx
      controls.target.z += dz
      camera.position.x += dx
      camera.position.z += dz
      sun.position.x += dx
      sun.position.z += dz
      sun.target.position.copy(root.position)
      controls.update()
      const want = baseFov + (obstacle.visible ? 9 : 0)
      if (Math.abs(camera.fov - want) > 0.01) {
        camera.fov += (want - camera.fov) * 0.21
        camera.updateProjectionMatrix()
      }
      const az = controls.getAzimuthalAngle(),
        el = controls.getPolarAngle()
      if (az !== lastAzimuth || el !== lastPolar) {
        lastAzimuth = az
        lastPolar = el
        const axesEnds = [
          [0, -21 * sin(el)],
          [21 * cos(az), 21 * sin(az) * cos(el)],
          [-21 * sin(az), 21 * cos(az) * cos(el)],
        ]
        axes.forEach((axis, i) => axis.setAttribute('d', 'M19 25l' + axesEnds[i].join(' ')))
      }
      renderer.render(scene, camera)
    },
  }
}
