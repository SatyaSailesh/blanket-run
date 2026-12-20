import { CanvasTexture, Group, Mesh, MeshStandardMaterial } from 'three'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'

// Fine, aperiodic nap in the bump channel. The wool itself is uniformly black.
function blackWool() {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 256
  const context = canvas.getContext('2d')
  const material = new MeshStandardMaterial({color: 0x141414, roughness: .96})
  if (!context) return material
  const fibres = context.createImageData(canvas.width, canvas.height)
  let seed = 89
  for (let i = 0; i < fibres.data.length; i += 4) {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0
    const height = 90 + (seed >>> 25)
    fibres.data[i] = fibres.data[i + 1] = fibres.data[i + 2] = height
    fibres.data[i + 3] = 255
  }
  context.putImageData(fibres, 0, 0)
  const bump = new CanvasTexture(canvas)
  bump.anisotropy = 4
  material.bumpMap = bump
  material.bumpScale = .018
  return material
}

export function blanketStack() {
  const stack = new Group()
  const layer = new RoundedBoxGeometry(2.55, .207, 1.72, 4, .101)
  const spine = new RoundedBoxGeometry(.42, .38, 1.72, 5, .19)
  const wool = blackWool()
  for (const [index, angle] of [-.018, .035, -.026].entries()) {
    const blanket = new Group()
    for (const y of [-.094, .094]) {
      const fold = new Mesh(layer, wool)
      fold.position.set(y * .28, y, 0)
      blanket.add(fold)
    }
    const edge = new Mesh(spine, wool)
    edge.position.x = 1.12
    blanket.add(edge)
    blanket.position.set(0, index * .38 - .38, 0)
    blanket.rotation.y = angle
    stack.add(blanket)
  }
  stack.traverse(node => { node.castShadow = node.receiveShadow = true })
  return stack
}
