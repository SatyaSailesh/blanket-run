import {
  EquirectangularReflectionMapping, LoadingManager, RepeatWrapping, SRGBColorSpace, TextureLoader,
  type Texture, type WebGLRenderer,
} from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js'
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'
import { loadReliefTruck } from './reliefTruck'
import { disposeMeshes } from './scene'

const directory = import.meta.env.BASE_URL + 'journey/'

export async function loadWinterAssets(renderer: WebGLRenderer) {
  const manager = new LoadingManager()
  const basis = new KTX2Loader(manager).setTranscoderPath(directory + 'basis/').setWorkerLimit(2)
  basis.detectSupport(renderer)
  const models = new GLTFLoader(manager).setMeshoptDecoder(MeshoptDecoder).setKTX2Loader(basis)
  const images = new TextureLoader(manager)
  const disposers: (() => void)[] = []
  const dispose = () => {
    for (const release of disposers.splice(0)) release()
  }

  async function texture(name: string, color = false) {
    const image = await images.loadAsync(directory + 'materials/' + name + '.webp')
    image.wrapS = image.wrapT = RepeatWrapping
    if (color) image.colorSpace = SRGBColorSpace
    image.anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy())
    disposers.push(() => image.dispose())
    return image
  }

  async function surface(name: string) {
    const [map, normalMap, arm] = await waitForAssets([
      texture(name + '-colour', true), texture(name + '-normal'), texture(name + '-arm'),
    ])
    return { map, normalMap, aoMap: arm, roughnessMap: arm }
  }

  async function model(name: string) {
    const { scene } = await models.loadAsync(directory + 'models/' + name + '.glb')
    scene.updateMatrixWorld(true)
    disposers.push(() => disposeMeshes(scene))
    return scene
  }

  async function environment() {
    const sky = await new HDRLoader(manager).loadAsync(directory + 'winter-orchard.hdr')
    sky.mapping = EquirectangularReflectionMapping
    disposers.push(() => sky.dispose())
    return sky
  }

  async function alpineDistance() {
    const map = await images.loadAsync(directory + 'alpine-distance.webp')
    map.colorSpace = SRGBColorSpace
    disposers.push(() => map.dispose())
    return map
  }

  // Wait for every in-flight load before releasing shared decoder workers on failure.
  try {
    const vehicleLoad = loadReliefTruck().then(vehicle => {
      disposers.push(() => disposeMeshes(vehicle.truck))
      return vehicle
    })
    const [sky, vista, road, forest, snow, stone, spruceNear, spruceFar, pine, snowySpruce, snowyNear, boulder, rocks, grass, vehicle] =
      await waitForAssets([
        environment(), alpineDistance(), surface('road'), surface('forest'), surface('snow'), surface('stone'),
        model('spruce-near'), model('spruce-far'), model('pine'), model('snowy-spruce'), model('snowy-spruce-near'),
        model('boulder'), model('rock-set'),
        model('grass'), vehicleLoad,
      ])
    return { sky, vista, road, forest, snow, stone, spruceNear, spruceFar, pine, snowySpruce, snowyNear, boulder, rocks, grass, vehicle, dispose }
  } catch (error) {
    dispose()
    throw error
  } finally {
    basis.dispose()
  }
}

async function waitForAssets<T extends readonly Promise<unknown>[]>(jobs: readonly [...T]) {
  const results = await Promise.allSettled(jobs)
  return results.map(result => {
    if (result.status === 'rejected') throw result.reason
    return result.value
  }) as { [K in keyof T]: Awaited<T[K]> }
}

export type WinterAssets = Awaited<ReturnType<typeof loadWinterAssets>>
export type WinterSurface = { map: Texture; normalMap: Texture; aoMap: Texture; roughnessMap: Texture }
