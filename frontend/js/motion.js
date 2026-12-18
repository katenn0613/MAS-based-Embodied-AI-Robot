const rad = Math.PI / 180
export class Motion {
  constructor(robot, send, capabilities) {
    this.robot = robot
    this.send = send
    this.cap = capabilities
    this.pose = { x_m: 0, y_m: 0, heading_deg: 0 }
    this.robot.obstacle.visible = false
    this.lastReport = 0
  }
  place(enabled) {
    const { x_m, y_m, heading_deg } = this.pose,
      h = heading_deg * rad
    const cube = this.robot.obstacle
    cube.visible = enabled
    cube.position.set(y_m + Math.sin(h) * 0.93, 0, x_m + Math.cos(h) * 0.93)
    cube.rotation.y = h
    this.report()
  }
  sensor(pose = this.pose) {
    const { x_m, y_m, heading_deg } = pose,
      h = heading_deg * rad
    const cube = this.robot.obstacle
    const x = cube.position.z - x_m,
      y = cube.position.x - y_m
    const gap = Math.hypot(x, y) - this.cap.radius_m - 0.3
    const front = x * Math.cos(h) + y * Math.sin(h)
    const side = y * Math.cos(h) - x * Math.sin(h)
    return {
      pose,
      state_source: 'virtual',
      obstacle_ahead: cube.visible && front > 0 && Math.abs(side) < 0.67 && gap <= 0.32,
      obstacle_distance_m: cube.visible ? Math.max(0, gap) : null,
    }
  }
  intersectsObstacle(next) {
    const cube = this.robot.obstacle
    if (!cube.visible) return false
    // Closest point on the full segment, even after a long background-tab pause.
    const dx = next.x_m - this.pose.x_m
    const dy = next.y_m - this.pose.y_m
    const x = cube.position.z - this.pose.x_m
    const y = cube.position.x - this.pose.y_m
    const t = Math.max(0, Math.min(1, (x * dx + y * dy) / (dx * dx + dy * dy || 1)))
    return Math.hypot(x - dx * t, y - dy * t) <= this.cap.radius_m + 0.3
  }
  report() {
    this.send('sensor.update', this.sensor())
    this.lastReport = performance.now()
  }
  run(action, done) {
    const turning = action.type === 'rotate'
    const total = turning ? action.angle_deg : action.distance_m
    const speed = turning ? this.cap.rotation_dps : action.speed_mps
    const base = (Math.abs(total) / speed) * 1000
    const ramp = Math.min(130, base * 0.25),
      duration = base + ramp
    const start = performance.now(),
      initial = { ...this.pose }
    let previous = 0
    const h = initial.heading_deg * rad
    return (now) => {
      // Trapezoidal speed, integrated from the starting pose to avoid drift.
      const t = Math.max(0, Math.min(duration, now - start))
      const d =
        t < ramp ? (t * t) / (2 * ramp) : t > base ? base - (duration - t) ** 2 / (2 * ramp) : t - ramp / 2
      const travel = base ? (total * d) / base : 0
      const next = { ...initial }
      if (turning) next.heading_deg += travel
      else {
        next.x_m += travel * Math.cos(h)
        next.y_m += travel * Math.sin(h)
      }
      const boundary = this.cap.field_size_m / 2 - this.cap.radius_m
      const obstacle =
        !turning && ((total > 0 && this.sensor().obstacle_ahead) || this.intersectsObstacle(next))
      if (obstacle || Math.max(Math.abs(next.x_m), Math.abs(next.y_m)) > boundary) {
        this.report()
        done('failed', obstacle ? 'obstacle' : 'boundary')
        return
      }
      this.pose = next
      const delta = travel - previous
      this.robot.wheels.forEach(
        (w, i) => (w.rotation.x += (turning ? delta * rad * 0.277 * (i ? -1 : 1) : delta) / 0.163),
      )
      previous = travel
      if (t === duration || now - this.lastReport > 100) this.report()
      if (t === duration) done('completed')
    }
  }
}
