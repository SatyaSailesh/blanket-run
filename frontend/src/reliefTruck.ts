import {
  AdditiveBlending, CanvasTexture, Group, Mesh, MeshBasicMaterial, MeshPhysicalMaterial, MeshStandardMaterial,
  PlaneGeometry, SpotLight, Sprite, SpriteMaterial, SRGBColorSpace,
  type Object3D, type Quaternion,
} from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { softFalloff } from './winterScenery'

const modelScale = .89

// The stock model has a solid rear panel behind the hinged doors.
// Keep the trim and body shell while opening the two triangles across the doorway.
function openCargoShell(mesh: Mesh) {
  const shape = mesh.geometry
  const positions = shape.getAttribute('position')
  const index = shape.getIndex()
  if (!index) return
  const remaining: number[] = []
  for (let i = 0; i < index.count; i += 3) {
    const face = [index.getX(i), index.getX(i + 1), index.getX(i + 2)]
    const rearPanel = face.every(vertex => Math.abs(positions.getZ(vertex) + 4.288) < .002) &&
      Math.abs(positions.getX(face[0]) - positions.getX(face[1])) +
      Math.abs(positions.getX(face[1]) - positions.getX(face[2])) > 2
    if (!rearPanel) remaining.push(...face)
  }
  shape.setIndex(remaining)
}

function cargoPaint(doorBase = 0) {
  const paint = new MeshPhysicalMaterial({
    color: 0xcdd1d4, metalness: .21, roughness: .45, clearcoat: .42, clearcoatRoughness: .31,
  })
  paint.customProgramCacheKey = () => 'winter-cargo-paint'
  paint.onBeforeCompile = shader => {
    shader.uniforms.doorBase = { value: doorBase }
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 cargoPosition;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\ncargoPosition = position;')
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
        varying vec3 cargoPosition;
        uniform float doorBase;
        float saltGrain(vec2 p) {
          vec2 i = floor(p), f = fract(p);
          f = f*f*(3.0-2.0*f);
          vec4 h = fract(sin(vec4(dot(i, vec2(127.1,311.7))) + vec4(0.0,127.1,311.7,438.8))*43758.5453);
          return mix(mix(h.x,h.y,f.x), mix(h.z,h.w,f.x), f.y);
        }
      `)
      .replace('#include <color_fragment>', `#include <color_fragment>
        float horizontal = cargoPosition.x + cargoPosition.z;
        float height = cargoPosition.y + doorBase;
        float drips = saltGrain(vec2(horizontal * 56.0, height * 2.0));
        float grit = saltGrain(vec2(horizontal, height) * 87.0);
        float splash = (1.0 - smoothstep(1.21, 2.12, height + .15 * drips));
        float deposit = splash * (.23 + .41 * grit) + .18 * pow(drips, 5.0);
        diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.16, .145, .133), deposit);
      `)
  }
  return paint
}

function addMarkings(body: Group) {
  const decal = document.createElement('canvas')
  decal.width = 1024
  decal.height = 384
  const ink = decal.getContext('2d')
  if (!ink) return undefined
  ink.fillStyle = '#253f59'
  for (let layer = 0; layer < 3; layer++) {
    const y = 95 + layer * 20
    ink.beginPath()
    ink.moveTo(457, y + 24)
    ink.lineTo(520, y - 7)
    ink.quadraticCurveTo(526, y - 10, 532, y - 6)
    ink.lineTo(571, y + 15)
    ink.lineTo(500, y + 47)
    ink.closePath()
    ink.fill()
    ink.strokeStyle = '#bcc8d0'
    ink.lineWidth = 3
    ink.stroke()
  }
  ink.textAlign = 'center'
  ink.font = '800 117px "Arial Narrow", "Segoe UI", sans-serif'
  ink.fillText('BLANKET RUN', 512, 285, 990)
  const map = new CanvasTexture(decal)
  map.colorSpace = SRGBColorSpace
  map.anisotropy = 4
  const vinyl = new MeshStandardMaterial({
    map, alphaTest: .34, roughness: .58, polygonOffset: true, polygonOffsetFactor: -2,
  })
  for (const side of [-1, 1]) {
    const label = new Mesh(new PlaneGeometry(3.34, 1.26), vinyl)
    label.position.set(side * 1.277, 2.5, -.82)
    label.rotation.y = side * Math.PI / 2
    body.add(label)
  }
  const rear = new Mesh(new PlaneGeometry(1.45, .55), vinyl)
  rear.name = 'Rear folded-blanket insignia'
  rear.rotation.y = Math.PI
  rear.position.set(0, 2.71, -4.35)
  body.add(rear)
  return rear
}

// Vinish.dev refrigerated truck, CC BY 4.0. Blanket Run paint, weathering, branding and lamps applied at runtime.
export async function loadReliefTruck() {
  const url = import.meta.env.BASE_URL + 'journey/models/relief-cargo-truck.glb'
  const { scene: body } = await new GLTFLoader().loadAsync(url)
  const truck = new Group()
  truck.name = 'Blanket Run cargo truck'
  const wheels: { node: Object3D; rest: Quaternion; direction: number; steers: boolean }[] = []
  const box = cargoPaint()
  const door = cargoPaint(1.22)
  const replaced = new Set<MeshStandardMaterial>()
  body.traverse(node => {
    if (/^Wheel_[123]_(Left|Right)$/.test(node.name)) {
      wheels.push({ node, rest: node.quaternion.clone(), direction: 1, steers: node.name.startsWith('Wheel_1_') })
    }
    if (!(node instanceof Mesh) || !(node.material instanceof MeshStandardMaterial)) return
    const finish = node.material
    switch (finish.name) {
      case 'Box_White':
        replaced.add(finish)
        if (node.parent?.name.startsWith('Door_')) node.material = door
        else {
          node.material = box
          openCargoShell(node)
        }
        break
      case 'Stripe_Blue':
        // The factory stripe is part of the cargo-side skin, so recolour its mesh.
        replaced.add(finish)
        node.material = box
        break
      case 'Decals':
        node.visible = false
        break
      case 'Paint_White':
      case 'Paint_Teal':
        finish.color.set(0xb1b7bc)
        finish.roughness = .35
        break
      case 'Lamp_Red':
        finish.emissive.set(0xf92215)
        finish.emissiveIntensity = 3.1
        break
      case 'Glass':
      case 'Glass_Dark':
        finish.roughness = .12
        break
    }
    node.castShadow = !finish.transparent
    node.receiveShadow = !finish.transparent
  })
  for (const factoryFinish of replaced) factoryFinish.dispose()
  const rearMarking = addMarkings(body)
  const doors = body.children.filter(node => /^Door_(Left|Right)$/.test(node.name))
  const haze = softFalloff()
  const lens = new MeshBasicMaterial({ color: 0xff5241, toneMapped: false })
  const bloom = haze ? new SpriteMaterial({
    map: haze, color: 0xff2a15, blending: AdditiveBlending, opacity: .54, depthWrite: false,
  }) : null
  for (const side of [-1, 1]) {
    for (const [x, width] of [[.82, .20], [1.085, .055]]) {
      const emitter = new Mesh(new PlaneGeometry(width, .086), lens)
      emitter.position.set(side * x, .76, -4.346)
      emitter.rotation.y = Math.PI
      body.add(emitter)
    }
    if (bloom) {
      const flare = new Sprite(bloom)
      flare.position.set(side * .91, .76, -4.366)
      flare.scale.set(.64, .39, 1)
      body.add(flare)
    }
  }
  body.rotation.y = Math.PI
  body.scale.setScalar(modelScale)
  truck.add(body)
  const headlights = new SpotLight(0xdce9ff, 110, 28, .54, .72)
  headlights.position.set(0, .72, -3.94)
  headlights.target.position.set(0, -.4, -14)
  truck.add(headlights, headlights.target)
  return { truck, body, doors, rearMarking, wheels, wheelRadius: .52 * modelScale, rearOverhang: 4.34 * modelScale }
}
