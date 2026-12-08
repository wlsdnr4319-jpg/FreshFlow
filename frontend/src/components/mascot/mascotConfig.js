import tailImg from '../../assets/mascot/tail.png'
import bodyBaseImg from '../../assets/mascot/body_base.png'
import headBaseImg from '../../assets/mascot/head_base.png'

export const MASCOT_CONFIG = {
  canvas: { width: 1535, height: 1024 },
  layers: {
    tail: { src: tailImg, left: 193, top: 523, width: 525, height: 480, rotationOrigin: { x: 0.67, y: 0.55 } },
    body: { src: bodyBaseImg, left: 250, top: 360, width: 1075, height: 717 },
    head: { src: headBaseImg, left: 228, top: 14, width: 1151, height: 768, rotationOrigin: { x: 0.50, y: 0.82 } },
  },
  processedLayers: {
    tail: { src: tailImg, left: 0, top: 0, width: 1535, height: 1024, rotationOrigin: { x: 0.33, y: 0.70 } },
    body: { src: bodyBaseImg, left: 0, top: 0, width: 1535, height: 1024 },
    head: { src: headBaseImg, left: 0, top: 0, width: 1535, height: 1024, rotationOrigin: { x: 0.49, y: 0.66 } },
  },
  eyes: {
    left: { cx: 625, cy: 528, rx: 36, ry: 44 },
    right: { cx: 891, cy: 513, rx: 33, ry: 41 },
    color: '#3f1e00',
  },
  processedEyes: {
    left: { cx: 676, cy: 432, rx: 27, ry: 33 },
    right: { cx: 910, cy: 394, rx: 25, ry: 31 },
    color: '#3f1e00',
  },
}

export const DISPLAY_SIZES = [100, 140, 256, 512]

export const POINTER_TRACKING_CONFIG = {
  enabled: true,
  headEnabled: true,
  eyesEnabled: true,
  maxHeadRotation: 8,
  maxHeadOffsetX: 0,
  maxHeadOffsetY: 0,
  maxEyeOffsetX: 5,
  maxEyeOffsetY: 4,
  sensitivity: 1,
  smoothing: 10,
  returnSpeed: 12,
  anchor: { x: 0.5, y: 0.36 },
}

export const IDLE_ANIMATION_CONFIG = {
  enabled: true,
  blinkEnabled: true,
  breathingEnabled: true,
  tailWagEnabled: true,
  restEnabled: true,
  blinkMinInterval: 3000,
  blinkMaxInterval: 7000,
  blinkMinDuration: 120,
  blinkMaxDuration: 180,
  breathPeriod: 3500,
  breathAmplitude: 0.005,
  breathLift: 0.005,
  tailMinInterval: 5000,
  tailMaxInterval: 12000,
  tailAngle: 3,
  tailDuration: 1200,
  tailCycles: 2.5,
  restAfter: 60000,
  restHeadRotation: 3,
}
