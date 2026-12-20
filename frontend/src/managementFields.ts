import type { Coordinate } from './blanket-run-contract/types'

export function textField(fields: FormData, name: string) {
  return String(fields.get(name) ?? '')
}

export function requiredText(fields: FormData, name: string, label: string) {
  const value = textField(fields, name)
  if (!value.trim()) throw new Error(`Enter ${label}.`)
  return value
}

export function contactNumber(fields: FormData) {
  const value = textField(fields, 'contact_number')
  if (!value.replace(/[\s().+-]/g, '')) throw new Error('Enter a contact number.')
  return value
}

export function countField(fields: FormData, name: string, label: string) {
  const value = Number(requiredText(fields, name, label))
  if (!Number.isSafeInteger(value) || value < 0) throw new Error(`Enter ${label} as a nonnegative whole number.`)
  return value
}

export function coordinates(fields: FormData): Coordinate {
  const latitude = Number(requiredText(fields, 'latitude', 'latitude'))
  const longitude = Number(requiredText(fields, 'longitude', 'longitude'))
  if (!Number.isFinite(latitude) || Math.abs(latitude) > 90 ||
      !Number.isFinite(longitude) || Math.abs(longitude) > 180) {
    throw new Error('Enter a latitude from −90 to 90 and a longitude from −180 to 180.')
  }
  return {latitude, longitude}
}
