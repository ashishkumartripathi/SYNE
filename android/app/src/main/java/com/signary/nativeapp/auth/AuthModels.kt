package com.signary.nativeapp.auth

data class AuthUser(
    val id: String,
    val email: String,
    val displayName: String,
    val status: String,
    val preferredHand: String,
    val bio: String,
    val emailVerified: Boolean,
    val emailVerifiedAt: String?,
    val createdAt: String,
    val updatedAt: String,
)

data class AuthSessionInfo(
    val id: String,
    val deviceName: String,
    val platform: String,
    val ipPrefix: String?,
    val current: Boolean,
    val createdAt: String,
    val lastUsedAt: String,
    val expiresAt: String,
    val revokedAt: String?,
)

data class AuthTokenBundle(
    val accessToken: String,
    val expiresIn: Long,
    val refreshToken: String,
    val refreshExpiresIn: Long,
    val session: AuthSessionInfo,
    val user: AuthUser,
    val emailDeliveryConfigured: Boolean,
)

data class AuthStatusSummary(
    val databaseConfigured: Boolean,
    val emailDeliveryConfigured: Boolean,
)

data class PersistedAuthRecord(
    val backendUrl: String,
    val accessToken: String,
    val refreshToken: String,
    val accessExpiresAtEpochSec: Long,
    val session: AuthSessionInfo,
    val user: AuthUser,
)

data class AuthUiState(
    val backendUrl: String = AuthUrls.DEFAULT_EMULATOR_URL,
    val isLoading: Boolean = false,
    val isOffline: Boolean = false,
    val sessionExpiredNotice: Boolean = false,
    val user: AuthUser? = null,
    val currentSession: AuthSessionInfo? = null,
    val activeSessions: List<AuthSessionInfo> = emptyList(),
    val emailDeliveryConfigured: Boolean? = null,
    val errorMessage: String? = null,
    val errorCode: String? = null,
    val errorRetryable: Boolean = false,
    val statusMessage: String? = null,
) {
    val isAuthenticated: Boolean
        get() = user != null && currentSession != null
}
