import { Color, Group, InstancedMesh, Matrix4, Mesh, Object3D, type Scene } from 'three'
import type { WinterAssets } from './winterAssets'
import type { GroundHeight, RoadCentre } from './winterGround'
import { checkpointSnow } from './winterGround'

type Planting = { matrix: Matrix4; tint: Color }
type WoodlandModels = Pick<WinterAssets, 'spruceNear' | 'spruceFar' | 'pine' | 'snowySpruce' | 'snowyNear' | 'boulder' | 'rocks' | 'grass'>

function plant(model: Object3D, positions: Planting[], castsShadow = false) {
  const batch = new Group()
  const matrix = new Matrix4()
  model.traverse(primitive => {
    if (!(primitive instanceof Mesh)) return
    const grove = new InstancedMesh(primitive.geometry, primitive.material, positions.length)
    grove.castShadow = castsShadow
    grove.receiveShadow = true
    positions.forEach(({ matrix: placement, tint }, i) => {
      grove.setMatrixAt(i, matrix.multiplyMatrices(placement, primitive.matrixWorld))
      grove.setColorAt(i, tint)
    })
    batch.add(grove)
  })
  return batch
}

export function addWoodland(scene: Scene, models: WoodlandModels, roadX: RoadCentre, height: GroundHeight) {
  const transform = new Object3D()
  const details: { grove: Group; near: Group; far: Group; centre: number }[] = []
  let seed = 847197
  function random() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
    return seed / 4294967296
  }
  function placement(x: number, z: number, scale: number, heightScale = 1): Planting {
    transform.position.set(x, height(x, z) - .035, z)
    transform.rotation.set(.043 * (random() - .5), random() * Math.PI * 2, .044 * (random() - .5))
    transform.scale.set(scale, scale * heightScale, scale)
    transform.updateMatrix()
    const light = .76 + random() * .21
    return { matrix: transform.matrix.clone(), tint: new Color(light, light * (1.015 + random() * .029), light * .96) }
  }

  // Small batches let the renderer cull groves along bends and behind the camera.
  const length = 27
  for (let sector = 0; sector < 9; sector++) {
    const start = 18 - sector * length
    const foreground: Planting[] = []
    const spruce: Planting[] = []
    const pines: Planting[] = []
    const snowy: Planting[] = []
    const snowyForeground: Planting[] = []
    const boulders: Planting[] = []
    const stones: Planting[] = []
    const grass: Planting[] = []
    const treeCount = 16 + Math.round(5 * checkpointSnow(start - length / 2))
    for (let tree = 0; tree < treeCount; tree++) {
      const z = start - length * (tree + random()) / treeCount
      const side = tree % 2 ? 1 : -1
      const entrance = side === 1 && (Math.abs(z + 87) < 14 || Math.abs(z + 147) < 16)
      const winter = checkpointSnow(z)
      const x = roadX(z) + side * ((entrance ? 19 : 6.6 + 2.0 * winter) + (26 - 8 * winter) * random() ** 1.93)
      const kind = random()
      const treeHeight = .42 + random() ** 1.5 * .42
      const snowyLimit = .17 + .45 * winter
      const mat = placement(x, z, kind < snowyLimit ? treeHeight * 1.67 : treeHeight, .94 + random() * .16)
      if (!entrance && winter > .5 && Math.abs(x - roadX(z)) < 14 && snowyForeground.length < 3 && kind < snowyLimit) {
        snowyForeground.push(mat)
      } else if (!entrance && tree % 8 === 0) foreground.push(mat)
      else if (kind < snowyLimit) snowy.push(mat)
      else if (kind < snowyLimit + .21) pines.push(mat)
      else spruce.push(mat)
    }
    for (let detail = 0; detail < 22; detail++) {
      const z = start - length * (detail + random()) / 22
      const side = detail % 2 ? -1 : 1
      if (side === 1 && (Math.abs(z + 87) < 9 || Math.abs(z + 147) < 11)) continue
      const x = roadX(z) + side * (4.59 + random() ** 1.7 * 4.8)
      grass.push(placement(x, z, .22 + random() * .54))
      if (detail % 3 === 0) stones.push(placement(x + side * .4, z - .3, .64 + random() * .79))
      if (detail % 9 === 0) boulders.push(placement(x + side * .76, z + .9, .48 + random() * .93))
    }
    const grove = new Group()
    for (const [model, locations] of [
      [models.spruceFar, spruce], [models.pine, pines], [models.snowySpruce, snowy],
      [models.boulder, boulders], [models.rocks, stones], [models.grass, grass],
    ] as const) {
      if (locations.length) grove.add(plant(model, locations))
    }
    const near = plant(models.spruceNear, foreground, true)
    const far = plant(models.spruceFar, foreground)
    if (snowyForeground.length) {
      near.add(plant(models.snowyNear, snowyForeground, true))
      far.add(plant(models.snowySpruce, snowyForeground))
    }
    near.visible = false
    details.push({ grove, near, far, centre: start - length / 2 })
    grove.add(near, far)
    scene.add(grove)
  }

  return (cameraZ: number) => {
    for (const { grove, near, far, centre } of details) {
      const distance = cameraZ - centre
      grove.visible = distance > -26 && distance < 156
      near.visible = Math.abs(distance) < (near.visible ? 24 : 20)
      far.visible = !near.visible
    }
  }
}
