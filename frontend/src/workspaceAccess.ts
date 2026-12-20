import { ApiFailure, get } from './api'

export const roleNames = {
  admin: 'Administrator', donor: 'Donor', volunteer: 'Volunteer',
  shelter: 'Shelter', centre: 'Collection Centre',
}
export type Role = keyof typeof roleNames

// Fixed examples from the synthetic fixture set. These IDs never select an API identity.
export const datasetCentreId = 'C001'
export const datasetVolunteerId = 'V001'

export const workspacePages = {
  dashboard: 'Dashboard', centres: 'Collection centres', shelters: 'Shelters',
  requests: 'Shelter requests', volunteers: 'Volunteers', donations: 'Donations',
  allocations: 'Allocation', deliveries: 'Deliveries', map: 'Operations Map', analytics: 'Analytics',
}
export type Page = keyof typeof workspacePages

const navigation: Record<Role, Page[]> = {
  admin: Object.keys(workspacePages) as Page[],
  donor: ['dashboard', 'donations', 'volunteers'],
  shelter: ['dashboard', 'shelters', 'requests', 'allocations', 'deliveries', 'volunteers'],
  centre: ['dashboard', 'centres', 'donations', 'deliveries', 'volunteers'],
  volunteer: ['dashboard', 'volunteers', 'deliveries'],
}
export const pagesFor = (role: Role) => navigation[role]
export const startPage: Record<Role, Page> = {
  admin: 'dashboard', donor: 'donations', shelter: 'shelters', centre: 'centres', volunteer: 'volunteers',
}

export async function readHostedWorkspace(signal: AbortSignal, read: typeof get = get): Promise<Role | null> {
  // The frozen API exposes capabilities instead of a user profile. Match only
  // the documented combinations of successful and forbidden scoped reads.
  async function allowed(operation: 'dashboard' | 'listApplications' | 'listRequests' | 'listDonations' | 'listDeliveries') {
    try {
      await read(operation, signal)
      return true
    } catch (error) {
      if (error instanceof ApiFailure && error.status === 403) return false
      throw error
    }
  }

  if (await allowed('listApplications')) return 'admin'
  if (await allowed('listRequests')) return 'shelter'
  const [donations, deliveries] = await Promise.all([allowed('listDonations'), allowed('listDeliveries')])
  if (donations) return deliveries ? 'centre' : 'donor'
  if (deliveries) return 'volunteer'
  if (!await allowed('dashboard')) {
    throw new Error('Your account needs an approved Blanket Run access grant. Contact your network coordinator.')
  }
  return null
}
