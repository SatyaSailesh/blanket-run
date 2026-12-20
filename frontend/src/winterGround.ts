import {
  BufferAttribute, Color, MathUtils, Mesh, MeshPhysicalMaterial, MeshStandardMaterial,
  PlaneGeometry, ShaderChunk, Vector2, type Scene,
} from 'three'
import type { WinterSurface } from './winterAssets'

export type RoadCentre = (z: number) => number
export type GroundHeight = (x: number, z: number) => number

export function checkpointSnow(z: number) {
  const distance = -z
  return MathUtils.smoothstep(distance, 5, 27) *
    Math.max(1 - MathUtils.smoothstep(distance, 77, 96), .8 * MathUtils.smoothstep(distance, 105, 145))
}

export function roadElevation(z: number) {
  return .59 * Math.sin(-z * .035) + .23 * Math.sin(-z * .106)
}

export function groundHeight(roadX: RoadCentre): GroundHeight {
  return (x, z) => {
    const offset = x - roadX(z)
    const edge = Math.abs(offset)
    const verge = MathUtils.smoothstep(edge, 4.35, 11)
    const valley = MathUtils.smoothstep(edge, 9, 40)
    const hills = MathUtils.smoothstep(edge, 21, 102)
    const folds = Math.abs(Math.sin(x * .026 + z * .021) * Math.cos(z * .019 - x * .014))
    return roadElevation(z) + verge * (.12 + .3 * Math.sin(x * .72 + z * .32))
      + valley * (.44 + .9 * Math.sin(x * .15 - z * .11))
      + hills * (3 + 29 * folds ** 1.45)
  }
}

type RoadLighting = { rearAxle: Vector2; forward: Vector2 }

function blendSnow(material: MeshStandardMaterial, snow: WinterSurface, lighting?: RoadLighting) {
  material.customProgramCacheKey = () => lighting ? 'road-with-tracks' : 'snow-ground'
  material.onBeforeCompile = shader => {
    shader.uniforms.snowColourMap = { value: snow.map }
    shader.uniforms.snowNormalMap = { value: snow.normalMap }
    shader.uniforms.snowArmMap = { value: snow.roughnessMap }
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nattribute float snowCoverage; varying float vSnow; varying vec2 vSnowUv;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvSnow = snowCoverage; vSnowUv = vec2(position.x, -position.z) * .76;')
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
        uniform sampler2D snowColourMap;
        uniform sampler2D snowNormalMap;
        uniform sampler2D snowArmMap;
        varying float vSnow;
        varying vec2 vSnowUv;
      `)
      .replace('#include <map_fragment>', `#include <map_fragment>
        vec3 snowColour = texture2D(snowColourMap, vSnowUv).rgb;
        float brokenEdge = .23 * sin(vSnowUv.x * 5.7 + vSnowUv.y * 9.2) * sin(vSnowUv.y * 2.9 - vSnowUv.x * 7.1);
        float snowBlend = smoothstep(.24, .71, vSnow + brokenEdge * sin(3.14159 * vSnow));
        diffuseColor.rgb = mix(diffuseColor.rgb, snowColour * vec3(.66, .72, .77), snowBlend);
      `)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
        vec2 snowSurface = texture2D(snowArmMap, vSnowUv).rg;
        roughnessFactor = mix(roughnessFactor, snowSurface.g, snowBlend);
      `)
      .replace('#include <aomap_fragment>', ShaderChunk.aomap_fragment.replace(
        '( texture2D( aoMap, vAoMapUv ).r - 1.0 )',
        '( mix(texture2D(aoMap, vAoMapUv).r, snowSurface.r, snowBlend) - 1.0 )',
      ))
      .replace('#include <normal_fragment_maps>', ShaderChunk.normal_fragment_maps.replace(
        'mapN.xy *= normalScale;',
        'mapN = mix(mapN, texture2D(snowNormalMap, vSnowUv).xyz * 2.0 - 1.0, snowBlend); mapN.xy *= normalScale;',
      ))
      .replace('#include <lights_physical_fragment>', `#include <lights_physical_fragment>
        #ifdef USE_CLEARCOAT
          material.clearcoat *= 1.0 - snowBlend;
        #endif
      `)
    if (lighting) {
      shader.uniforms.rearLampCentre = { value: lighting.rearAxle }
      shader.uniforms.truckDirection = { value: lighting.forward }
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <common>', '#include <common>\nuniform vec2 rearLampCentre; uniform vec2 truckDirection;')
        .replace('float snowBlend = smoothstep(.24, .71, vSnow + brokenEdge * sin(3.14159 * vSnow));', `
          float laneOffset = vMapUv.x * 2.35;
          float tyreDistance = abs(abs(abs(laneOffset) - 1.13) - .89);
          float treadVariation = texture2D(roughnessMap, vRoughnessMapUv * vec2(1.0, 1.61)).g;
          float wetTrack = (1.0 - smoothstep(.092, .31, tyreDistance)) * (.72 + .28 * treadVariation);
          float snowBlend = smoothstep(.24, .71, vSnow + brokenEdge * sin(3.14159 * vSnow)) * (1.0 - wetTrack * .9);
          diffuseColor.rgb *= 1.0 - wetTrack * .37;
        `)
        .replace('mix(roughnessFactor, snowSurface.g, snowBlend)', 'mix(roughnessFactor * (1.0 - .48 * wetTrack), snowSurface.g, snowBlend)')
        .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
          vec2 offsetFromLamps = vSnowUv * vec2(1.0, -1.0) / .76 - rearLampCentre;
          float distanceBack = dot(offsetFromLamps, -truckDirection);
          float acrossLamps = dot(offsetFromLamps, vec2(-truckDirection.y, truckDirection.x));
          float spread = .15 + .054 * max(0.0, distanceBack);
          float lobeDistance = (abs(acrossLamps) - .94) / spread;
          float reflection = exp(-1.55 * lobeDistance * lobeDistance)
            * smoothstep(.11, .83, distanceBack) * (1.0 - smoothstep(1.75, 6.15, distanceBack));
          float reflectionTexture = .60 + .4 * texture2D(roughnessMap, vRoughnessMapUv * vec2(.72, 4.8)).g;
          totalEmissiveRadiance += vec3(.37, .055, .035) * reflection * reflectionTexture * (1.0 - snowBlend);
        `)
    }
  }
}

export function addWinterGround(
  scene: Scene, roadX: RoadCentre, height: GroundHeight, forest: WinterSurface, asphalt: WinterSurface, snow: WinterSurface,
  depots: { x: number; z: number }[],
) {
  const terrain = new PlaneGeometry(272, 348, 154, 174)
  terrain.rotateX(-Math.PI / 2)
  terrain.translate(0, 0, -99)
  const positions = terrain.attributes.position
  const uv = terrain.attributes.uv
  const coverage = new Float32Array(positions.count)
  const colors = new Float32Array(positions.count * 3)
  const shade = new Color()
  for (let i = 0; i < positions.count; i++) {
    const x = positions.getX(i)
    const z = positions.getZ(i)
    positions.setY(i, height(x, z) - .035)
    uv.setXY(i, x / 2.55, -z / 2.55)
    const distance = Math.abs(x - roadX(z))
    const drift = Math.sin(x * .68 + z * .22) * .36
      + Math.sin(z * .49 - x * .21) * .29 + Math.cos(x * .23 + z * .26) * .2
    const shoulder = MathUtils.smoothstep(distance, 3.35, 4.7) * (1 - MathUtils.smoothstep(distance, 6.6, 11.5))
    const winter = checkpointSnow(z)
    const woodlandSnow = .28 * winter * MathUtils.smoothstep(distance, 4, 7.8)
    coverage[i] = MathUtils.clamp((drift - .035) * 1.38 + shoulder * (.62 + .24 * winter) + woodlandSnow, 0, 1)
    shade.setScalar(.65 + .2 * Math.sin(x * .22 + z * .33) ** 2).toArray(colors, i * 3)
  }
  terrain.setAttribute('snowCoverage', new BufferAttribute(coverage, 1))
  terrain.setAttribute('color', new BufferAttribute(colors, 3))
  terrain.computeVertexNormals()
  const earth = new MeshStandardMaterial({ ...forest, color: 0xadaba8, normalScale: new Vector2(.9, .9), vertexColors: true })
  blendSnow(earth, snow)
  const ground = new Mesh(terrain, earth)
  ground.receiveShadow = true
  scene.add(ground)

  const pavement = new PlaneGeometry(8.8, 291, 22, 205)
  pavement.rotateX(-Math.PI / 2)
  const roadPositions = pavement.attributes.position
  const roadUV = pavement.attributes.uv
  const shoulderSnow = new Float32Array(roadPositions.count)
  const dampPatches = new Float32Array(roadPositions.count * 3)
  for (let i = 0; i < roadPositions.count; i++) {
    const lane = roadPositions.getX(i)
    const z = roadPositions.getZ(i) - 102
    roadPositions.setXYZ(i, roadX(z) + lane, roadElevation(z) + .026 - .021 * (lane / 4.4) ** 2, z)
    roadUV.setXY(i, lane / 2.35, -z / 2.35)
    const scattered = .53 * Math.sin(z * .54 + lane * 1.2) + .23 * Math.sin(z * 2.17)
    const winter = checkpointSnow(z)
    shoulderSnow[i] = MathUtils.clamp(
      MathUtils.smoothstep(Math.abs(lane) + scattered, 3.33 - .52 * winter, 4.61) *
      (.77 + .22 * Math.sin(z * .31) ** 2) +
      winter * (.1 + .18 * MathUtils.smoothstep(.2, .9, Math.abs(lane) / 3.75)),
      0, 1,
    )
    const wetness = Math.sin(z * .46 + lane * .9) * Math.sin(z * .29 - lane * 1.4)
    shade.setScalar(.79 + .17 * wetness).toArray(dampPatches, i * 3)
  }
  pavement.setAttribute('snowCoverage', new BufferAttribute(shoulderSnow, 1))
  pavement.setAttribute('color', new BufferAttribute(dampPatches, 3))
  pavement.computeVertexNormals()
  const wetRoad = new MeshPhysicalMaterial({
    ...asphalt, color: 0x8b8e8f, vertexColors: true, normalScale: new Vector2(.75, .75),
    roughness: .82, clearcoat: .68, clearcoatRoughness: .21, envMapIntensity: .7,
  })
  const lighting = { rearAxle: new Vector2(), forward: new Vector2(0, -1) }
  blendSnow(wetRoad, snow, lighting)
  const road = new Mesh(pavement, wetRoad)
  road.receiveShadow = true
  scene.add(road)

  for (const depot of depots) {
    const apron = new PlaneGeometry(1, 1, 10, 14)
    const points = apron.attributes.position
    const textureUV = apron.attributes.uv
    const powder = new Float32Array(points.count)
    const tones = new Float32Array(points.count * 3)
    for (let i = 0; i < points.count; i++) {
      const along = textureUV.getX(i)
      const cross = textureUV.getY(i) - .5
      const z = depot.z + MathUtils.lerp(10.2, 4.3, along) - cross * MathUtils.lerp(5.1, 9.2, along)
      const x = MathUtils.lerp(roadX(z) + 3.6, depot.x + 4.3, along)
      points.setXYZ(i, x, height(x, z) + .045, z)
      textureUV.setXY(i, x / 2.35, -z / 2.35)
      powder[i] = MathUtils.smoothstep(Math.abs(cross) + Math.sin(x * 1.85) * .037, .33, .5)
      shade.setScalar(.69 + .18 * along).toArray(tones, i * 3)
    }
    // The UV quads run toward -z, matching the upward winding of the main road.
    apron.setAttribute('snowCoverage', new BufferAttribute(powder, 1))
    apron.setAttribute('color', new BufferAttribute(tones, 3))
    apron.computeVertexNormals()
    const access = new Mesh(apron, wetRoad)
    access.receiveShadow = true
    scene.add(access)
  }

  for (const side of [-1, 1]) {
    const drift = new PlaneGeometry(1, 1, 12, 150)
    const points = drift.attributes.position
    const tex = drift.attributes.uv
    const coat = new Float32Array(points.count)
    const tint = new Float32Array(points.count * 3)
    for (let i = 0; i < points.count; i++) {
      const across = tex.getX(i)
      const z = -8 - tex.getY(i) * 89
      const winter = checkpointSnow(z)
      const edge = 4.17 + .15 * Math.sin(z * .72) + .085 * Math.sin(z * 2.37)
      const x = roadX(z) + side * (edge + across * (2.25 + .64 * Math.sin(z * .22) ** 2))
      const bank = (1 - MathUtils.smoothstep(.22, .99, Math.abs(across - .32) / .68))
        * (.21 + .2 * Math.sin(z * .64 + across * 3.5) ** 2)
      points.setXYZ(i, x, height(x, z) + winter * bank - .05 * MathUtils.smoothstep(.78, 1, across), z)
      tex.setXY(i, x / 2.55, -z / 2.55)
      coat[i] = winter * (1 - MathUtils.smoothstep(.56, 1, across)) * (.79 + .2 * Math.sin(z * 1.8 + across * 5) ** 2)
      shade.setScalar(.77 + .2 * Math.sin(z * .48) ** 2).toArray(tint, i * 3)
    }
    if (side === -1) {
      const triangles = drift.index!
      for (let i = 0; i < triangles.count; i += 3) {
        const first = triangles.getX(i)
        triangles.setX(i, triangles.getX(i + 1))
        triangles.setX(i + 1, first)
      }
    }
    drift.computeVertexNormals()
    drift.setAttribute('snowCoverage', new BufferAttribute(coat, 1))
    drift.setAttribute('color', new BufferAttribute(tint, 3))
    const verge = new Mesh(drift, earth)
    verge.receiveShadow = true
    scene.add(verge)
  }
  return lighting
}
