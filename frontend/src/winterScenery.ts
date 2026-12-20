import {
  AdditiveBlending, BoxGeometry, BufferAttribute, BufferGeometry, CanvasTexture, CylinderGeometry, Group, Mesh,
  MeshStandardMaterial, PlaneGeometry, Scene, Sprite, SpriteMaterial, SRGBColorSpace, Vector2, Vector3,
} from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import type { WinterSurface } from './winterAssets'

export function softFalloff() {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 64
  const context = canvas.getContext('2d')
  if (!context) return null
  const glow = context.createRadialGradient(32, 32, 1, 32, 32, 31)
  glow.addColorStop(0, '#fff')
  glow.addColorStop(.34, '#fff8')
  glow.addColorStop(1, '#fff0')
  context.fillStyle = glow
  context.fillRect(0, 0, 64, 64)
  return new CanvasTexture(canvas)
}

function interiorGlass() {
  const pane = document.createElement('canvas')
  pane.width = 192
  pane.height = 256
  const context = pane.getContext('2d')
  if (!context) return null
  const light = context.createRadialGradient(93, 56, 4, 96, 103, 192)
  light.addColorStop(0, '#fff2cf')
  light.addColorStop(.29, '#d9a878')
  light.addColorStop(.72, '#92714e')
  light.addColorStop(1, '#564434')
  context.fillStyle = light
  context.fillRect(0, 0, 192, 256)
  context.fillStyle = '#8e7156'
  context.fillRect(0, 176, 192, 80)
  context.fillStyle = '#765a3e'
  context.fillRect(45, 165, 113, 38)
  context.fillStyle = '#594533'
  context.fillRect(53, 199, 8, 57)
  context.fillRect(140, 199, 8, 57)
  context.fillStyle = '#f3d3a6'
  context.fillRect(66, 28, 61, 5)
  context.fillStyle = '#fff0d1'
  context.fillRect(69, 34, 55, 4)
  const shade = context.createLinearGradient(0, 0, 192, 120)
  shade.addColorStop(0, '#343a3e75')
  shade.addColorStop(.5, '#8fa0a61a')
  shade.addColorStop(.61, '#b6d0d12b')
  shade.addColorStop(1, '#343a3e4d')
  context.fillStyle = shade
  context.fillRect(0, 0, 192, 256)
  const texture = new CanvasTexture(pane)
  texture.colorSpace = SRGBColorSpace
  return texture
}

export function addStop(scene: Scene, label: string, x: number, y: number, z: number, width: number,
  masonry: WinterSurface, alpinePorch = false, snow?: WinterSurface) {
  const stop = new Group()
  const boxes = new Map<MeshStandardMaterial, Mesh[]>()
  const wall = new MeshStandardMaterial({ ...masonry, color: 0xb6b6ae, normalScale: new Vector2(.76, .76) })
  const roof = new MeshStandardMaterial({ ...masonry, color: 0x535852, normalScale: new Vector2(.2, .2), roughness: .76, metalness: .25 })
  const trim = new MeshStandardMaterial({ color: 0x313d38, roughness: .48, metalness: .28 })
  const timber = new MeshStandardMaterial({ color: 0x51483b, roughness: .87 })
  const roofSnow = snow && new MeshStandardMaterial({ ...snow, color: 0xc2ceda, roughness: .91 })
  const glassMap = interiorGlass()
  const glass = new MeshStandardMaterial({
    map: glassMap, color: 0x7f7161, emissiveMap: glassMap, emissive: 0xffd1a2, emissiveIntensity: 1.15, roughness: .36,
  })

  function box(w: number, h: number, d: number, px: number, py: number, pz: number, material: MeshStandardMaterial, texels = 0) {
    const shape = new BoxGeometry(w, h, d)
    if (texels) {
      const uv = shape.attributes.uv
      // BoxGeometry has six groups of four vertices; scale each face in metres.
      for (let i = 0; i < uv.count; i++) {
        const face = Math.floor(i / 4)
        const u = face < 2 ? d : w
        const v = face === 2 || face === 3 ? d : h
        uv.setXY(i, uv.getX(i) * u * texels + px * .09, uv.getY(i) * v * texels + py * .12)
      }
    }
    const mesh = new Mesh(shape, material)
    mesh.position.set(px, py, pz)
    const batch = boxes.get(material)
    if (batch) batch.push(mesh)
    else boxes.set(material, [mesh])
    return mesh
  }

  const halfDepth = 3.75
  const pitch = .34
  const walls = 3.52
  const front = halfDepth + .02
  box(width, walls, halfDepth * 2, 0, walls / 2, 0, wall, .49)
  box(width + .18, .38, halfDepth * 2 + .18, 0, .19, 0, wall, .65)
  const gable = new BufferGeometry()
  const ends = [-1, 1].flatMap(side => {
    const px = side * width / 2
    const vertices = [px, walls, -halfDepth, px, walls + Math.tan(pitch) * halfDepth, 0, px, walls, halfDepth]
    return side === 1 ? [...vertices.slice(6), ...vertices.slice(3, 6), ...vertices.slice(0, 3)] : vertices
  })
  gable.setAttribute('position', new BufferAttribute(new Float32Array(ends), 3))
  gable.setAttribute('uv', new BufferAttribute(new Float32Array([0, 0, 1.8, .6, 3.6, 0, 3.6, 0, 1.8, .6, 0, 0]), 2))
  gable.computeVertexNormals()
  const gableWall = new Mesh(gable, wall)
  stop.add(gableWall)

  const roofDepth = (halfDepth + .46) / Math.cos(pitch)
  const roofMid = walls + Math.tan(pitch) * (halfDepth - (halfDepth + .46) / 2)
  const ridge = walls + Math.tan(pitch) * halfDepth
  for (const side of [-1, 1]) {
    const middle = side * (halfDepth + .46) / 2
    box(width + .78, .15, roofDepth, 0, roofMid, middle, roof, .62).rotation.x = side * pitch
    if (roofSnow) {
      box(width + .57, .075, roofDepth - .28, 0, roofMid + .097, middle + side * .02, roofSnow, .75)
        .rotation.x = side * pitch
    }
    box(width + .84, .15, .13, 0, walls - .17, side * (halfDepth + .45), trim)
    for (let i = 0; i <= width / .62; i++) {
      box(.026, .04, roofDepth, -width / 2 + i * .62, roofMid + .084, middle, trim).rotation.x = side * pitch
    }
  }
  box(width + .83, .11, .23, 0, ridge + .06, 0, trim)
  box(.62, 1.23, .59, width * .31, ridge - .02, -1.3, wall, .8)
  box(.72, .12, .69, width * .31, ridge + .59, -1.3, trim)
  box(width + .6, .14, 1.62, 0, 2.88, front + .45, roof, .55).rotation.x = .09
  box(width + .77, .17, 2.12, 0, .12, front + .73, wall, .66)
  box(width + .85, .09, .46, 0, .045, front + 1.96, wall, .66)
  for (const side of [-1, 1]) {
    box(.16, 2.8, .16, side * width * .43, 1.4, front + 1.17, timber)
    box(.08, 1.25, .08, side * (width / 2 - .17), 2.21, front + .045, trim)
  }
  if (alpinePorch) {
    const halfSpan = width * .29
    const pitch = .57
    const threshold = 2.9
    const ridgeY = threshold + halfSpan * Math.tan(pitch)
    const roofFront = front + 1.64
    for (const side of [-1, 1]) {
      box(halfSpan / Math.cos(pitch) + .18, .15, 2.46, side * halfSpan * .5, (ridgeY + threshold) / 2, front + .47, roof, .62)
        .rotation.z = -side * pitch
      if (roofSnow) {
        box(halfSpan / Math.cos(pitch) + .1, .07, 2.34, side * halfSpan * .5, (ridgeY + threshold) / 2 + .104,
          front + .47, roofSnow, .75).rotation.z = -side * pitch
      }
      box(.18, threshold, .21, side * (halfSpan - .14), threshold / 2, roofFront - .19, timber)
      box(halfSpan / Math.cos(pitch), .12, .16, side * halfSpan * .5, (ridgeY + threshold) / 2, roofFront + .045, timber)
        .rotation.z = -side * pitch
    }
    const wall = new BufferGeometry()
    wall.setAttribute('position', new BufferAttribute(new Float32Array([
      -halfSpan, threshold, roofFront, halfSpan, threshold, roofFront, 0, ridgeY, roofFront,
    ]), 3))
    wall.computeVertexNormals()
    stop.add(new Mesh(wall, timber))
    box(halfSpan * 1.9, .14, .16, 0, threshold, roofFront + .045, timber)
    box(.94, .45, .09, 0, threshold + .42, roofFront + .057, trim)
    box(.82, .33, .035, 0, threshold + .42, roofFront + .105, glass)
    box(.045, .34, .044, 0, threshold + .42, roofFront + .129, trim)
  }

  const openings = [-.375, -.188, 0, .188, .375]
  for (const [i, fraction] of openings.entries()) {
    const px = fraction * width
    const door = i === 2
    const openingWidth = width * (door ? .145 : .132)
    const sill = door ? .18 : .87
    const top = 2.65
    const center = (top + sill) / 2
    box(openingWidth + .18, top - sill + .15, .10, px, center, front, trim)
    box(openingWidth, top - sill, .027, px, center, front + .061, glass)
    box(.057, top - sill, .055, px, center, front + .074, trim)
    box(openingWidth, .048, .05, px, top - .4, front + .075, trim)
    if (door) {
      for (const side of [-1, 1]) box(.026, .22, .052, side * .085, 1.17, front + .115, trim)
    } else {
      box(openingWidth + .2, .075, .14, px, sill - .04, front + .061, wall, .65)
    }
  }

  const sign = document.createElement('canvas')
  sign.width = 768
  sign.height = 112
  const ink = sign.getContext('2d')
  if (ink) {
    ink.fillStyle = '#252d2a'
    ink.fillRect(0, 0, 768, 112)
    ink.strokeStyle = '#b7a27a'
    ink.lineWidth = 2
    ink.strokeRect(8, 8, 752, 96)
    ink.fillStyle = '#f0e2c8'
    ink.font = '600 47px Georgia, serif'
    ink.textAlign = 'center'
    ink.textBaseline = 'middle'
    ink.fillText(label, 384, 57, 710)
    const map = new CanvasTexture(sign)
    map.colorSpace = SRGBColorSpace
    const lettering = new Mesh(new PlaneGeometry(width * .53, alpinePorch ? .36 : .59), new MeshStandardMaterial({ map, roughness: .75 }))
    lettering.position.set(0, alpinePorch ? 2.9 : 3.21, front + (alpinePorch ? 1.77 : .06))
    stop.add(lettering)
  }
  for (const [material, parts] of boxes) {
    const geometries = parts.map(part => {
      part.updateMatrix()
      return part.geometry.applyMatrix4(part.matrix)
    })
    const shell = new Mesh(mergeGeometries(geometries), material)
    shell.receiveShadow = true
    stop.add(shell)
    for (const geometry of geometries) geometry.dispose()
  }
  stop.position.set(x, y - .09, z)
  stop.rotation.y = -.49
  scene.add(stop)
}

export function addStreetlight(scene: Scene, x: number, z: number, y: number, road: number, mist: CanvasTexture | null) {
  const steel = new MeshStandardMaterial({ color: 0x434949, metalness: .52, roughness: .52 })
  const pole = new Mesh(new CylinderGeometry(.037, .065, 4.9, 8), steel)
  pole.position.set(x, y + 2.45, z)
  const base = new Mesh(new CylinderGeometry(.099, .114, .43, 8), steel)
  base.position.set(x, y + .23, z)
  const arm = new Mesh(new CylinderGeometry(.032, .037, .91, 8), steel)
  arm.rotation.z = Math.PI / 2 - .18
  arm.position.set(x - .39, y + 4.82, z)
  const hood = new Mesh(new BoxGeometry(.41, .10, .26), steel)
  hood.position.set(x - .85, y + 4.76, z)
  const lens = new Mesh(new BoxGeometry(.35, .028, .19), new MeshStandardMaterial({
    color: 0xe1b382, emissive: 0xffbb74, emissiveIntensity: 2,
  }))
  lens.position.set(x - .85, y + 4.699, z)
  scene.add(pole, base, arm, hood, lens)
  if (mist) {
    const scattering = new Sprite(new SpriteMaterial({
      map: mist, color: 0xe7ae79, opacity: .23, blending: AdditiveBlending, depthWrite: false,
    }))
    scattering.position.copy(lens.position).y -= .26
    scattering.scale.set(2.15, 1.86, 1)
    scene.add(scattering)
  }
  return { position: lens.position, target: new Vector3(road, y - .1, z + 1.5) }
}
