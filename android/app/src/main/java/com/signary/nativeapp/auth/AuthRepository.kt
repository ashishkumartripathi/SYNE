package com.signary.nativeapp.auth

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.Build
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

fun interface ConnectivityChecker {
    fun isConnected(): Boolean
}

class AndroidConnectivityChecker(private val context: Context) : ConnectivityChecker {
    override fun isConnected(): Boolean {
        val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager
            ?: return false
        val active = cm.activeNetwork ?: return false
        val caps = cm.getNetworkCapabilities(active) ?: return false
        return caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
    }
}

class AuthRepository(
    private val vault: AuthTokenVault,
    private val transport: AuthTransport = HttpAuthTransport(),
    private val connectivityChecker: ConnectivityChecker,
    private val deviceNameProvider: () -> String = { "${Build.MANUFACTURER} ${Build.MODEL}".trim() },
    private val clockEpochSeconds: () -> Long = { System.currentTimeMillis() / 1000L },
) {
    private val _state = MutableStateFlow(AuthUiState())
    val state: StateFlow<AuthUiState> = _state.asStateFlow()

    private val refreshMutex = Mutex()

    suspend fun initialize() {
        val savedUrl = vault.loadBackendUrl() ?: AuthUrls.DEFAULT_EMULATOR_URL
        val saved = vault.load()
        val offline = !connectivityChecker.isConnected()
        if (saved == null) {
            _state.value = _state.value.copy(
                backendUrl = savedUrl,
                isOffline = offline,
                isLoading = false,
            )
            return
        }
        _state.value = _state.value.copy(
            backendUrl = saved.backendUrl,
            isOffline = offline,
            user = saved.user,
            currentSession = saved.session,
            isLoading = false,
        )
        if (!offline) {
            refreshOrValidateSession()
        }
    }

    suspend fun setBackendUrl(rawUrl: String): Boolean {
        return try {
            val clean = AuthUrls.normalizeAndValidate(rawUrl)
            vault.saveBackendUrl(clean)
            val status = if (connectivityChecker.isConnected()) {
                withContext(Dispatchers.IO) { transport.getStatus(clean) }
            } else {
                null
            }
            _state.value = _state.value.copy(
                backendUrl = clean,
                isOffline = !connectivityChecker.isConnected(),
                emailDeliveryConfigured = status?.emailDeliveryConfigured ?: _state.value.emailDeliveryConfigured,
                errorMessage = null,
                errorCode = null,
                statusMessage = if (status != null) {
                    "Connected to $clean (Identity DB ${if (status.databaseConfigured) "ready" else "unconfigured"})."
                } else {
                    "Saved server URL $clean (offline)."
                },
            )
            true
        } catch (e: AuthApiException) {
            _state.value = _state.value.copy(
                errorMessage = e.message,
                errorCode = e.errorCode,
                errorRetryable = e.retryable,
            )
            false
        }
    }

    suspend fun register(email: String, password: String, displayName: String, serverUrl: String? = null): Boolean {
        if (!connectivityChecker.isConnected()) {
            _state.value = _state.value.copy(
                isOffline = true,
                errorCode = "offline",
                errorMessage = "Device is offline. Connect to create your Syne account; local recognition stays available.",
                errorRetryable = true,
            )
            return false
        }
        val targetUrl = (serverUrl ?: _state.value.backendUrl)
        _state.value = _state.value.copy(isLoading = true, errorMessage = null, errorCode = null, statusMessage = null)
        return try {
            val cleanUrl = AuthUrls.normalizeAndValidate(targetUrl)
            val bundle = withContext(Dispatchers.IO) {
                transport.register(cleanUrl, email.trim(), password, displayName.trim(), deviceNameProvider())
            }
            persistBundle(cleanUrl, bundle)
            _state.value = _state.value.copy(
                backendUrl = cleanUrl,
                isLoading = false,
                isOffline = false,
                sessionExpiredNotice = false,
                user = bundle.user,
                currentSession = bundle.session,
                activeSessions = listOf(bundle.session),
                emailDeliveryConfigured = bundle.emailDeliveryConfigured,
                errorMessage = null,
                statusMessage = "Account created and signed in.",
            )
            true
        } catch (e: AuthApiException) {
            _state.value = _state.value.copy(
                isLoading = false,
                isOffline = e.errorCode == "network_error",
                errorMessage = e.message,
                errorCode = e.errorCode,
                errorRetryable = e.retryable,
            )
            false
        }
    }

    suspend fun login(email: String, password: String, serverUrl: String? = null): Boolean {
        if (!connectivityChecker.isConnected()) {
            _state.value = _state.value.copy(
                isOffline = true,
                errorCode = "offline",
                errorMessage = "Device is offline. Connect to sign in; local recognition remains active.",
                errorRetryable = true,
            )
            return false
        }
        val targetUrl = (serverUrl ?: _state.value.backendUrl)
        _state.value = _state.value.copy(isLoading = true, errorMessage = null, errorCode = null, statusMessage = null)
        return try {
            val cleanUrl = AuthUrls.normalizeAndValidate(targetUrl)
            val bundle = withContext(Dispatchers.IO) {
                transport.login(cleanUrl, email.trim(), password, deviceNameProvider())
            }
            persistBundle(cleanUrl, bundle)
            val sessions = runCatching {
                withContext(Dispatchers.IO) { transport.listSessions(cleanUrl, bundle.accessToken) }
            }.getOrDefault(listOf(bundle.session))
            _state.value = _state.value.copy(
                backendUrl = cleanUrl,
                isLoading = false,
                isOffline = false,
                sessionExpiredNotice = false,
                user = bundle.user,
                currentSession = bundle.session,
                activeSessions = sessions,
                emailDeliveryConfigured = bundle.emailDeliveryConfigured,
                errorMessage = null,
                statusMessage = "Signed in as ${bundle.user.displayName}.",
            )
            true
        } catch (e: AuthApiException) {
            _state.value = _state.value.copy(
                isLoading = false,
                isOffline = e.errorCode == "network_error",
                errorMessage = e.message,
                errorCode = e.errorCode,
                errorRetryable = e.retryable,
            )
            false
        }
    }

    private suspend fun rotateTokenLocked(expectedRefreshToken: String, backendUrl: String): PersistedAuthRecord {
        return refreshMutex.withLock {
            val latest = vault.load()
            if (latest != null && latest.refreshToken != expectedRefreshToken &&
                clockEpochSeconds() < latest.accessExpiresAtEpochSec - 15L
            ) {
                return@withLock latest
            }
            val tokenToUse = latest?.refreshToken ?: expectedRefreshToken
            val urlToUse = latest?.backendUrl ?: backendUrl
            val refreshed = withContext(Dispatchers.IO) {
                transport.refresh(urlToUse, tokenToUse)
            }
            persistBundle(urlToUse, refreshed)
        }
    }

    suspend fun refreshOrValidateSession(): Boolean {
        val current = vault.load() ?: return false
        if (!connectivityChecker.isConnected()) {
            _state.value = _state.value.copy(
                isOffline = true,
                user = current.user,
                currentSession = current.session,
                errorCode = "offline",
                errorMessage = "Offline: showing cached profile. Account changes require connectivity.",
                errorRetryable = true,
            )
            return false
        }
        _state.value = _state.value.copy(isLoading = true, errorMessage = null, errorCode = null)
        return try {
            var record = current
            if (clockEpochSeconds() >= current.accessExpiresAtEpochSec - 30L) {
                record = rotateTokenLocked(current.refreshToken, current.backendUrl)
            }
            val (user, session) = try {
                withContext(Dispatchers.IO) { transport.getMe(record.backendUrl, record.accessToken) }
            } catch (e: AuthApiException) {
                if (e.statusCode == 401) {
                    record = rotateTokenLocked(record.refreshToken, record.backendUrl)
                    withContext(Dispatchers.IO) { transport.getMe(record.backendUrl, record.accessToken) }
                } else {
                    throw e
                }
            }
            val updatedRecord = record.copy(user = user, session = session)
            vault.save(updatedRecord)
            val sessions = withContext(Dispatchers.IO) {
                transport.listSessions(updatedRecord.backendUrl, updatedRecord.accessToken)
            }
            _state.value = _state.value.copy(
                backendUrl = updatedRecord.backendUrl,
                isLoading = false,
                isOffline = false,
                sessionExpiredNotice = false,
                user = user,
                currentSession = session,
                activeSessions = sessions,
            )
            true
        } catch (e: AuthApiException) {
            if (e.statusCode == 401) {
                handleExpiredOrRevoked("Your session expired or was revoked. Sign in again to continue syncing.")
            } else {
                _state.value = _state.value.copy(
                    isLoading = false,
                    isOffline = e.errorCode == "network_error",
                    errorMessage = e.message,
                    errorCode = e.errorCode,
                    errorRetryable = e.retryable,
                )
            }
            false
        }
    }

    suspend fun updateProfile(displayName: String, preferredHand: String, bio: String): Boolean {
        return withValidToken { record ->
            val updatedUser = withContext(Dispatchers.IO) {
                transport.updateProfile(
                    record.backendUrl,
                    record.accessToken,
                    displayName = displayName.trim(),
                    preferredHand = preferredHand,
                    bio = bio.trim(),
                )
            }
            vault.save(record.copy(user = updatedUser))
            _state.value = _state.value.copy(
                isLoading = false,
                user = updatedUser,
                errorMessage = null,
                statusMessage = "Profile updated.",
            )
        }
    }

    suspend fun revokeSession(sessionId: String): Boolean {
        val revokingSelf = _state.value.currentSession?.id == sessionId
        val ok = withValidToken { record ->
            withContext(Dispatchers.IO) {
                transport.revokeSession(record.backendUrl, record.accessToken, sessionId)
            }
            if (revokingSelf) {
                vault.clearSession()
                _state.value = AuthUiState(
                    backendUrl = record.backendUrl,
                    statusMessage = "Current device session revoked.",
                )
            } else {
                val remaining = withContext(Dispatchers.IO) {
                    transport.listSessions(record.backendUrl, record.accessToken)
                }
                _state.value = _state.value.copy(
                    isLoading = false,
                    activeSessions = remaining,
                    statusMessage = "Session revoked.",
                )
            }
        }
        return ok
    }

    suspend fun logout(allDevices: Boolean): Boolean {
        val current = vault.load()
        _state.value = _state.value.copy(isLoading = true, errorMessage = null)
        if (current != null && connectivityChecker.isConnected()) {
            runCatching {
                withContext(Dispatchers.IO) {
                    transport.logout(current.backendUrl, current.accessToken, allDevices)
                }
            }
        }
        vault.clearSession()
        _state.value = AuthUiState(
            backendUrl = current?.backendUrl ?: _state.value.backendUrl,
            isOffline = !connectivityChecker.isConnected(),
            statusMessage = if (allDevices) "Signed out across all devices." else "Signed out on this device.",
        )
        return true
    }

    suspend fun changePassword(currentPassword: String, newPassword: String, revokeOtherSessions: Boolean): Boolean {
        return withValidToken { record ->
            withContext(Dispatchers.IO) {
                transport.changePassword(
                    record.backendUrl,
                    record.accessToken,
                    currentPassword,
                    newPassword,
                    revokeOtherSessions,
                )
            }
            val sessions = withContext(Dispatchers.IO) {
                transport.listSessions(record.backendUrl, record.accessToken)
            }
            _state.value = _state.value.copy(
                isLoading = false,
                activeSessions = sessions,
                statusMessage = "Password changed.",
            )
        }
    }

    suspend fun requestEmailVerification(): String? {
        var msg: String? = null
        withValidToken { record ->
            val responseMsg = withContext(Dispatchers.IO) {
                transport.requestVerification(record.backendUrl, record.accessToken)
            }
            msg = responseMsg
            _state.value = _state.value.copy(isLoading = false, statusMessage = responseMsg)
        }
        return msg
    }

    suspend fun confirmEmailVerification(token: String): Boolean {
        if (!connectivityChecker.isConnected()) {
            _state.value = _state.value.copy(isOffline = true, errorMessage = "Offline: connect to verify email.", errorRetryable = true)
            return false
        }
        _state.value = _state.value.copy(isLoading = true, errorMessage = null)
        return try {
            val cleanUrl = AuthUrls.normalizeAndValidate(_state.value.backendUrl)
            val verifiedUser = withContext(Dispatchers.IO) {
                transport.confirmVerification(cleanUrl, token.trim())
            }
            val existing = vault.load()
            if (existing != null && existing.user.id == verifiedUser.id) {
                vault.save(existing.copy(user = verifiedUser))
            }
            _state.value = _state.value.copy(
                isLoading = false,
                user = verifiedUser,
                statusMessage = "Email verified.",
            )
            true
        } catch (e: AuthApiException) {
            _state.value = _state.value.copy(isLoading = false, errorMessage = e.message, errorCode = e.errorCode, errorRetryable = e.retryable)
            false
        }
    }

    suspend fun requestPasswordReset(email: String, serverUrl: String? = null): String? {
        if (!connectivityChecker.isConnected()) {
            _state.value = _state.value.copy(isOffline = true, errorMessage = "Device is offline.", errorRetryable = true)
            return null
        }
        _state.value = _state.value.copy(isLoading = true, errorMessage = null, errorCode = null, statusMessage = null)
        return try {
            val cleanUrl = AuthUrls.normalizeAndValidate(serverUrl ?: _state.value.backendUrl)
            val msg = withContext(Dispatchers.IO) { transport.requestPasswordReset(cleanUrl, email.trim()) }
            _state.value = _state.value.copy(isLoading = false, backendUrl = cleanUrl, statusMessage = msg)
            msg
        } catch (e: AuthApiException) {
            _state.value = _state.value.copy(
                isLoading = false,
                errorMessage = e.message,
                errorCode = e.errorCode,
                errorRetryable = e.retryable,
            )
            null
        }
    }

    suspend fun confirmPasswordReset(token: String, newPassword: String, serverUrl: String? = null): Boolean {
        if (!connectivityChecker.isConnected()) {
            _state.value = _state.value.copy(isOffline = true, errorMessage = "Device is offline.", errorRetryable = true)
            return false
        }
        _state.value = _state.value.copy(isLoading = true, errorMessage = null, errorCode = null)
        return try {
            val cleanUrl = AuthUrls.normalizeAndValidate(serverUrl ?: _state.value.backendUrl)
            withContext(Dispatchers.IO) {
                transport.confirmPasswordReset(cleanUrl, token.trim(), newPassword)
            }
            vault.clearSession()
            _state.value = _state.value.copy(
                isLoading = false,
                user = null,
                currentSession = null,
                activeSessions = emptyList(),
                statusMessage = "Password reset complete. Sign in with your new password.",
            )
            true
        } catch (e: AuthApiException) {
            _state.value = _state.value.copy(isLoading = false, errorMessage = e.message, errorCode = e.errorCode, errorRetryable = e.retryable)
            false
        }
    }

    fun clearFeedback() {
        _state.value = _state.value.copy(errorMessage = null, errorCode = null, statusMessage = null)
    }

    private suspend fun withValidToken(block: suspend (PersistedAuthRecord) -> Unit): Boolean {
        val current = vault.load()
        if (current == null) {
            handleExpiredOrRevoked("Sign in required.")
            return false
        }
        if (!connectivityChecker.isConnected()) {
            _state.value = _state.value.copy(
                isOffline = true,
                errorCode = "offline",
                errorMessage = "Device is offline. Retry once connected.",
                errorRetryable = true,
            )
            return false
        }
        _state.value = _state.value.copy(isLoading = true, errorMessage = null, errorCode = null, statusMessage = null)
        return try {
            var activeRecord = current
            if (clockEpochSeconds() >= current.accessExpiresAtEpochSec - 30L) {
                activeRecord = rotateTokenLocked(current.refreshToken, current.backendUrl)
            }
            try {
                block(activeRecord)
                true
            } catch (e: AuthApiException) {
                if (e.statusCode == 401) {
                    val rotated = rotateTokenLocked(activeRecord.refreshToken, activeRecord.backendUrl)
                    block(rotated)
                    true
                } else {
                    throw e
                }
            }
        } catch (e: AuthApiException) {
            if (e.statusCode == 401) {
                handleExpiredOrRevoked("Session expired or revoked. Please sign in again.")
            } else {
                _state.value = _state.value.copy(
                    isLoading = false,
                    isOffline = e.errorCode == "network_error",
                    errorMessage = e.message,
                    errorCode = e.errorCode,
                    errorRetryable = e.retryable,
                )
            }
            false
        }
    }

    private suspend fun persistBundle(backendUrl: String, bundle: AuthTokenBundle): PersistedAuthRecord {
        val rec = PersistedAuthRecord(
            backendUrl = backendUrl,
            accessToken = bundle.accessToken,
            refreshToken = bundle.refreshToken,
            accessExpiresAtEpochSec = clockEpochSeconds() + bundle.expiresIn,
            session = bundle.session,
            user = bundle.user,
        )
        vault.save(rec)
        return rec
    }

    private suspend fun handleExpiredOrRevoked(message: String) {
        vault.clearSession()
        _state.value = _state.value.copy(
            isLoading = false,
            sessionExpiredNotice = true,
            user = null,
            currentSession = null,
            activeSessions = emptyList(),
            errorCode = "session_expired",
            errorMessage = message,
            errorRetryable = false,
        )
    }
}
