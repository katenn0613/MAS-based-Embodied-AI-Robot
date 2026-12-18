const MP_BUNDLE =
  'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.18/vision_bundle.mjs'
const MP_WASM = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.18/wasm'
const FACE_MODEL =
  'https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite'
const GESTURE_MODEL =
  'https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task'

const SUPPORTED_GESTURES = new Set([
  'Open_Palm',
  'Thumb_Up',
  'Victory',
  'Pointing_Up',
  'Closed_Fist',
])

export function createLocalVision() {
  const diffCanvas = document.createElement('canvas')
  diffCanvas.width = 64
  diffCanvas.height = 48
  const diffCtx = diffCanvas.getContext('2d', { willReadFrequently: true })
  let prevGray = null
  let faceDetector = null
  let gestureRecognizer = null
  let mpState = 'idle' // idle | loading | ready | fallback
  let lastGestureName = 'none'
  let gestureStreak = 0
  let lastMotionSeenAt = 0

  async function loadMediaPipe() {
    if (mpState === 'ready' || mpState === 'loading') return mpState === 'ready'
    mpState = 'loading'
    try {
      const timeout = new Promise((_, reject) => setTimeout(() => reject(new Error('timeout')), 9000))
      const mp = await Promise.race([import(MP_BUNDLE), timeout])
      const vision = await Promise.race([mp.FilesetResolver.forVisionTasks(MP_WASM), timeout])
      const [face, gesture] = await Promise.race([
        Promise.all([
          mp.FaceDetector.createFromOptions(vision, {
            baseOptions: { modelAssetPath: FACE_MODEL },
            runningMode: 'VIDEO',
            minDetectionConfidence: 0.55,
          }),
          mp.GestureRecognizer.createFromOptions(vision, {
            baseOptions: { modelAssetPath: GESTURE_MODEL },
            runningMode: 'VIDEO',
            numHands: 1,
            minHandDetectionConfidence: 0.55,
            minHandPresenceConfidence: 0.55,
            minTrackingConfidence: 0.5,
          }),
        ]),
        timeout,
      ])
      faceDetector = face
      gestureRecognizer = gesture
      mpState = 'ready'
      return true
    } catch {
      mpState = 'fallback'
      return false
    }
  }

  function computeMotion(video) {
    diffCtx.drawImage(video, 0, 0, 64, 48)
    const { data } = diffCtx.getImageData(0, 0, 64, 48)
    const gray = new Uint8Array(64 * 48)
    for (let i = 0, p = 0; i < data.length; i += 4, p++) {
      gray[p] = (data[i] * 77 + data[i + 1] * 150 + data[i + 2] * 29) >> 8
    }
    if (!prevGray) {
      prevGray = gray
      return { motion_score: 0, cx: 0, cy: 0 }
    }
    let totalDiff = 0
    let weightedX = 0
    let weightedY = 0
    let weightSum = 0
    for (let y = 0; y < 48; y++) {
      const row = y * 64
      for (let x = 0; x < 64; x++) {
        const d = Math.abs(gray[row + x] - prevGray[row + x])
        totalDiff += d
        if (d > 18) {
          weightedX += (x / 63) * d
          weightedY += (y / 47) * d
          weightSum += d
        }
      }
    }
    prevGray = gray
    const motion_score = Math.min(1, totalDiff / (64 * 48 * 85))
    const cx = weightSum > 0 ? -(weightedX / weightSum - 0.5) * 2 : 0
    const cy = weightSum > 0 ? (weightedY / weightSum - 0.5) * 2 : 0
    return { motion_score, cx, cy }
  }

  function analyze(video, nowMs) {
    const { motion_score, cx, cy } = computeMotion(video)
    if (motion_score > 0.045) lastMotionSeenAt = nowMs
    let person_present = nowMs - lastMotionSeenAt < 3500
    let focus_x = cx
    let focus_y = cy
    let gesture = 'none'
    let detector = 'canvas'

    if (mpState === 'ready' && faceDetector && gestureRecognizer) {
      detector = 'mediapipe'
      try {
        const faces = faceDetector.detectForVideo(video, nowMs)?.detections ?? []
        if (faces.length > 0 && video.videoWidth > 0 && video.videoHeight > 0) {
          const box = faces[0].boundingBox
          const nx = (box.originX + box.width / 2) / video.videoWidth
          const ny = (box.originY + box.height / 2) / video.videoHeight
          person_present = true
          focus_x = Math.max(-1, Math.min(1, -(nx - 0.5) * 2))
          focus_y = Math.max(-1, Math.min(1, (ny - 0.5) * 2))
        } else {
          person_present = false
        }
        const gRes = gestureRecognizer.recognizeForVideo(video, nowMs)
        const top = gRes?.gestures?.[0]?.[0]
        const raw =
          top && top.score >= 0.65 && SUPPORTED_GESTURES.has(top.categoryName)
            ? top.categoryName
            : 'none'
        if (raw !== 'none' && raw === lastGestureName) {
          gestureStreak++
        } else {
          lastGestureName = raw
          gestureStreak = raw === 'none' ? 0 : 1
        }
        if (gestureStreak >= 3) gesture = raw
      } catch {
        detector = 'canvas'
      }
    }

    return {
      detector,
      motion_score: Number(motion_score.toFixed(4)),
      person_present,
      focus_x: Number(focus_x.toFixed(3)),
      focus_y: Number(focus_y.toFixed(3)),
      gesture,
    }
  }

  function reset() {
    prevGray = null
    lastGestureName = 'none'
    gestureStreak = 0
  }

  function close() {
    reset()
    try {
      faceDetector?.close?.()
      gestureRecognizer?.close?.()
    } catch {
      // ignore cleanup errors
    }
    faceDetector = null
    gestureRecognizer = null
    mpState = 'idle'
  }

  return {
    loadMediaPipe,
    analyze,
    reset,
    close,
    get state() {
      return mpState
    },
  }
}
