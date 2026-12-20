import {
  ACESFilmicToneMapping, InstancedMesh, Material, Mesh, PCFShadowMap, Points, Sprite, Texture, WebGLRenderer,
  type Object3D, type PerspectiveCamera, type Scene
} from 'three'

// A scene owns the resources it passes here. Geometry, maps and materials
// can be shared by multiple meshes within the scene.
export function disposeMeshes(scene: Object3D) {
  const geometry = new Set<Mesh['geometry']>()
  const materials = new Set<Material>()
  const textures = new Set<Texture>()
  scene.traverse(node => {
    if (!(node instanceof Mesh || node instanceof Points || node instanceof Sprite)) return
    if (node instanceof InstancedMesh) node.dispose()
    // Three.js manages the shared billboard geometry used by Sprite.
    if (!(node instanceof Sprite)) geometry.add(node.geometry)
    const list = Array.isArray(node.material) ? node.material : [node.material]
    for (const material of list) materials.add(material)
  })
  for (const material of materials) {
    for (const value of Object.values(material)) {
      if (value instanceof Texture) textures.add(value)
    }
    material.dispose()
  }
  for (const map of textures) map.dispose()
  for (const shape of geometry) shape.dispose()
}

export function createSceneRenderer(canvas: HTMLCanvasElement, cinematic = false) {
  const renderer = new WebGLRenderer({
    canvas, alpha: !cinematic, antialias: !cinematic, powerPreference: cinematic ? 'high-performance' : 'default',
  })
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = PCFShadowMap
  if (cinematic) {
    renderer.toneMapping = ACESFilmicToneMapping
    renderer.toneMappingExposure = 1.12
  }
  return renderer
}

// An update returns true only while another frame is needed. Resume with a
// bounded step so hidden-tab time never advances an animation or camera.
export function mountScene(canvas: HTMLCanvasElement, scene: Scene, camera: PerspectiveCamera,
  update: (seconds: number, elapsed: number) => boolean, maxPixelRatio = 2, onRendered?: () => void,
  renderer = createSceneRenderer(canvas), adaptive = false) {
  let frame = 0
  let last = 0
  let visible = false
  let disposed = false
  let renderScale = 1
  let slowFrames = 0

  function draw(time: number) {
    frame = 0
    if (!visible || document.hidden || disposed) return
    const {clientWidth:w, clientHeight:h} = canvas
    if (!w || !h) return
    const elapsed = last ? (time - last) / 1000 : 0
    if (adaptive) {
      slowFrames = elapsed > .036 ? slowFrames + 1 : 0
      if (slowFrames >= (elapsed > .09 ? 2 : 6) && renderScale > .58) {
        renderScale = Math.max(.58, renderScale - .16)
        slowFrames = 0
      }
    }
    const ratio = Math.min(window.devicePixelRatio, w<400 ? 1.5 : 2, maxPixelRatio) * renderScale
    if (renderer.getPixelRatio() !== ratio) renderer.setPixelRatio(ratio)
    if (canvas.width !== Math.floor(w*ratio) || canvas.height !== Math.floor(h*ratio)) {
      renderer.setSize(w,h,false)
    }
    if (camera.aspect !== w/h) {
      camera.aspect = w/h
      camera.updateProjectionMatrix()
    }
    const again = update(Math.min(elapsed, .05), elapsed)
    renderer.render(scene,camera)
    onRendered?.()
    last = again ? time : 0
    if (again) invalidate()
  }

  function invalidate() {
    if (visible && !document.hidden && !disposed && !frame) frame = requestAnimationFrame(draw)
  }

  function sync() {
    if (visible && !document.hidden) return invalidate()
    cancelAnimationFrame(frame)
    frame = last = 0
  }

  const size = new ResizeObserver(invalidate)
  const view = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting
    sync()
  })
  size.observe(canvas)
  view.observe(canvas)
  document.addEventListener('visibilitychange',sync)
  return {
    invalidate,
    dispose() {
      disposed = true
      size.disconnect()
      view.disconnect()
      document.removeEventListener('visibilitychange',sync)
      cancelAnimationFrame(frame)
      disposeMeshes(scene)
      renderer.dispose()
    }
  }
}
