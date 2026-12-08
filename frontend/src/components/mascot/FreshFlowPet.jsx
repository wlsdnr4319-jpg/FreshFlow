import { useEffect, useMemo, useRef } from 'react'
import { IDLE_ANIMATION_CONFIG, MASCOT_CONFIG, POINTER_TRACKING_CONFIG } from './mascotConfig'
import usePointerTracking from './usePointerTracking'
import useIdleAnimation from './useIdleAnimation'
import './FreshFlowPet.css'

function layerStyle(layer, rotation = 0, isHead = false, isTail = false) {
  return {
    left: `${layer.left}px`, top: `${layer.top}px`, width: `${layer.width}px`, height: `${layer.height}px`,
    ...(isHead ? { '--ff-manual-head-rotation': `${rotation}deg` } : isTail ? { '--ff-manual-tail-rotation': `${rotation}deg` } : { transform: `rotate(${rotation}deg)` }),
    transformOrigin: layer.rotationOrigin ? `${layer.rotationOrigin.x * 100}% ${layer.rotationOrigin.y * 100}%` : undefined,
  }
}

function Eye({ eye, closed, label }) {
  return closed
    ? <path className="ff-pet-eye ff-pet-eye--closed" d={`M ${eye.cx - eye.rx} ${eye.cy} Q ${eye.cx} ${eye.cy + eye.ry * 0.7} ${eye.cx + eye.rx} ${eye.cy}`} aria-label={`${label} closed`} />
    : <ellipse className="ff-pet-eye ff-pet-eye--open" cx={eye.cx} cy={eye.cy} rx={eye.rx} ry={eye.ry} aria-label={`${label} open`} />
}

function MeshLayer({ src, kind, rotation }) {
  const canvasRef = useRef(null)
  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return undefined
    const image = new Image()
    const draw = () => {
      const context = canvas.getContext('2d')
      if (!context) return
      const width = MASCOT_CONFIG.canvas.width
      const height = MASCOT_CONFIG.canvas.height
      const pivotX = kind === 'tail' ? 506 : 753
      const pivotY = kind === 'tail' ? 717 : 676
      context.clearRect(0, 0, width, height)
      if (kind === 'head') {
        const band = 12
        for (let y = 0; y < height; y += band) {
          const strength = Math.min(1, Math.max(0, (pivotY - y) / pivotY)) ** 1.25
          context.save()
          context.translate(pivotX, pivotY)
          context.rotate((rotation * strength * Math.PI) / 180)
          context.translate(-pivotX, -pivotY)
          context.drawImage(image, 0, y, width, band + 1, 0, y, width, band + 1)
          context.restore()
        }
      } else {
        const band = 12
        for (let x = 0; x < width; x += band) {
          const strength = Math.min(1, Math.max(0, (pivotX - x) / pivotX)) ** 1.25
          context.save()
          context.translate(pivotX, pivotY)
          context.rotate((rotation * strength * Math.PI) / 180)
          context.translate(-pivotX, -pivotY)
          context.drawImage(image, x, 0, band + 1, height, x, 0, band + 1, height)
          context.restore()
        }
      }
    }
    image.onload = draw
    image.src = src
    if (image.complete) draw()
    return () => { image.onload = null }
  }, [kind, rotation, src])
  return <canvas ref={canvasRef} className="ff-pet__mesh-layer" width={MASCOT_CONFIG.canvas.width} height={MASCOT_CONFIG.canvas.height} aria-hidden="true" />
}

function ConnectionPatch({ src, type }) {
  const clipPath = type === 'head' ? 'polygon(18% 61%, 82% 61%, 82% 75%, 18% 75%)' : 'polygon(18% 58%, 42% 58%, 42% 84%, 18% 84%)'
  return <img className={`ff-pet__connection-patch ff-pet__connection-patch--${type}`} src={src} alt="" style={{ left: 0, top: 0, width: `${MASCOT_CONFIG.canvas.width}px`, height: `${MASCOT_CONFIG.canvas.height}px`, clipPath }} />
}

function smoothStep(value) {
  const clamped = Math.min(1, Math.max(0, value))
  return clamped * clamped * (3 - 2 * clamped)
}

function unifiedPoint(x, y, headRotation, tailRotation) {
  let nextX = x
  let nextY = y
  const headRadiusX = 570
  const headRadiusY = 470
  const headDistance = Math.sqrt(((x - 753) / headRadiusX) ** 2 + ((y - 440) / headRadiusY) ** 2)
  const headVertical = smoothStep((700 - y) / 230)
  const headWeight = smoothStep(1 - headDistance) * headVertical
  if (headWeight > 0) {
    const angle = (headRotation * headWeight * Math.PI) / 180
    const dx = x - 753
    const dy = y - 676
    nextX += (dx * Math.cos(angle) - dy * Math.sin(angle) + 753 - x) * headWeight
    nextY += (dx * Math.sin(angle) + dy * Math.cos(angle) + 676 - y) * headWeight
  }
  const tailDistance = Math.sqrt(((x - 380) / 360) ** 2 + ((y - 790) / 250) ** 2)
  const tailRootFade = x >= 500 ? 0 : smoothStep((500 - x) / 140)
  const tailWeight = smoothStep(1 - tailDistance) * tailRootFade
  if (tailWeight > 0) {
    const angle = (tailRotation * tailWeight * Math.PI) / 180
    const dx = x - 506
    const dy = y - 717
    nextX += (dx * Math.cos(angle) - dy * Math.sin(angle) + 506 - x) * tailWeight
    nextY += (dx * Math.sin(angle) + dy * Math.cos(angle) + 717 - y) * tailWeight
  }
  return { x: nextX, y: nextY }
}

function drawTriangle(context, image, source, destination) {
  const denominator = (source[1].x - source[0].x) * (source[2].y - source[0].y) - (source[2].x - source[0].x) * (source[1].y - source[0].y)
  if (!denominator) return
  const a = ((destination[1].x - destination[0].x) * (source[2].y - source[0].y) - (destination[2].x - destination[0].x) * (source[1].y - source[0].y)) / denominator
  const c = ((destination[2].x - destination[0].x) * (source[1].x - source[0].x) - (destination[1].x - destination[0].x) * (source[2].x - source[0].x)) / denominator
  const b = ((destination[1].y - destination[0].y) * (source[2].y - source[0].y) - (destination[2].y - destination[0].y) * (source[1].y - source[0].y)) / denominator
  const d = ((destination[2].y - destination[0].y) * (source[1].x - source[0].x) - (destination[1].y - destination[0].y) * (source[2].x - source[0].x)) / denominator
  const e = destination[0].x - a * source[0].x - c * source[0].y
  const f = destination[0].y - b * source[0].x - d * source[0].y
  context.save()
  context.beginPath()
  context.moveTo(destination[0].x, destination[0].y)
  context.lineTo(destination[1].x, destination[1].y)
  context.lineTo(destination[2].x, destination[2].y)
  context.closePath()
  context.clip()
  context.setTransform(a, b, c, d, e, f)
  context.drawImage(image, 0, 0)
  context.restore()
}

function createUnifiedTexture(image) {
  const texture = document.createElement('canvas')
  texture.width = MASCOT_CONFIG.canvas.width
  texture.height = MASCOT_CONFIG.canvas.height
  const context = texture.getContext('2d')
  context.drawImage(image, 0, 0)
  for (const eye of [MASCOT_CONFIG.eyes.left, MASCOT_CONFIG.eyes.right]) {
    const gradient = context.createRadialGradient(eye.cx, eye.cy, 0, eye.cx, eye.cy, Math.max(eye.rx, eye.ry) * 1.8)
    gradient.addColorStop(0, '#f7b86f')
    gradient.addColorStop(0.72, '#f7bd78')
    gradient.addColorStop(1, 'rgba(247,189,120,0)')
    context.fillStyle = gradient
    context.beginPath()
    context.ellipse(eye.cx, eye.cy, eye.rx * 1.65, eye.ry * 1.65, 0, 0, Math.PI * 2)
    context.fill()
  }
  return texture
}

function UnifiedMeshLayer({ src, headRotation, tailRotation }) {
  const canvasRef = useRef(null)
  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return undefined
    const image = new Image()
    const draw = () => {
      const context = canvas.getContext('2d')
      if (!context) return
      const texture = createUnifiedTexture(image)
      const columns = 24
      const rows = 16
      const cellWidth = MASCOT_CONFIG.canvas.width / columns
      const cellHeight = MASCOT_CONFIG.canvas.height / rows
      const vertices = Array.from({ length: rows + 1 }, (_, row) => Array.from({ length: columns + 1 }, (_, column) => {
        const x = column * cellWidth
        const y = row * cellHeight
        return { source: { x, y }, destination: unifiedPoint(x, y, headRotation, tailRotation) }
      }))
      context.clearRect(0, 0, canvas.width, canvas.height)
      for (let row = 0; row < rows; row += 1) {
        for (let column = 0; column < columns; column += 1) {
          const topLeft = vertices[row][column]
          const topRight = vertices[row][column + 1]
          const bottomLeft = vertices[row + 1][column]
          const bottomRight = vertices[row + 1][column + 1]
          drawTriangle(context, texture, [topLeft.source, topRight.source, bottomLeft.source], [topLeft.destination, topRight.destination, bottomLeft.destination])
          drawTriangle(context, texture, [topRight.source, bottomRight.source, bottomLeft.source], [topRight.destination, bottomRight.destination, bottomLeft.destination])
        }
      }
    }
    image.onload = draw
    image.src = src
    if (image.complete) draw()
    return () => { image.onload = null }
  }, [headRotation, src, tailRotation])
  return <canvas ref={canvasRef} className="ff-pet__unified-layer" width={MASCOT_CONFIG.canvas.width} height={MASCOT_CONFIG.canvas.height} aria-hidden="true" />
}

function RigidBodyHead({ layers, visible, eyes, displayEyesClosed }) {
  return <div className="ff-pet__body-head" data-layer="body-head">
    {visible.body && <img className="ff-pet__layer ff-pet__body" src={layers.body.src} alt="" style={layerStyle(layers.body)} data-layer="body" />}
    {visible.head && <div className="ff-pet__head ff-pet__head--integrated" style={layerStyle(layers.head, 0, true)} data-layer="head">
      <img className="ff-pet__layer" src={layers.head.src} alt="" />
      {visible.eyes && <svg className="ff-pet__eyes" viewBox="0 0 1535 1024" aria-label="mascot eyes"><Eye eye={eyes.left} closed={displayEyesClosed} label="left" /><Eye eye={eyes.right} closed={displayEyesClosed} label="right" /></svg>}
    </div>}
  </div>
}

export default function FreshFlowPet({ size = 256, eyesClosed = false, visibleLayers, debug = false, headRotation = 0, tailRotation = 0, layerOverrides = {}, layerSources = {}, className = '', tracking = POINTER_TRACKING_CONFIG, trackingResetToken = 0, trackingDebugRef, renderMode = 'rigid', integrated = false, animation = IDLE_ANIMATION_CONFIG, loginFocused = false, animationDebugRef, eyeOverrides = {}, eyeManualOffset = { x: 0, y: 0 } }) {
  const rootRef = useRef(null)
  const motionRef = useRef(null)
  usePointerTracking({ rootRef, tracking, eyesClosed: eyesClosed || loginFocused, resetToken: trackingResetToken, debugRef: trackingDebugRef })
  const { blinkClosed, isResting } = useIdleAnimation({ rootRef, motionRef, eyesClosed, loginFocused, animation, debugRef: animationDebugRef, resetToken: trackingResetToken })
  const displayEyesClosed = eyesClosed || loginFocused || blinkClosed || isResting
  const visible = useMemo(() => ({ tail: true, body: true, head: true, eyes: true, ...visibleLayers }), [visibleLayers])
  const processedMode = renderMode === 'overlap' || renderMode === 'mesh'
  const baseLayers = processedMode ? MASCOT_CONFIG.processedLayers : MASCOT_CONFIG.layers
  const effectiveOverrides = processedMode ? {} : layerOverrides
  const layers = useMemo(() => Object.fromEntries(Object.entries(baseLayers).map(([name, layer]) => [name, { ...layer, ...effectiveOverrides[name], ...(layerSources[name] ? { src: layerSources[name] } : {}) }])), [baseLayers, effectiveOverrides, layerSources])
  const independentEyes = renderMode === 'rigid' || (renderMode === 'simple-layer' && layerSources.head === MASCOT_CONFIG.layers.head.src)
  const baseEyes = independentEyes ? MASCOT_CONFIG.eyes : MASCOT_CONFIG.processedEyes
  const eyes = useMemo(() => ({
    left: { ...baseEyes.left, ...(eyeOverrides.left ?? {}) },
    right: { ...baseEyes.right, ...(eyeOverrides.right ?? {}) },
    color: baseEyes.color,
  }), [baseEyes, eyeOverrides])
  const scale = size / MASCOT_CONFIG.canvas.width
  const canvasStyle = { width: `${MASCOT_CONFIG.canvas.width}px`, height: `${MASCOT_CONFIG.canvas.height}px`, transform: `scale(${scale})` }
  const unifiedEyePoint = unifiedPoint(793, 413, headRotation, 0)
  const unifiedEyeStyle = renderMode === 'unified-mesh' ? { transform: `translate3d(${unifiedEyePoint.x - 793}px, ${unifiedEyePoint.y - 413}px, 0)` } : undefined
  const integratedRigid = renderMode === 'rigid' && integrated
  return (
    <div ref={rootRef} className={`ff-pet ff-pet--${size} ${className}`.trim()} style={{ width: `${size}px`, height: `${MASCOT_CONFIG.canvas.height * scale}px`, '--ff-pet-scale': scale, '--ff-manual-eye-x': `${eyeManualOffset.x ?? 0}px`, '--ff-manual-eye-y': `${eyeManualOffset.y ?? 0}px` }} data-testid="freshflow-pet">
      <div ref={motionRef} className="ff-pet__motion" style={{ width: `${MASCOT_CONFIG.canvas.width * scale}px`, height: `${MASCOT_CONFIG.canvas.height * scale}px` }}>
      <div className={`ff-pet__canvas${debug ? ' ff-pet__canvas--debug' : ''}`} style={canvasStyle}>
        {renderMode === 'unified-mesh' ? <UnifiedMeshLayer src={MASCOT_CONFIG.layers.body.src} headRotation={headRotation} tailRotation={tailRotation} /> : <>
        {visible.tail && (renderMode === 'mesh' ? <MeshLayer src={layers.tail.src} kind="tail" rotation={tailRotation} /> : <img className="ff-pet__layer ff-pet__tail" src={layers.tail.src} alt="" style={layerStyle(layers.tail, tailRotation, false, true)} data-layer="tail" />)}
        {visible.tail && renderMode === 'overlap' && <ConnectionPatch src={layers.tail.src} type="tail" />}
        {integratedRigid ? <RigidBodyHead layers={layers} visible={visible} eyes={eyes} displayEyesClosed={displayEyesClosed} /> : <>
        {visible.body && <img className="ff-pet__layer ff-pet__body" src={layers.body.src} alt="" style={layerStyle(layers.body)} data-layer="body" />}
        {visible.head && <div className={`ff-pet__head${renderMode === 'mesh' ? ' ff-pet__head--mesh' : ''}`} style={layerStyle(layers.head, renderMode === 'mesh' ? 0 : headRotation, true)} data-layer="head">
          {renderMode === 'mesh' ? <MeshLayer src={layers.head.src} kind="head" rotation={headRotation} /> : <img className="ff-pet__layer" src={layers.head.src} alt="" />}
          {renderMode === 'overlap' && <ConnectionPatch src={layers.head.src} type="head" />}
          {visible.eyes && <svg className={`ff-pet__eyes${renderMode === 'mesh' ? ' ff-pet__eyes--mesh' : ''}`} style={renderMode === 'mesh' ? { transform: `rotate(${headRotation * 0.72}deg)` } : undefined} viewBox="0 0 1535 1024" aria-label="mascot eyes"><Eye eye={eyes.left} closed={displayEyesClosed} label="left" /><Eye eye={eyes.right} closed={displayEyesClosed} label="right" /></svg>}
        </div>}
        </>}
        </>}
        {renderMode === 'unified-mesh' && visible.eyes && <svg className="ff-pet__eyes ff-pet__eyes--unified" style={unifiedEyeStyle} viewBox="0 0 1535 1024" aria-label="mascot eyes"><Eye eye={eyes.left} closed={displayEyesClosed} label="left" /><Eye eye={eyes.right} closed={displayEyesClosed} label="right" /></svg>}
        {debug && <><span className="ff-pet__debug-point ff-pet__debug-point--head" title="head rotation origin" /><span className="ff-pet__debug-point ff-pet__debug-point--tail" title="tail rotation origin" /></>}
      </div>
      </div>
    </div>
  )
}
