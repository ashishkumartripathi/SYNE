package com.signary.nativeapp

import com.signary.nativeapp.auth.AuthApiException
import com.signary.nativeapp.auth.AuthRepository
import com.signary.nativeapp.auth.AuthSessionInfo
import com.signary.nativeapp.auth.AuthStatusSummary
import com.signary.nativeapp.auth.AuthTokenBundle
import com.signary.nativeapp.auth.AuthTokenVault
import com.signary.nativeapp.auth.AuthTransport
import com.signary.nativeapp.auth.AuthUrls
import com.signary.nativeapp.auth.AuthUser
import com.signary.nativeapp.auth.ConnectivityChecker
import com.signary.nativeapp.auth.JvmTestAesCipher
import com.signary.nativeapp.auth.PersistedAuthRecord
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.nio.charset.StandardCharsets

private class EncryptedMemoryVault(
    private val cipher: JvmTestAesCipher = JvmTestAesCipher(),
) : AuthTokenVault {
    var encryptedBlob: String? = null
    private var backendUrl: String? = null

    override suspend fun load(): PersistedAuthRecord? {
        val blob = encryptedBlob ?: return null
        val plain = cipher.decrypt(blob)?.let { String(it, StandardCharsets.UTF_8) } ?: return null
        val parts = plain.split("|")
        if (parts.size < 6) return null
        return PersistedAuthRecord(
            backendUrl = parts[0],
            accessToken = parts[1],
            refreshToken = parts[2],
            accessExpiresAtEpochSec = parts[3].toLong(),
            session = AuthSessionInfo(
                id = parts[4],
                deviceName = "Pixel 8",
                platform = "android_native",
                ipPrefix = "127.0.0.0/24",
                current = true,
                createdAt = "2026-12-06T00:00:00Z",
                lastUsedAt = "2026-12-06T00:00:00Z",
                expiresAt = "2027-01-05T00:00:00Z",
                revokedAt = null,
            ),
            user = AuthUser(
                id = parts[5],
                email = parts[6],
                displayName = parts[7],
                status = "active",
                preferredHand = parts[8],
                bio = parts[9],
                emailVerified = false,
                emailVerifiedAt = null,
                createdAt = "2026-12-06T00:00:00Z",
                updatedAt = "2026-12-06T00:00:00Z",
            ),
        )
    }

    override suspend fun save(record: PersistedAuthRecord) {
        val packed = listOf(
            record.backendUrl,
            record.accessToken,
            record.refreshToken,
            record.accessExpiresAtEpochSec.toString(),
            record.session.id,
            record.user.id,
            record.user.email,
            record.user.displayName,
            record.user.preferredHand,
            record.user.bio,
        ).joinToString("|")
        encryptedBlob = cipher.encrypt(packed.toByteArray(StandardCharsets.UTF_8))
        backendUrl = record.backendUrl
    }

    override suspend fun loadBackendUrl(): String? = backendUrl

    override suspend fun saveBackendUrl(url: String) {
        backendUrl = url
    }

    override suspend fun clearSession() {
        encryptedBlob = null
    }
}

private class FakeAuthTransport : AuthTransport {
    var user = AuthUser(
        id = "u-1",
        email = "signer@example.com",
        displayName = "Alice Signer",
        status = "active",
        preferredHand = "unspecified",
        bio = "",
        emailVerified = false,
        emailVerifiedAt = null,
        createdAt = "2026-12-06T00:00:00Z",
        updatedAt = "2026-12-06T00:00:00Z",
    )
    var activeSession = AuthSessionInfo(
        id = "sess-android-1",
        deviceName = "Pixel 8",
        platform = "android_native",
        ipPrefix = "127.0.0.0/24",
        current = true,
        createdAt = "2026-12-06T00:00:00Z",
        lastUsedAt = "2026-12-06T00:00:00Z",
        expiresAt = "2027-01-05T00:00:00Z",
        revokedAt = null,
    )
    var expireNextRefresh = false
    var failGetMeWith401Once = false
    var failProtectedOnce = false
    var logoutCalled = false

    override fun getStatus(baseUrl: String): AuthStatusSummary =
        AuthStatusSummary(databaseConfigured = true, emailDeliveryConfigured = false)

    override fun register(
        baseUrl: String,
        email: String,
        password: String,
        displayName: String,
        deviceName: String,
    ): AuthTokenBundle {
        user = user.copy(email = email, displayName = displayName)
        return AuthTokenBundle(
            accessToken = "acc-initial",
            expiresIn = 900L,
            refreshToken = "ref-initial",
            refreshExpiresIn = 3600L,
            session = activeSession.copy(deviceName = deviceName),
            user = user,
            emailDeliveryConfigured = false,
        )
    }

    override fun login(baseUrl: String, email: String, password: String, deviceName: String): AuthTokenBundle =
        register(baseUrl, email, password, user.displayName, deviceName)

    override fun refresh(baseUrl: String, refreshToken: String): AuthTokenBundle {
        if (expireNextRefresh) {
            throw AuthApiException(401, "session_expired", "Session expired")
        }
        return AuthTokenBundle(
            accessToken = "acc-rotated",
            expiresIn = 900L,
            refreshToken = "ref-rotated",
            refreshExpiresIn = 3600L,
            session = activeSession,
            user = user,
            emailDeliveryConfigured = false,
        )
    }

    override fun logout(baseUrl: String, accessToken: String, allDevices: Boolean) {
        logoutCalled = true
    }

    override fun getMe(baseUrl: String, accessToken: String): Pair<AuthUser, AuthSessionInfo> {
        if (failGetMeWith401Once) {
            failGetMeWith401Once = false
            throw AuthApiException(401, "token_expired", "Expired")
        }
        return user to activeSession
    }

    override fun updateProfile(
        baseUrl: String,
        accessToken: String,
        displayName: String?,
        preferredHand: String?,
        bio: String?,
    ): AuthUser {
        if (failProtectedOnce) {
            failProtectedOnce = false
            throw AuthApiException(401, "token_expired", "Expired")
        }
        user = user.copy(
            displayName = displayName ?: user.displayName,
            preferredHand = preferredHand ?: user.preferredHand,
            bio = bio ?: user.bio,
        )
        return user
    }

    override fun listSessions(baseUrl: String, accessToken: String): List<AuthSessionInfo> =
        listOf(activeSession)

    override fun revokeSession(baseUrl: String, accessToken: String, sessionId: String) {}

    override fun changePassword(
        baseUrl: String,
        accessToken: String,
        currentPassword: String,
        newPassword: String,
        revokeOtherSessions: Boolean,
    ) {}

    override fun requestVerification(baseUrl: String, accessToken: String?): String =
        throw AuthApiException(503, "email_provider_unconfigured", "Unconfigured")

    override fun confirmVerification(baseUrl: String, token: String): AuthUser = user.copy(emailVerified = true)

    override fun requestPasswordReset(baseUrl: String, email: String): String =
        throw AuthApiException(503, "email_provider_unconfigured", "Unconfigured")

    override fun confirmPasswordReset(baseUrl: String, token: String, newPassword: String) {}
}

class AuthWorkflowTest {

    @Test
    fun `url validation allows local loopback http and rejects insecure remote http`() {
        assertEquals("http://10.0.2.2:8000", AuthUrls.normalizeAndValidate("http://10.0.2.2:8000/"))
        assertEquals("https://api.signary.org", AuthUrls.normalizeAndValidate("https://api.signary.org/"))
        try {
            AuthUrls.normalizeAndValidate("http://api.signary.org")
            fail("Expected insecure remote HTTP rejection")
        } catch (ex: AuthApiException) {
            assertEquals("insecure_remote_url", ex.errorCode)
        }
    }

    @Test
    fun `register encrypts tokens without storing password and persists across restart`() = runTest {
        val vault = EncryptedMemoryVault()
        val transport = FakeAuthTransport()
        val online = ConnectivityChecker { true }
        val repo1 = AuthRepository(vault, transport, online, deviceNameProvider = { "Pixel 8" }, clockEpochSeconds = { 1000L })

        val registered = repo1.register("alice@example.com", "StrongPass99!", "Alice", "http://10.0.2.2:8000")
        assertTrue(registered)
        assertNotNull(vault.encryptedBlob)
        assertFalse(vault.encryptedBlob!!.contains("StrongPass99!"))
        assertFalse(vault.encryptedBlob!!.contains("acc-initial"))

        // Second repository instance simulating app cold start restores encrypted session cleanly
        val repo2 = AuthRepository(vault, transport, online, clockEpochSeconds = { 1100L })
        repo2.initialize()
        assertTrue(repo2.state.value.isAuthenticated)
        assertEquals("alice@example.com", repo2.state.value.user?.email)
    }

    @Test
    fun `expired access token rotates automatically and revoked refresh clears session`() = runTest {
        val vault = EncryptedMemoryVault()
        val transport = FakeAuthTransport()
        val repo = AuthRepository(vault, transport, ConnectivityChecker { true }, clockEpochSeconds = { 1000L })

        assertTrue(repo.login("alice@example.com", "StrongPass99!", "http://10.0.2.2:8000"))

        transport.failProtectedOnce = true
        assertTrue(repo.updateProfile("Alice Updated", "left", "ISL learner"))
        assertEquals("Alice Updated", repo.state.value.user?.displayName)
        assertEquals("ref-rotated", vault.load()?.refreshToken)

        // Now force 401 during refresh to simulate revoked/expired refresh token
        transport.failProtectedOnce = true
        transport.expireNextRefresh = true
        assertFalse(repo.updateProfile("Should Fail", "right", ""))
        assertFalse(repo.state.value.isAuthenticated)
        assertTrue(repo.state.value.sessionExpiredNotice)
        assertNull(vault.load())
    }

    @Test
    fun `offline mode blocks remote sign in with retryable error while preserving cached profile and logout`() = runTest {
        val vault = EncryptedMemoryVault()
        val transport = FakeAuthTransport()
        var connected = true
        val repo = AuthRepository(vault, transport, ConnectivityChecker { connected }, clockEpochSeconds = { 1000L })

        assertTrue(repo.login("alice@example.com", "StrongPass99!", "http://10.0.2.2:8000"))

        connected = false
        val restarted = AuthRepository(vault, transport, ConnectivityChecker { false }, clockEpochSeconds = { 1050L })
        restarted.initialize()
        assertTrue(restarted.state.value.isOffline)
        assertEquals("Alice Signer", restarted.state.value.user?.displayName)

        assertFalse(restarted.register("new@example.com", "StrongPass99!", "New User", "http://10.0.2.2:8000"))
        assertTrue(restarted.state.value.errorRetryable)
        assertEquals("offline", restarted.state.value.errorCode)

        // Logout clears local credentials even when disconnected
        assertTrue(restarted.logout(allDevices = false))
        assertNull(vault.load())
        assertFalse(restarted.state.value.isAuthenticated)
    }
}
