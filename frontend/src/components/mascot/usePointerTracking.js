import { useEffect } from 'react'
import { MASCOT_CONFIG } from './mascotConfig'

const clamp = (value, min = -1, max = 1) => Math.min(max, Math.max(min, value))
const approach = (current, target, speed, delta) => current + (target - current) * (1 - Math.exp(-speed * delta))
const resetMotionStyles = (root) => Object.entries({ '--ff-pointer-head-x': '0px', '--ff-pointer-head-y': '0px', '--ff-pointer-head-rotation': '0deg', '--ff-pointer-eye-x': '0px', '--ff-pointer-eye-y': '0px' }).forEach(([name, value]) => root.style.setProperty(name, value))

function writeMotion(root, motion) {
  const set = (name, value) => root.style.setProperty(name, value)
  set('--ff-pointer-head-x', `${motion.current.headX}px`)
  set('--ff-pointer-head-y', `${motion.current.headY}px`)
  set('--ff-pointer-head-rotation', `${motion.current.headRotation}deg`)
  set('--ff-pointer-eye-x', `${motion.current.eyeX}px`)
  set('--ff-pointer-eye-y', `${motion.current.eyeY}px`)
}

function writeDebug(debugRef, motion) {
  if (!debugRef?.current) return
  const { current, target, pointer, normalized, active, reducedMotion } = motion
  debugRef.current.textContent = JSON.stringify({
    screen: pointer,
    relative: { x: Math.round(pointer.relativeX * 10) / 10, y: Math.round(pointer.relativeY * 10) / 10 },
    normalized: { x: Number(normalized.x.toFixed(3)), y: Number(normalized.y.toFixed(3)) },
    currentHead: { rotation: Number(current.headRotation.toFixed(2)), x: Number(current.headX.toFixed(2)), y: Number(current.headY.toFixed(2)) },
    targetHead: { rotation: Number(target.headRotation.toFixed(2)), x: Number(target.headX.toFixed(2)), y: Number(target.headY.toFixed(2)) },
    currentEyes: { x: Number(current.eyeX.toFixed(2)), y: Number(current.eyeY.toFixed(2)) },
    targetEyes: { x: Number(target.eyeX.toFixed(2)), y: Number(target.eyeY.toFixed(2)) },
    active,
    reducedMotion,
  }, null, 2)
}

export default function usePointerTracking({ rootRef, tracking, eyesClosed, resetToken = 0, debugRef }) {
  useEffect(() => {
    const root = rootRef.current
    if (!root) return undefined
    if (!tracking?.enabled) {
      resetMotionStyles(root)
      if (debugRef?.current) debugRef.current.textContent = '추적 비활성화'
      return undefined
    }
    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    const motion = {
      current: { headRotation: 0, headX: 0, headY: 0, eyeX: 0, eyeY: 0 },
      target: { headRotation: 0, headX: 0, headY: 0, eyeX: 0, eyeY: 0 },
      pointer: { x: null, y: null, relativeX: 0, relativeY: 0 },
      normalized: { x: 0, y: 0 }, active: false, reducedMotion,
    }
    let frame = 0
    let lastTime = performance.now()
    const clearTarget = () => {
      motion.target = { headRotation: 0, headX: 0, headY: 0, eyeX: 0, eyeY: 0 }
      motion.active = false
      motion.pointer = { x: null, y: null, relativeX: 0, relativeY: 0 }
      motion.normalized = { x: 0, y: 0 }
    }
    const applyPointer = (event) => {
      if (event.pointerType === 'touch' || reducedMotion) return
      const rect = root.getBoundingClientRect()
      const anchorX = rect.left + rect.width * (tracking.anchor?.x ?? 0.5)
      const anchorY = rect.top + rect.height * (tracking.anchor?.y ?? 0.36)
      const deltaX = event.clientX - anchorX
      const deltaY = event.clientY - anchorY
      const limitX = deltaX < 0 ? anchorX : window.innerWidth - anchorX
      const limitY = deltaY < 0 ? anchorY : window.innerHeight - anchorY
      const x = clamp((deltaX / Math.max(limitX, 1)) * (tracking.sensitivity ?? 1))
      const y = clamp((deltaY / Math.max(limitY, 1)) * (tracking.sensitivity ?? 1))
      motion.normalized = { x, y }
      motion.pointer = { x: event.clientX, y: event.clientY, relativeX: event.clientX - anchorX, relativeY: event.clientY - anchorY }
      motion.active = true
      motion.target = {
        headRotation: tracking.headEnabled && !tracking.suspended ? x * (tracking.maxHeadRotation ?? 0) : 0,
        headX: tracking.headEnabled && !tracking.suspended ? x * MASCOT_CONFIG.canvas.width * (tracking.maxHeadOffsetX ?? 0) : 0,
        headY: tracking.headEnabled && !tracking.suspended ? y * MASCOT_CONFIG.canvas.height * (tracking.maxHeadOffsetY ?? 0) : 0,
        eyeX: tracking.eyesEnabled && !tracking.suspended && !eyesClosed ? x * (tracking.maxEyeOffsetX ?? 0) : 0,
        eyeY: tracking.eyesEnabled && !tracking.suspended && !eyesClosed ? y * (tracking.maxEyeOffsetY ?? 0) : 0,
      }
    }
    const onPointerMove = (event) => { root.__ffLastPointer = event; applyPointer(event) }
    const onPointerOut = (event) => { if (!event.relatedTarget) clearTarget() }
    const onBlur = () => clearTarget()
    const onVisibility = () => { if (document.hidden) clearTarget() }
    const tick = (time) => {
      const delta = Math.min((time - lastTime) / 1000, 0.1)
      lastTime = time
      const speed = motion.active ? (tracking.smoothing ?? 10) : (tracking.returnSpeed ?? 12)
      Object.keys(motion.current).forEach((key) => { motion.current[key] = approach(motion.current[key], motion.target[key], speed, delta) })
      writeMotion(root, motion); writeDebug(debugRef, motion)
      frame = window.requestAnimationFrame(tick)
    }
    window.addEventListener('pointermove', onPointerMove, { passive: true })
    window.addEventListener('pointerout', onPointerOut, { passive: true })
    window.addEventListener('blur', onBlur)
    document.addEventListener('visibilitychange', onVisibility)
    clearTarget(); writeMotion(root, motion); writeDebug(debugRef, motion)
    if (root.__ffLastPointer && !tracking.suspended) applyPointer(root.__ffLastPointer)
    frame = window.requestAnimationFrame(tick)
    return () => {
      window.removeEventListener('pointermove', onPointerMove)
      window.removeEventListener('pointerout', onPointerOut)
      window.removeEventListener('blur', onBlur)
      document.removeEventListener('visibilitychange', onVisibility)
      window.cancelAnimationFrame(frame)
      resetMotionStyles(root)
    }
  }, [rootRef, tracking, eyesClosed, resetToken, debugRef])
}
