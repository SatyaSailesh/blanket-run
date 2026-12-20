import {
  Box3, BufferAttribute, BufferGeometry, CanvasTexture, CatmullRomCurve3, DirectionalLight, FogExp2, HemisphereLight, Matrix4,
  MathUtils, Mesh, MeshBasicMaterial, PerspectiveCamera, PlaneGeometry, Points, PointsMaterial, Quaternion,
  Ray, Raycaster, Scene, SpotLight, Vector2, Vector3,
} from 'three'
import { createSceneRenderer, mountScene } from './scene'
import { loadWinterAssets, type WinterAssets } from './winterAssets'
import { addWinterGround, checkpointSnow, groundHeight, roadElevation } from './winterGround'
import { addStop, addStreetlight, softFalloff } from './winterScenery'
import { addWoodland } from './winterWoodland'
import { requestCargo, type CargoPhase } from './requestCargo'

const roadX = (z: number) => 8 * Math.sin(z * .024) + 2.4 * Math.sin(z * .058)
const ground = groundHeight(roadX)

export async function mountWinterJourney(canvas: HTMLCanvasElement, section: HTMLElement, ready: (value: boolean) => void,
  signal: AbortSignal, interaction: {activate: () => void; phase: () => CargoPhase}) {
  const renderer = createSceneRenderer(canvas, true)
  let assets: WinterAssets
  try {
    assets = await loadWinterAssets(renderer)
  } catch (error) {
    renderer.dispose()
    throw error
  }
  if (signal.aborted || renderer.getContext().isContextLost()) {
    assets.dispose()
    renderer.dispose()
    return
  }

  const scene = new Scene()
  const { truck, wheels, wheelRadius, rearOverhang } = assets.vehicle
  const advanceCargo = requestCargo(assets.vehicle)
  scene.add(truck)
  scene.background = assets.sky
  scene.backgroundIntensity = .52
  scene.backgroundBlurriness = .022
  scene.backgroundRotation.y = -.62
  scene.environment = assets.sky
  scene.environmentRotation.y = -.62
  scene.environmentIntensity = .44
  scene.fog = new FogExp2(0x687d99, .0105)
  // A far plane supplies photographic peaks while the near road, trees and truck retain real depth.
  const mountains = new Mesh(new PlaneGeometry(630, 214), new MeshBasicMaterial({
    map: assets.vista, color: 0xd5dce5, fog: false, toneMapped: false,
  }))
  mountains.position.set(-95, 14, -305)
  scene.add(mountains)

  const camera = new PerspectiveCamera(44, 1, .15, 390)
  scene.add(new HemisphereLight(0xbccde4, 0x535765, .76))
  const sun = new DirectionalLight(0xc3d1e5, 1.16)
  sun.castShadow = true
  sun.shadow.mapSize.set(768, 768)
  Object.assign(sun.shadow.camera, { left: -22, right: 22, top: 22, bottom: -22, far: 96 })
  sun.shadow.radius = 2.2
  sun.shadow.normalBias = .028
  scene.add(sun, sun.target)

  const centre = { x: roadX(-87) + 10.1, z: -87 }
  const shelter = { x: roadX(-155) + 10.0, z: -155 }
  const wetLight = addWinterGround(scene, roadX, ground, assets.forest, assets.road, assets.snow, [centre, shelter])
  const updateWoodland = addWoodland(scene, assets, roadX, ground)
  addStop(scene, 'COLLECTION CENTRE', centre.x, ground(centre.x, centre.z), centre.z, 9.2, assets.stone, true)
  addStop(scene, 'COMMUNITY SHELTER', shelter.x, ground(shelter.x, shelter.z), shelter.z, 12.5, assets.stone, true, assets.snow)

  const mist = softFalloff()
  const fixtures = [-12, -36, -65, -84, -108, -133, -146].map(z => {
    const x = roadX(z) + 5.55
    return addStreetlight(scene, x, z, ground(x, z), roadX(z), mist)
  })
  const pool = new SpotLight(0xffc18a, 270, 17, .86, .81)
  scene.add(pool, pool.target)

  const contact = mist ? new Mesh(new PlaneGeometry(4.2, 10.5).rotateX(-Math.PI / 2), new MeshBasicMaterial({
    map: mist, color: 0x151a20, transparent: true, opacity: .5, depthWrite: false,
  })) : null
  if (contact) scene.add(contact)

  const flakes = new Float32Array(225 * 3)
  for (let i = 0; i < flakes.length; i += 3) {
    flakes[i] = (Math.random() - .5) * 52
    flakes[i + 1] = Math.random() * 18
    flakes[i + 2] = (Math.random() - .5) * 60
  }
  const particles = new BufferGeometry()
  const offsets = new BufferAttribute(flakes, 3)
  particles.setAttribute('position', offsets)
  const sprite = document.createElement('canvas')
  sprite.width = sprite.height = 32
  const brush = sprite.getContext('2d')
  if (brush) {
    const falloff = brush.createRadialGradient(16, 16, 1, 16, 16, 15)
    falloff.addColorStop(0, '#fff')
    falloff.addColorStop(.42, '#fffc')
    falloff.addColorStop(1, '#fff0')
    brush.fillStyle = falloff
    brush.fillRect(0, 0, 32, 32)
  }
  const snow = new Points(particles, new PointsMaterial({
    color: 0xe7f1fb, size: .091, map: brush ? new CanvasTexture(sprite) : null,
    transparent: true, opacity: .65, depthWrite: false,
  }))
  snow.frustumCulled = false
  scene.add(snow)
  // Use distance along the lane for both vehicle placement and tyre rotation.
  const lane = new CatmullRomCurve3(Array.from({ length: 36 }, (_, index) => {
    const z = MathUtils.lerp(-9, -145, index / 35)
    return new Vector3(roadX(z) + 1.13, roadElevation(z) + .04, z)
  }))
  const driveLength = lane.getLength()
  const forward = new Vector3()
  const ahead = new Vector3()
  const across = new Vector3()
  const up = new Vector3(0, 1, 0)
  const steering = new Quaternion()
  let shown = false
  const target = new Vector3()
  const presentation = new Vector3()
  let truckScroll: number | undefined
  let cameraScroll: number | undefined
  // The camera catches up more slowly than the truck, making forward movement visible.
  const playback = mountScene(canvas, scene, camera, (dt, elapsed) => {
    const bounds = section.getBoundingClientRect()
    const scroll = MathUtils.clamp(-bounds.top / Math.max(1, bounds.height - canvas.clientHeight), 0, 1)
    const response = Math.min(elapsed, .4)
    truckScroll = MathUtils.damp(truckScroll ?? scroll, scroll, 9, response)
    cameraScroll = MathUtils.damp(cameraScroll ?? scroll, scroll, 6.5, response)
    const {approach, departure} = advanceCargo(interaction.phase(), elapsed)
    const stopped = truckScroll + .11 * Math.sin(Math.PI * truckScroll)
    lane.getPointAt(stopped, presentation)
    const progress = Math.min(1, stopped + departure * .092)
    const distance = progress * driveLength
    lane.getPointAt(progress, truck.position)
    lane.getTangentAt(progress, forward)
    truck.position.addScaledVector(forward, Math.max(0, stopped + departure * .092 - 1) * driveLength)
    lane.getTangentAt(Math.min(1, progress + 3.2 / driveLength), ahead)
    const yaw = Math.atan2(-forward.x, -forward.z)
    const turn = Math.atan2(forward.z * ahead.x - forward.x * ahead.z, forward.dot(ahead))
    steering.setFromAxisAngle(up, MathUtils.clamp(turn * 1.3, -.24, .24))
    const sway = .011 * Math.sin(distance * 1.2) * (1 - approach * (1 - departure))
    truck.rotation.set(Math.asin(MathUtils.clamp(forward.y, -.14, .14)), yaw, sway, 'YXZ')
    if (contact) {
      contact.position.copy(truck.position).y += .018
      contact.rotation.copy(truck.rotation)
    }
    for (const { node, rest, direction, steers } of wheels) {
      node.quaternion.copy(rest)
      node.rotateX((stopped + departure * .092) * driveLength / wheelRadius * direction)
      if (steers) node.quaternion.premultiply(steering)
    }
    const { x, z } = truck.position
    wetLight.rearAxle.set(x - forward.x * rearOverhang, z - forward.z * rearOverhang)
    wetLight.forward.set(forward.x, forward.z).normalize()
    const fixture = fixtures.reduce((nearest, item) =>
      Math.abs(item.position.z - z + 3) < Math.abs(nearest.position.z - z + 3) ? item : nearest)
    pool.position.copy(fixture.position)
    pool.target.position.copy(fixture.target)
    pool.intensity = 270 * (1 - MathUtils.smoothstep(Math.abs(z - fixture.position.z), 5, 14))
    const narrow = camera.aspect < .85
    across.crossVectors(forward, up)
    const orbit = MathUtils.smoothstep(cameraScroll, .12, .87)
    const side = MathUtils.lerp(3.1, 2.5, orbit) + 2.6 * checkpointSnow(z)
    const lag = MathUtils.clamp((truckScroll - cameraScroll) * driveLength, -1.2, 3.4)
    const pullAway = MathUtils.smoothstep(cameraScroll, .02, .4)
    const follow = (narrow ? 11.2 : 10.05) + pullAway * 2.6 + lag - approach * 1.4
    camera.position.copy(presentation).addScaledVector(forward, -follow).addScaledVector(across, side * (1 - approach * .37))
    // Keep the wider cargo-truck shot within the cleared road corridor through tight bends.
    const cameraRoad = roadX(camera.position.z)
    camera.position.x = MathUtils.clamp(camera.position.x, cameraRoad - 4.12, cameraRoad + 4.12)
    camera.position.y = presentation.y + 2.6 + orbit * .8 + approach * .46
    updateWoodland(camera.position.z)
    target.copy(presentation).addScaledVector(forward, 2.4 - approach * 3.4 + departure * 5)
    const titleClearance = .62 * (1 - MathUtils.smoothstep(cameraScroll, 0, .24))
    target.addScaledVector(across, narrow ? .1 : -Math.min(3.6, camera.aspect * 1.65 + titleClearance))
    target.y = presentation.y + (narrow ? .44 - approach * .65 : 1.4 - approach * .39)
    camera.lookAt(target)
    sun.position.set(x - 28, 31, z - 23)
    sun.target.position.set(x, truck.position.y, z)
    snow.position.set(x, 0, z)
    for (let i = 0; i < flakes.length; i += 3) {
      flakes[i] += dt * (.65 + .4 * Math.sin(i))
      flakes[i + 1] -= dt * (.75 + .45 * Math.sin(i * 2) ** 2)
      if (flakes[i] > 26) flakes[i] -= 52
      if (flakes[i + 1] < 0) flakes[i + 1] += 18
    }
    offsets.needsUpdate = true
    return true
  }, 1.2, () => {
    if (shown) return
    shown = true
    ready(true)
  }, renderer, true)
  const raycaster = new Raycaster()
  const pointer = new Vector2()
  const localRay = new Ray()
  const inverse = new Matrix4()
  const truckBox = new Box3(new Vector3(-1.17, .12, -4.17), new Vector3(1.17, 3.35, 3.92))
  const down = new Vector2()
  let pointerId: number | undefined
  const hitTruck = (event: PointerEvent) => {
    if (!shown || interaction.phase() !== 'idle' ||
      (event.target instanceof Element && event.target.closest('a, button, input, select, textarea'))) return false
    const {left, top, width, height} = canvas.getBoundingClientRect()
    pointer.set((event.clientX - left) * 2 / width - 1, 1 - (event.clientY - top) * 2 / height)
    if (Math.abs(pointer.x) > 1 || Math.abs(pointer.y) > 1) return false
    raycaster.setFromCamera(pointer, camera)
    return localRay.copy(raycaster.ray).applyMatrix4(inverse.copy(truck.matrixWorld).invert()).intersectsBox(truckBox)
  }
  const hover = (event: PointerEvent) => section.toggleAttribute('data-truck-hover', event.pointerType === 'mouse' && hitTruck(event))
  const clear = () => { pointerId = undefined; section.removeAttribute('data-truck-hover') }
  const press = (event: PointerEvent) => {
    if (event.button !== 0 || !hitTruck(event)) return
    pointerId = event.pointerId
    down.set(event.clientX, event.clientY)
  }
  const release = (event: PointerEvent) => {
    const tapped = pointerId === event.pointerId && Math.hypot(event.clientX - down.x, event.clientY - down.y) < 9
    clear()
    if (tapped && hitTruck(event)) interaction.activate()
  }
  const input = new AbortController()
  const options = {signal: input.signal}
  section.addEventListener('pointermove', hover, options)
  section.addEventListener('pointerleave', clear, options)
  section.addEventListener('pointercancel', clear, options)
  section.addEventListener('pointerdown', press, options)
  section.addEventListener('pointerup', release, options)
  let disposed = false
  const dispose = () => {
    if (disposed) return
    disposed = true
    input.abort()
    clear()
    playback.dispose()
    assets.dispose()
  }
  const lost = () => {
    ready(false)
    dispose()
  }
  canvas.addEventListener('webglcontextlost', lost, { once: true })
  return () => {
    canvas.removeEventListener('webglcontextlost', lost)
    dispose()
  }
}
