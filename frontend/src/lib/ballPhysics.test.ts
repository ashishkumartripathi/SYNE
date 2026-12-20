import { describe, expect, it } from 'vitest'
import {
  DEFAULT_BALL_CONFIG,
  createInitialBallState,
  stepBallPhysics,
  type BallState,
} from './ballPhysics'

describe('ballPhysics boundary, restitution, damping & stability invariants', () => {
  const bounds = { width: 800, height: 600 }

  it('spawns inside viewport bounds and integrates gravity downward', () => {
    const ball = createInitialBallState(bounds, 15, () => 0.4)
    expect(ball.x).toBeGreaterThanOrEqual(ball.radius)
    expect(ball.x).toBeLessThanOrEqual(bounds.width - ball.radius)
    expect(ball.y).toBeGreaterThanOrEqual(ball.radius)

    const next = stepBallPhysics(ball, bounds, 0.016, DEFAULT_BALL_CONFIG, () => 0.5)
    expect(next.vy).toBeGreaterThan(ball.vy)
    expect(next.ageSec).toBeCloseTo(0.016, 4)
  })

  it('bounces off boundaries with restitution and remains strictly bounded under large dt', () => {
    const start: BallState = {
      x: 790,
      y: 590,
      vx: 600,
      vy: 500,
      radius: 15,
      ageSec: 0,
    }
    // Simulate a sudden 2.5s stall: maxDt clamp prevents boundary tunneling
    const stepped = stepBallPhysics(start, bounds, 2.5, DEFAULT_BALL_CONFIG, () => 0.5)
    expect(stepped.x).toBeLessThanOrEqual(bounds.width - start.radius)
    expect(stepped.y).toBeLessThanOrEqual(bounds.height - start.radius)
    expect(stepped.vx).toBeLessThan(0) // reflected off right wall
    expect(stepped.vy).toBeLessThan(0) // reflected off floor
  })

  it('loses kinetic energy over repeated damped bounces until mild impulse floor', () => {
    let ball: BallState = {
      x: 400,
      y: 580,
      vx: 200,
      vy: 0,
      radius: 15,
      ageSec: 0,
    }
    const speed0 = Math.hypot(ball.vx, ball.vy)
    for (let i = 0; i < 30; i += 1) {
      ball = stepBallPhysics(ball, bounds, 1 / 60, {
        ...DEFAULT_BALL_CONFIG,
        gravity: 0,
        impulseMinSpeed: 0,
      })
    }
    const speedLater = Math.hypot(ball.vx, ball.vy)
    expect(speedLater).toBeLessThan(speed0)
  })
})
