import {
  AmbientLight, BoxGeometry, BufferGeometry, Color, CylinderGeometry, DirectionalLight,
  Group, Line, LineBasicMaterial, Mesh, MeshStandardMaterial, OrthographicCamera, Scene, Vector3,
  WebGLRenderer,
} from 'three'

export type NetworkFocus = 'network' | 'centre' | 'shelter' | 'delivery'
const locations = {
  centre: new Vector3(-3.7, .15, -1.25),
  shelter: new Vector3(3.7, .15, -1.75),
  delivery: new Vector3(.25, .12, 2.25),
}

export function mountReliefNetwork(host: HTMLDivElement) {
  // This scene renders on demand, so keep its last frame available for repaints.
  const canvas = document.createElement('canvas')
  const settings: WebGLContextAttributes = {
    alpha: true, antialias: true, powerPreference: 'low-power', preserveDrawingBuffer: true,
  }
  const context = canvas.getContext('webgl2', settings)
  if (!context) throw new Error('WebGL is unavailable.')
  const renderer = new WebGLRenderer({ ...settings, canvas, context })
  const scene = new Scene()
  const camera = new OrthographicCamera()
  const board = new Group()
  const meshes = new Set<BoxGeometry | CylinderGeometry | BufferGeometry>()
  const materials = new Set<MeshStandardMaterial | LineBasicMaterial>()
  const material = (color: string, roughness = .78) => {
    const result = new MeshStandardMaterial({ color, roughness })
    materials.add(result)
    return result
  }
  const frost = material('#a0b2aa')
  const ledge = material('#30483e')
  const road = material('#36463f')
  const metal = material('#708983')
  const timber = material('#8b6a4f')
  const stone = material('#a3a89b')
  const snow = material('#dde9de')
  const warm = material('#ffd798')
  warm.emissive = new Color('#c58a49')
  warm.emissiveIntensity = .48
  const rubber = material('#242e2b')
  const fir = material('#315949')
  const blue = material('#78adae')
  const geometry = new BoxGeometry(1, 1, 1)
  meshes.add(geometry)

  function box(parent: Group, surface: MeshStandardMaterial, x: number, y: number, z: number,
    width: number, height: number, depth: number) {
    const mesh = new Mesh(geometry, surface)
    mesh.position.set(x, y, z)
    mesh.scale.set(width, height, depth)
    parent.add(mesh)
    return mesh
  }
  const wheel = new CylinderGeometry(.19, .19, .14, 14)
  meshes.add(wheel)
  const pine = new CylinderGeometry(.01, .36, .85, 7)
  meshes.add(pine)

  box(board, ledge, 0, -.38, 0, 11.4, .64, 7.2)
  box(board, frost, 0, -.03, 0, 11.4, .1, 7.2)
  box(board, road, 0, .043, 2.18, 10.2, .06, 1.75)
  for (const x of [-4.2,-2.8,-1.4,0,1.4,2.8,4.2]) {
    box(board, snow, x, .092, 2.18, .56, .015, .045)
  }
  box(board, road, -3.7, .04, .55, .9, .04, 2.8)
  box(board, road, 3.7, .04, .25, .9, .04, 3.4)

  const warehouse = new Group()
  warehouse.position.copy(locations.centre)
  box(warehouse, metal, 0,.74,0, 2.7,1.45,1.65)
  box(warehouse, snow, 0,1.58,0, 2.83,.18,1.77)
  box(warehouse, ledge, 0,.54,.86, 1.42,1.02,.08)
  for (let i = 0; i < 7; i++) {
    box(warehouse, metal, 0,.15+i*.135,.921, 1.3,.075,.045)
  }
  box(warehouse, warm,-.96,.88,.85, .27,.31,.05)
  box(warehouse, warm,.96,.88,.85, .27,.31,.05)

  const shelter = new Group()
  shelter.position.copy(locations.shelter)
  box(shelter, stone, 0,.64,0, 1.88,1.25,1.55)
  const leftRoof = box(shelter, snow, -.47,1.46,0, 1.17,.16,1.75)
  const rightRoof = box(shelter, snow, .47,1.46,0, 1.17,.16,1.75)
  leftRoof.rotation.z = .49
  rightRoof.rotation.z = -.49
  box(shelter, timber,.03,.41,.8, .41,.78,.05)
  for (const x of [-.59,.59]) {
    box(shelter, warm,x,.83,.802, .34,.33,.06)
    box(shelter, timber,x,.83,.841, .028,.33,.022)
    box(shelter, timber,x,.83,.841, .34,.028,.022)
  }

  const delivery = new Group()
  delivery.position.copy(locations.delivery)
  box(delivery, snow,-.28,.57,0, 1.55,.78,.88)
  box(delivery, metal,.71,.42,0, .51,.58,.85)
  box(delivery, blue,.93,.54,0, .05,.23,.69)
  box(delivery, ledge,0,.29,0, 2.02,.14,.84)
  for (const x of [-.65,.65]) for (const z of [-.44,.44]) {
    const tyre = new Mesh(wheel, rubber)
    tyre.rotation.x = Math.PI/2
    tyre.position.set(x,.205,z)
    delivery.add(tyre)
  }
  board.add(warehouse, shelter, delivery)
  for (const [x,z,scale] of [[-4.9,-2.6,1],[-4.4,-2.85,.68],[2.4,-2.65,.8],[4.95,-2.65,1.1],
    [4.9,-.9,.78],[-4.9,.4,.85],[4.7,.5,.8],[-.9,-2.7,.75]]) {
    box(board, timber,x,.22,z, .09,.45,.09)
    const tree = new Mesh(pine, fir)
    tree.position.set(x,.6*scale,z)
    tree.scale.setScalar(scale)
    board.add(tree)
  }

  const routeMaterial = new LineBasicMaterial({color: '#edc18c', transparent: true, opacity: .83})
  materials.add(routeMaterial)
  for (const target of [locations.centre, locations.shelter]) {
    const start = locations.delivery.clone().add(new Vector3(0, .83, 0))
    const end = target.clone().add(new Vector3(0, 1.77, 0))
    const points = Array.from({length: 25}, (_, index) => {
      const progress = index / 24
      const point = new Vector3().lerpVectors(start, end, progress)
      point.y += Math.sin(Math.PI * progress) * .61
      return point
    })
    const buffer = new BufferGeometry().setFromPoints(points)
    meshes.add(buffer)
    board.add(new Line(buffer, routeMaterial))
  }

  scene.add(board, new AmbientLight('#d7ebf8', 1.35))
  const key = new DirectionalLight('#ffe1ba', 2.5)
  key.position.set(1,7,5)
  const rim = new DirectionalLight('#84b9ca', 1.7)
  rim.position.set(-5,4,-4)
  scene.add(key,rim)
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5))
  const still = document.createElement('canvas')
  const stillContext = still.getContext('2d')
  still.className = 'relief-network-still'
  host.append(renderer.domElement, still)

  const look = new Vector3(0, .4, 0)
  const target = look.clone()
  const pointer = { x: 0, y: 0 }
  const angle = { x: 0, y: 0 }
  let frame = 0
  let visible = true
  let disposed = false

  const draw = () => {
    frame = 0
    if (!visible || disposed || document.hidden) return
    look.lerp(target, .18)
    angle.x += (pointer.x - angle.x) * .16
    angle.y += (pointer.y - angle.y) * .16
    camera.position.set(look.x + 7.5 + angle.x, 8.9 + angle.y, look.z + 12)
    camera.lookAt(look)
    renderer.render(scene, camera)
    if (look.distanceToSquared(target) > .0002 || Math.abs(angle.x-pointer.x) + Math.abs(angle.y-pointer.y) > .012) {
      delete host.dataset.still
      frame = requestAnimationFrame(draw)
    } else if (stillContext) {
      // Keep the settled render available when browsers recompose a still page.
      if (still.width !== canvas.width || still.height !== canvas.height) {
        still.width = canvas.width
        still.height = canvas.height
      }
      stillContext.clearRect(0, 0, still.width, still.height)
      stillContext.drawImage(canvas, 0, 0)
      host.dataset.still = ''
    }
  }
  const schedule = () => {
    if (!frame && visible && !disposed && !document.hidden) frame = requestAnimationFrame(draw)
  }
  const resize = () => {
    const {width, height} = host.getBoundingClientRect()
    if (!width || !height) return
    const aspect = width / height
    const half = Math.max(4.25, 6.9 / aspect)
    camera.left = -half * aspect
    camera.right = half * aspect
    camera.top = half
    camera.bottom = -half
    camera.near = .1
    camera.far = 80
    camera.updateProjectionMatrix()
    renderer.setSize(width, height, false)
    schedule()
  }
  const size = new ResizeObserver(resize)
  size.observe(host)
  const visibility = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting
    if (visible) schedule()
    else {
      cancelAnimationFrame(frame)
      frame = 0
    }
  })
  visibility.observe(host)
  document.addEventListener('visibilitychange', schedule)
  resize()
  return {
    focus(value: NetworkFocus) {
      const point = value === 'network' ? new Vector3() : locations[value]
      target.set(point.x * .44, .4, point.z * .56)
      schedule()
    },
    move(x: number, y: number) {
      pointer.x = x * 2.15
      pointer.y = y * .7
      schedule()
    },
    dispose() {
      disposed = true
      cancelAnimationFrame(frame)
      size.disconnect()
      visibility.disconnect()
      document.removeEventListener('visibilitychange', schedule)
      meshes.forEach(mesh => mesh.dispose())
      materials.forEach(surface => surface.dispose())
      renderer.dispose()
      renderer.forceContextLoss()
      renderer.domElement.remove()
      still.remove()
      delete host.dataset.still
    },
  }
}
