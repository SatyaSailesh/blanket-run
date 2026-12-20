import {
  BoxGeometry, CapsuleGeometry, Group, MathUtils, Mesh, MeshStandardMaterial, PointLight, SphereGeometry,
  type Object3D,
} from 'three'
import { blanketStack } from './blankets'
import type { loadReliefTruck } from './reliefTruck'

export type CargoPhase = 'idle' | 'open' | 'confirmed'

function addDriver(cab: Object3D) {
  const driver = new Group()
  driver.position.set(.66, 2.06, 3.47)
  const jacket = new MeshStandardMaterial({color: 0x977242, roughness: .9})
  const skin = new MeshStandardMaterial({color: 0x9b6b53, roughness: .8})
  const cap = new MeshStandardMaterial({color: 0x243d3a, roughness: 1})
  const torso = new Mesh(new CapsuleGeometry(.19, .24, 4, 8), jacket)
  torso.rotation.x = .20
  const head = new Mesh(new SphereGeometry(.139, 12, 8), skin)
  head.scale.set(.91, 1.17, .97)
  head.position.set(0, .34, .035)
  const hat = new Mesh(new SphereGeometry(.145, 12, 8, 0, Math.PI * 2, 0, Math.PI * .57), cap)
  hat.position.copy(head.position).y += .04
  driver.add(torso, head, hat)
  for (const side of [-1, 1]) {
    const arm = new Mesh(new CapsuleGeometry(.055, .25, 3, 7), jacket)
    arm.position.set(side * .17, -.08, .20)
    arm.rotation.x = 1.1
    driver.add(arm)
  }
  cab.add(driver)
}

export function requestCargo({truck, body, doors, rearMarking}: Awaited<ReturnType<typeof loadReliefTruck>>) {
  addDriver(body)
  const reveal = new Group()
  reveal.visible = false
  truck.add(reveal)
  const lining = new MeshStandardMaterial({color: 0x44494c, roughness: .82, metalness: .17})
  const deck = new MeshStandardMaterial({color: 0x60544b, roughness: .96})
  const interior = new Group()
  for (const [width, height, length, x, y, z, material] of [
    [2.16, .07, 2.12, 0, 1.085, 2.72, deck],
    [2.16, .06, 2.12, 0, 3.26, 2.72, lining],
    [2.16, 2.18, .05, 0, 2.17, 1.67, lining],
    [.06, 2.18, 2.12, -1.05, 2.17, 2.72, lining],
    [.06, 2.18, 2.12, 1.05, 2.17, 2.72, lining],
  ] as const) {
    const panel = new Mesh(new BoxGeometry(width, height, length), material)
    panel.position.set(x, y, z)
    interior.add(panel)
  }
  truck.add(interior)
  const stack = blanketStack()
  stack.scale.setScalar(.49)
  stack.position.set(.22, 1.37, 3.31)
  const secondStack = stack.clone()
  secondStack.position.set(-.37, 1.34, 3.02)
  secondStack.scale.setScalar(.37)
  const lamp = new PointLight(0xffd292, 11, 4)
  lamp.position.set(0, 2.57, 3.32)
  lamp.visible = false
  truck.add(lamp)
  reveal.add(stack, secondStack)
  let last: CargoPhase = 'idle'
  let time = 0
  let arrival = 0
  let driving = 0
  return (phase: CargoPhase, elapsed: number) => {
    if (last !== phase) {
      last = phase
      time = 0
    }
    time += Math.min(elapsed, .16)
    const open = phase === 'open'
    const confirmed = phase === 'confirmed'
    arrival = MathUtils.damp(arrival, open || confirmed ? 1 : 0, 5, Math.min(elapsed, .16))
    const closing = confirmed ? MathUtils.smoothstep(time, .47, 1.4) : 0
    const swing = arrival * (1 - closing)
    for (const door of doors) door.rotation.y = -1.51 * Math.sign(door.position.x) * swing
    if (rearMarking) rearMarking.visible = swing < .04
    reveal.visible = swing > .035
    lamp.visible = reveal.visible
    lamp.intensity = 11 * swing
    driving = confirmed ? MathUtils.smoothstep(time, 1.35, 3.7) : MathUtils.damp(driving, 0, 5, Math.min(elapsed, .16))
    return {approach: arrival, departure: driving}
  }
}

