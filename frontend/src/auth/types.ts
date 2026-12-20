export type AuthPlatform = 'windows_tauri' | 'android_native' | 'web' | 'unknown'
export type PreferredHand = 'unspecified' | 'left' | 'right'

export interface AuthUser {
  id: string
  email: string
  displayName: string
  status: string
  preferredHand: PreferredHand
  bio: string
  emailVerified: boolean
  emailVerifiedAt: string | null
  createdAt: string
  updatedAt: string
}

export interface AuthSessionInfo {
  id: string
  deviceName: string
  platform: AuthPlatform
  ipPrefix: string | null
  current: boolean
  createdAt: string
  lastUsedAt: string
  expiresAt: string
  revokedAt: string | null
}

export interface AuthTokenBundle {
  tokenType: string
  accessToken: string
  expiresIn: number
  refreshToken: string
  refreshExpiresIn: number
  session: AuthSessionInfo
  user: AuthUser
  emailDeliveryConfigured: boolean
}

export interface AuthStatusSummary {
  databaseConfigured: boolean
  emailDeliveryConfigured: boolean
  passwordPolicy: {
    minLength: number
    maxLength: number
    requiresUppercase: boolean
    requiresLowercase: boolean
    requiresDigit: boolean
  }
}

export interface DpapiVaultEnvelope {
  backendUrl: string
  refreshToken: string
  sessionId: string
  userId: string
  userEmail: string
  displayName: string
}

export interface SecureCredentialVault {
  readonly storageKind: 'windows_dpapi' | 'memory_only'
  load(): Promise<DpapiVaultEnvelope | null>
  save(envelope: DpapiVaultEnvelope): Promise<void>
  clear(): Promise<void>
}
