export interface BallState {
  x: number
  y: number
  vx: number
  vy: number
  radius: number
  ageSec: number
}

export interface BallBounds {
  width: number
  height: number
}

export interface BallPhysicsConfig {
  gravity: number
  restitution: number
  damping: number
  maxDt: number
  impulseMinSpeed: number
  impulseVy: number
  impulseVx: number
}

export const DEFAULT_BALL_CONFIG: BallPhysicsConfig = {
  gravity: 210, // subtle gentle downward pull in px/s^2
  restitution: 0.78, // smooth soft bounce preserving partial energy
  damping: 0.992, // gradual velocity decay
  maxDt: 0.05, // cap dt so tab switches or stalls never cause tunneling
  impulseMinSpeed: 38,
  impulseVy: -215,
  impulseVx: 110,
}

export function createInitialBallState(
  bounds: BallBounds,
  radius = 15,
  rng: () => number = Math.random,
): BallState {
  const safeW = Math.max(radius * 4, bounds.width)
  const safeH = Math.max(radius * 4, bounds.height)
  const minX = radius * 1.5
  const maxX = Math.max(minX + 1, safeW - radius * 1.5)
  const x = minX + rng() * (maxX - minX)
  const y = radius + rng() * Math.max(10, safeH * 0.25)
  const vx = (rng() > 0.5 ? 1 : -1) * (55 + rng() * 55)
  const vy = 15 + rng() * 35
  return { x, y, vx, vy, radius, ageSec: 0 }
}

/**
 * Deterministic-capable continuous 2D physics integrator for the ambient
 * roaming sphere. Strictly clamps inside bounds with restitution and damping.
 */
export function stepBallPhysics(
  prev: BallState,
  bounds: BallBounds,
  rawDt: number,
  config: BallPhysicsConfig = DEFAULT_BALL_CONFIG,
  rng: () => number = Math.random,
): BallState {
  const dt = Math.min(Math.max(0, rawDt), config.maxDt)
  if (dt === 0) return prev

  const r = prev.radius
  const w = Math.max(r * 2 + 2, bounds.width)
  const h = Math.max(r * 2 + 2, bounds.height)

  const dampFactor = Math.pow(config.damping, dt * 60)
  let vx = prev.vx * dampFactor
  let vy = (prev.vy + config.gravity * dt) * dampFactor

  let x = prev.x + vx * dt
  let y = prev.y + vy * dt

  // Horizontal wall collisions
  if (x - r < 0) {
    x = r
    vx = Math.abs(vx) * config.restitution
  } else if (x + r > w) {
    x = w - r
    vx = -Math.abs(vx) * config.restitution
  }

  // Vertical ceiling and floor collisions
  let hitFloor = false
  if (y - r < 0) {
    y = r
    vy = Math.abs(vy) * config.restitution
  } else if (y + r > h) {
    y = h - r
    vy = -Math.abs(vy) * config.restitution
    hitFloor = true
  }

  // Gentle periodic impulse if settled softly along the lower boundary
  const speed = Math.hypot(vx, vy)
  if (hitFloor && speed < config.impulseMinSpeed) {
    const dir = rng() > 0.5 ? 1 : -1
    vx += dir * config.impulseVx * (0.65 + rng() * 0.55)
    vy = config.impulseVy * (0.8 + rng() * 0.35)
  }

  return {
    x,
    y,
    vx,
    vy,
    radius: r,
    ageSec: prev.ageSec + dt,
  }
}
