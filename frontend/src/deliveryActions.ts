import type { Mutation } from './api'
import type { Delivery, Emergency } from './blanket-run-contract/types'

export const beforePickup: readonly Delivery['status'][] = ['pending_acceptance', 'reserved', 'en_route_pickup']
export const emergencyReasons = ['vehicle_breakdown','road_blockage','unavailable','other'] as const satisfies Emergency['reason'][]

export const deliveryActions = {
  claimDelivery: {label:'Accept assignment', roles:['volunteer'], states:['pending_acceptance']},
  startPickupJourney: {label:'Start pickup journey', roles:['volunteer'], states:['reserved']},
  confirmPickup: {label:'Confirm pickup', roles:['centre','admin'], states:['en_route_pickup']},
  updateLocation: {label:'Record simulated position', roles:['volunteer'], states:['en_route_pickup','in_transit']},
  reportEmergency: {label:'Report emergency', roles:['volunteer','admin'], states:[...beforePickup,'in_transit']},
  confirmHandover: {label:'Confirm handover', roles:['admin'], states:['handover_pending']},
  completeDelivery: {label:'Confirm receipt', roles:['shelter','admin'], states:['in_transit']},
  cancelDelivery: {label:'Cancel delivery', roles:['admin','volunteer'], states:beforePickup},
} as const satisfies Record<string,{label:string; roles:readonly string[]; states:readonly Delivery['status'][]}>

export type DeliveryAction = keyof typeof deliveryActions

export function availableActions(role: string, status: Delivery['status']) {
  return (Object.keys(deliveryActions) as DeliveryAction[]).filter(key => {
    const {roles,states}: {roles:readonly string[]; states:readonly string[]} = deliveryActions[key]
    return roles.includes(role) && states.includes(status)
  })
}

export function deliveryMutation(key: DeliveryAction, id: string, idempotencyKey: string,
  fields: FormData): Mutation<DeliveryAction> {
  const base = {id,idempotencyKey}
  const text = (name: string) => String(fields.get(name) ?? '').trim()
  const position = () => ({latitude:Number(text('latitude')),longitude:Number(text('longitude'))})
  const quantity = () => Number(text('quantity'))
  switch (key) {
    case 'claimDelivery': return {...base,key,body:null}
    case 'startPickupJourney': return {...base,key,body:null}
    case 'confirmPickup': return {...base,key,body:{quantity:quantity()}}
    case 'updateLocation': return {...base,key,body:{position:position(),tracking_mode:'simulated'}}
    case 'reportEmergency': return {...base,key,body:{reason:text('reason') as Emergency['reason'],position:position(),note:text('note')}}
    case 'confirmHandover': return {...base,key,body:{backup_volunteer_id:text('backup'),quantity:quantity(),confirmation_code:text('code')}}
    case 'completeDelivery': return {...base,key,body:{received_quantity:quantity(),confirmation_code:text('code')}}
    case 'cancelDelivery': return {...base,key,body:{reason:text('reason')}}
  }
}
