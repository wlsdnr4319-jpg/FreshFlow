import { useEffect, useRef, useState } from 'react'

const randomBetween = (min, max) => min + Math.random() * (max - min)

function setMotionStyles(root, motionRef, values) {
  if (root) {
    root.style.setProperty('--ff-auto-head-rotation', `${values.headRotation}deg`)
    root.style.setProperty('--ff-auto-tail-rotation', `${values.tailRotation}deg`)
  }
  if (motionRef) {
    motionRef.style.setProperty('--ff-breathe-scale', String(values.breathScale))
    motionRef.style.setProperty('--ff-breathe-y', `${values.breathY}px`)
  }
}

export default function useIdleAnimation({ rootRef, motionRef, eyesClosed = false, loginFocused = false, animation, debugRef, resetToken = 0 }) {
  const [blinkClosed, setBlinkClosed] = useState(false)
  const [isResting, setIsResting] = useState(false)
  const blinkClosedRef = useRef(false)
  const restingRef = useRef(false)
  const lastActivityRef = useRef(performance.now())
  const tailActionRef = useRef(null)
  const tailHoverRef = useRef(false)

  useEffect(() => {
    const root = rootRef.current
    const motion = motionRef.current
    if (!root || !motion) return undefined
    const settings = animation
    const resetStyles = () => setMotionStyles(root, motion, { headRotation: 0, tailRotation: 0, breathScale: 1, breathY: 0 })
    if (!settings) { resetStyles(); return undefined }
    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    const automaticEnabled = Boolean(settings?.enabled) && !reducedMotion
    let blinkTimer = 0
    let blinkEndTimer = 0
    let tailTimer = 0
    let restTimer = 0
    let frame = 0
    let stopped = false
    const now = () => performance.now()
    const updateBlink = (value) => { blinkClosedRef.current = value; setBlinkClosed(value) }
    const updateRest = (value) => { restingRef.current = value; setIsResting(value) }
    const canTail = () => automaticEnabled && settings.tailWagEnabled && !loginFocused && !restingRef.current && !document.hidden
    const triggerTail = (continuous = false) => {
      if (!canTail() || tailActionRef.current) return false
      tailActionRef.current = { start: now(), duration: settings.tailDuration, mode: continuous ? 'hover' : 'oneshot' }
      return true
    }
    const startHoverTail = () => {
      tailHoverRef.current = true
      if (!canTail()) return
      if (tailActionRef.current?.mode === 'hover') {
        tailActionRef.current.releaseStart = null
        return
      }
      if (tailActionRef.current) {
        tailActionRef.current.mode = 'hover'
        tailActionRef.current.start = now()
        tailActionRef.current.releaseStart = null
        return
      }
      triggerTail(true)
    }
    const releaseHoverTail = () => {
      tailHoverRef.current = false
      if (tailActionRef.current?.mode === 'hover') tailActionRef.current.releaseStart = now()
    }

    const setStatus = (extra = {}) => {
      if (!debugRef?.current) return
      const elapsed = Math.round((now() - lastActivityRef.current) / 1000)
      debugRef.current.textContent = JSON.stringify({
        state: restingRef.current ? 'resting' : (blinkClosedRef.current ? 'blinking' : 'awake'),
        eyes: eyesClosed || loginFocused || restingRef.current || blinkClosedRef.current ? 'closed' : 'open',
        eyeReason: loginFocused ? 'login-focus' : eyesClosed ? 'manual' : restingRef.current ? 'rest' : blinkClosedRef.current ? 'auto-blink' : 'none',
        loginFocused,
        resting: restingRef.current,
        reducedMotion,
        activitySeconds: elapsed,
        ...extra,
      }, null, 2)
    }
    const clearTimers = () => {
      window.clearTimeout(blinkTimer)
      window.clearTimeout(blinkEndTimer)
      window.clearTimeout(tailTimer)
      window.clearTimeout(restTimer)
    }
    const scheduleRest = () => {
      window.clearTimeout(restTimer)
      if (automaticEnabled && settings.restEnabled && !loginFocused) restTimer = window.setTimeout(() => { if (!stopped && !loginFocused && now() - lastActivityRef.current >= settings.restAfter) updateRest(true) }, settings.restAfter)
    }
    const wake = () => {
      const wasResting = restingRef.current
      lastActivityRef.current = now()
      if (restingRef.current) updateRest(false)
      scheduleRest()
      if (wasResting) {
        if (tailHoverRef.current) startHoverTail()
        else triggerTail()
      }
      setStatus({ nextAction: wasResting ? 'wake-tail' : 'activity-detected' })
    }
    const onActivity = () => { if (!loginFocused) wake() }
    const scheduleBlink = () => {
      if (stopped || !automaticEnabled || !settings.blinkEnabled || eyesClosed || loginFocused || restingRef.current) return
      blinkTimer = window.setTimeout(() => {
        if (document.hidden || eyesClosed || loginFocused || restingRef.current) { scheduleBlink(); return }
        updateBlink(true)
        const duration = randomBetween(settings.blinkMinDuration, settings.blinkMaxDuration)
        blinkEndTimer = window.setTimeout(() => { updateBlink(false); scheduleBlink() }, duration)
      }, randomBetween(settings.blinkMinInterval, settings.blinkMaxInterval))
    }
    const scheduleTail = () => {
      if (stopped || !automaticEnabled || !settings.tailWagEnabled || loginFocused || restingRef.current) return
      tailTimer = window.setTimeout(() => {
        if (!document.hidden && !loginFocused && !restingRef.current && !tailHoverRef.current && !tailActionRef.current) tailActionRef.current = { start: now(), duration: settings.tailDuration, mode: 'oneshot' }
        scheduleTail()
      }, randomBetween(settings.tailMinInterval, settings.tailMaxInterval))
    }
    const tick = (time) => {
      if (stopped) return
      const hidden = document.hidden
      const breathPhase = settings.breathPeriod > 0 ? (time % settings.breathPeriod) / settings.breathPeriod : 0
      const breathing = automaticEnabled && settings.breathingEnabled && !hidden
      const breathWave = (Math.sin(breathPhase * Math.PI * 2) + 1) / 2
      const breathScale = breathing ? 1 + breathWave * settings.breathAmplitude : 1
      const breathY = breathing ? -breathWave * (motion.clientHeight || 0) * settings.breathLift : 0
      const tailAction = tailActionRef.current
      let tailRotation = 0
      if (tailAction && !hidden && automaticEnabled && settings.tailWagEnabled && !loginFocused && !restingRef.current) {
        if (tailAction.mode === 'hover') {
          const phase = (time - tailAction.start) / tailAction.duration
          const releaseProgress = tailAction.releaseStart == null ? 0 : Math.min(1, (time - tailAction.releaseStart) / 280)
          tailRotation = Math.sin(phase * Math.PI * 2 * settings.tailCycles) * settings.tailAngle * (1 - releaseProgress)
          if (tailAction.releaseStart != null && releaseProgress >= 1) tailActionRef.current = null
        } else {
          const progress = Math.min(1, (time - tailAction.start) / tailAction.duration)
          const envelope = progress < 0.82 ? 1 : (1 - progress) / 0.18
          tailRotation = Math.sin(progress * Math.PI * 2 * settings.tailCycles) * settings.tailAngle * Math.max(0, envelope)
          if (progress >= 1) tailActionRef.current = null
        }
      } else if (tailAction && (hidden || loginFocused || restingRef.current)) {
        tailActionRef.current = null
      }
      const headRotation = restingRef.current && !loginFocused ? -settings.restHeadRotation : 0
      setMotionStyles(root, motion, { headRotation, tailRotation, breathScale, breathY })
      setStatus({ nextAction: tailAction ? 'tail-wag' : settings.breathingEnabled ? 'breathing' : 'scheduled' })
      frame = window.requestAnimationFrame(tick)
    }
    const onVisibility = () => {
      if (document.hidden) {
        tailActionRef.current = null
        setMotionStyles(root, motion, { headRotation: 0, tailRotation: 0, breathScale: 1, breathY: 0 })
      } else if (tailHoverRef.current) startHoverTail()
    }
    const onReset = () => { lastActivityRef.current = now(); updateRest(false); updateBlink(false); tailActionRef.current = null; if (tailHoverRef.current) startHoverTail(); else scheduleRest() }
    const onManualBlink = () => {
      if (!automaticEnabled || !settings.blinkEnabled || eyesClosed || loginFocused || restingRef.current) return
      window.clearTimeout(blinkEndTimer); updateBlink(true)
      blinkEndTimer = window.setTimeout(() => updateBlink(false), randomBetween(settings.blinkMinDuration, settings.blinkMaxDuration))
    }
    const onManualTail = () => {
      triggerTail()
    }
    const onManualRest = () => { if (automaticEnabled && settings.restEnabled && !loginFocused) updateRest(true) }
    const onManualWake = () => {
      const wasResting = restingRef.current
      lastActivityRef.current = now(); updateRest(false); tailActionRef.current = null; scheduleRest()
      if (wasResting) {
        if (tailHoverRef.current) startHoverTail()
        else triggerTail()
      }
    }
    const onPetEnter = () => { startHoverTail() }
    const onPetLeave = () => { releaseHoverTail() }
    const onPetClick = () => { if (!tailHoverRef.current) triggerTail() }

    clearTimers(); resetStyles(); onReset()
    if (!automaticEnabled) {
      setStatus({ nextAction: reducedMotion ? 'reduced-motion' : 'disabled' })
      return undefined
    }
    if (automaticEnabled) {
      scheduleBlink(); scheduleTail()
      scheduleRest()
    }
    window.addEventListener('pointermove', onActivity, { passive: true })
    window.addEventListener('click', onActivity, { passive: true })
    window.addEventListener('keydown', onActivity, { passive: true })
    window.addEventListener('touchstart', onActivity, { passive: true })
    document.addEventListener('visibilitychange', onVisibility)
    window.addEventListener('ff-pet-animation-reset', onReset)
    window.addEventListener('ff-pet-animation-blink', onManualBlink)
    window.addEventListener('ff-pet-animation-tail', onManualTail)
    window.addEventListener('ff-pet-animation-rest', onManualRest)
    window.addEventListener('ff-pet-animation-wake', onManualWake)
    root.addEventListener('pointerenter', onPetEnter, { passive: true })
    root.addEventListener('pointerleave', onPetLeave, { passive: true })
    root.addEventListener('mouseleave', onPetLeave, { passive: true })
    root.addEventListener('click', onPetClick, { passive: true })
    frame = window.requestAnimationFrame(tick)
    return () => {
      stopped = true
      clearTimers(); window.cancelAnimationFrame(frame)
      window.removeEventListener('pointermove', onActivity)
      window.removeEventListener('click', onActivity)
      window.removeEventListener('keydown', onActivity)
      window.removeEventListener('touchstart', onActivity)
      document.removeEventListener('visibilitychange', onVisibility)
      window.removeEventListener('ff-pet-animation-reset', onReset)
      window.removeEventListener('ff-pet-animation-blink', onManualBlink)
      window.removeEventListener('ff-pet-animation-tail', onManualTail)
      window.removeEventListener('ff-pet-animation-rest', onManualRest)
      window.removeEventListener('ff-pet-animation-wake', onManualWake)
      root.removeEventListener('pointerenter', onPetEnter)
      root.removeEventListener('pointerleave', onPetLeave)
      root.removeEventListener('mouseleave', onPetLeave)
      root.removeEventListener('click', onPetClick)
      resetStyles()
    }
  }, [animation, eyesClosed, loginFocused, resetToken, rootRef, motionRef, debugRef])

  return { blinkClosed, isResting }
}
