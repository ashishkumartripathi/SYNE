package com.signary.nativeapp.auth

import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.SocketTimeoutException
import java.net.URI
import java.net.URL
import java.nio.charset.StandardCharsets

object AuthUrls {
    const val DEFAULT_EMULATOR_URL = "http://10.0.2.2:8000"
    private val LOOPBACK_HOSTS = setOf("127.0.0.1", "localhost", "10.0.2.2", "::1")

    fun normalizeAndValidate(rawUrl: String): String {
        val trimmed = rawUrl.trim().trimEnd('/')
        if (trimmed.isEmpty()) {
            throw AuthApiException(0, "invalid_url", "Enter the Syne server URL.", retryable = false)
        }
        val uri = try {
            URI(trimmed)
        } catch (_: Exception) {
            throw AuthApiException(0, "invalid_url", "Server URL is malformed.", retryable = false)
        }
        val scheme = uri.scheme?.lowercase() ?: ""
        val host = uri.host?.lowercase() ?: ""
        if (host.isEmpty() || scheme !in setOf("http", "https")) {
            throw AuthApiException(0, "invalid_url", "Server URL must begin with https:// or http://.", retryable = false)
        }
        if (scheme == "http" && host !in LOOPBACK_HOSTS) {
            throw AuthApiException(
                0,
                "insecure_remote_url",
                "Remote servers must use https://. HTTP is restricted to local/emulator testing.",
                retryable = false,
            )
        }
        return trimmed
    }
}

class AuthApiException(
    val statusCode: Int,
    val errorCode: String,
    override val message: String,
    val retryable: Boolean = false,
) : RuntimeException(message)

object AuthJsonParser {
    fun parseUser(obj: JSONObject): AuthUser = AuthUser(
        id = obj.getString("id"),
        email = obj.getString("email"),
        displayName = obj.getString("displayName"),
        status = obj.optString("status", "active"),
        preferredHand = obj.optString("preferredHand", "unspecified"),
        bio = obj.optString("bio", ""),
        emailVerified = obj.optBoolean("emailVerified", false),
        emailVerifiedAt = if (obj.isNull("emailVerifiedAt")) null else obj.optString("emailVerifiedAt"),
        createdAt = obj.optString("createdAt", ""),
        updatedAt = obj.optString("updatedAt", ""),
    )

    fun userToJson(user: AuthUser): JSONObject = JSONObject().apply {
        put("id", user.id)
        put("email", user.email)
        put("displayName", user.displayName)
        put("status", user.status)
        put("preferredHand", user.preferredHand)
        put("bio", user.bio)
        put("emailVerified", user.emailVerified)
        put("emailVerifiedAt", user.emailVerifiedAt ?: JSONObject.NULL)
        put("createdAt", user.createdAt)
        put("updatedAt", user.updatedAt)
    }

    fun parseSession(obj: JSONObject): AuthSessionInfo = AuthSessionInfo(
        id = obj.getString("id"),
        deviceName = obj.optString("deviceName", "Syne device"),
        platform = obj.optString("platform", "unknown"),
        ipPrefix = if (obj.isNull("ipPrefix")) null else obj.optString("ipPrefix"),
        current = obj.optBoolean("current", false),
        createdAt = obj.optString("createdAt", ""),
        lastUsedAt = obj.optString("lastUsedAt", ""),
        expiresAt = obj.optString("expiresAt", ""),
        revokedAt = if (obj.isNull("revokedAt")) null else obj.optString("revokedAt"),
    )

    fun sessionToJson(session: AuthSessionInfo): JSONObject = JSONObject().apply {
        put("id", session.id)
        put("deviceName", session.deviceName)
        put("platform", session.platform)
        put("ipPrefix", session.ipPrefix ?: JSONObject.NULL)
        put("current", session.current)
        put("createdAt", session.createdAt)
        put("lastUsedAt", session.lastUsedAt)
        put("expiresAt", session.expiresAt)
        put("revokedAt", session.revokedAt ?: JSONObject.NULL)
    }

    fun parseTokenBundle(obj: JSONObject): AuthTokenBundle = AuthTokenBundle(
        accessToken = obj.getString("accessToken"),
        expiresIn = obj.getLong("expiresIn"),
        refreshToken = obj.getString("refreshToken"),
        refreshExpiresIn = obj.getLong("refreshExpiresIn"),
        session = parseSession(obj.getJSONObject("session")),
        user = parseUser(obj.getJSONObject("user")),
        emailDeliveryConfigured = obj.optBoolean("emailDeliveryConfigured", false),
    )

    fun parseSessionsList(arr: JSONArray): List<AuthSessionInfo> = buildList {
        for (i in 0 until arr.length()) {
            add(parseSession(arr.getJSONObject(i)))
        }
    }
}

interface AuthTransport {
    fun getStatus(baseUrl: String): AuthStatusSummary
    fun register(baseUrl: String, email: String, password: String, displayName: String, deviceName: String): AuthTokenBundle
    fun login(baseUrl: String, email: String, password: String, deviceName: String): AuthTokenBundle
    fun refresh(baseUrl: String, refreshToken: String): AuthTokenBundle
    fun logout(baseUrl: String, accessToken: String, allDevices: Boolean)
    fun getMe(baseUrl: String, accessToken: String): Pair<AuthUser, AuthSessionInfo>
    fun updateProfile(baseUrl: String, accessToken: String, displayName: String?, preferredHand: String?, bio: String?): AuthUser
    fun listSessions(baseUrl: String, accessToken: String): List<AuthSessionInfo>
    fun revokeSession(baseUrl: String, accessToken: String, sessionId: String)
    fun changePassword(baseUrl: String, accessToken: String, currentPassword: String, newPassword: String, revokeOtherSessions: Boolean)
    fun requestVerification(baseUrl: String, accessToken: String?): String
    fun confirmVerification(baseUrl: String, token: String): AuthUser
    fun requestPasswordReset(baseUrl: String, email: String): String
    fun confirmPasswordReset(baseUrl: String, token: String, newPassword: String)
}

class HttpAuthTransport(
    private val connectTimeoutMs: Int = 8000,
    private val readTimeoutMs: Int = 12000,
) : AuthTransport {

    private fun callJson(
        baseUrl: String,
        method: String,
        path: String,
        body: JSONObject? = null,
        accessToken: String? = null,
    ): JSONObject {
        val cleanBase = AuthUrls.normalizeAndValidate(baseUrl)
        val url = URL("$cleanBase/api/v1/auth$path")
        var conn: HttpURLConnection? = null
        try {
            conn = (url.openConnection() as HttpURLConnection).apply {
                requestMethod = method
                connectTimeout = connectTimeoutMs
                readTimeout = readTimeoutMs
                setRequestProperty("Accept", "application/json")
                if (accessToken != null) {
                    setRequestProperty("Authorization", "Bearer $accessToken")
                }
                if (body != null) {
                    doOutput = true
                    setRequestProperty("Content-Type", "application/json; charset=utf-8")
                    OutputStreamWriter(outputStream, StandardCharsets.UTF_8).use { writer ->
                        writer.write(body.toString())
                    }
                }
            }
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else (conn.errorStream ?: conn.inputStream)
            val raw = stream?.let { s ->
                BufferedReader(InputStreamReader(s, StandardCharsets.UTF_8)).use { it.readText() }
            }.orEmpty()
            val parsed = if (raw.isNotBlank()) JSONObject(raw) else JSONObject()
            if (code !in 200..299) {
                val errObj = parsed.optJSONObject("error")
                val errCode = errObj?.optString("code")?.takeIf { it.isNotBlank() } ?: "http_$code"
                val errMsg = errObj?.optString("message")?.takeIf { it.isNotBlank() }
                    ?: "Server returned HTTP $code."
                throw AuthApiException(
                    statusCode = code,
                    errorCode = errCode,
                    message = errMsg,
                    retryable = code == 429 || code == 503 || code >= 500,
                )
            }
            return parsed
        } catch (e: AuthApiException) {
            throw e
        } catch (e: SocketTimeoutException) {
            throw AuthApiException(0, "timeout", "Syne server timed out.", retryable = true)
        } catch (e: Exception) {
            throw AuthApiException(
                0,
                "network_error",
                "Cannot reach Syne backend at $cleanBase.",
                retryable = true,
            )
        } finally {
            conn?.disconnect()
        }
    }

    override fun getStatus(baseUrl: String): AuthStatusSummary {
        val obj = callJson(baseUrl, "GET", "/status")
        return AuthStatusSummary(
            databaseConfigured = obj.optBoolean("databaseConfigured", false),
            emailDeliveryConfigured = obj.optBoolean("emailDeliveryConfigured", false),
        )
    }

    override fun register(
        baseUrl: String,
        email: String,
        password: String,
        displayName: String,
        deviceName: String,
    ): AuthTokenBundle {
        val payload = JSONObject().apply {
            put("email", email)
            put("password", password)
            put("displayName", displayName)
            put("deviceName", deviceName)
            put("platform", "android_native")
        }
        return AuthJsonParser.parseTokenBundle(callJson(baseUrl, "POST", "/register", payload))
    }

    override fun login(
        baseUrl: String,
        email: String,
        password: String,
        deviceName: String,
    ): AuthTokenBundle {
        val payload = JSONObject().apply {
            put("email", email)
            put("password", password)
            put("deviceName", deviceName)
            put("platform", "android_native")
        }
        return AuthJsonParser.parseTokenBundle(callJson(baseUrl, "POST", "/login", payload))
    }

    override fun refresh(baseUrl: String, refreshToken: String): AuthTokenBundle {
        val payload = JSONObject().apply {
            put("refreshToken", refreshToken)
        }
        return AuthJsonParser.parseTokenBundle(callJson(baseUrl, "POST", "/refresh", payload))
    }

    override fun logout(baseUrl: String, accessToken: String, allDevices: Boolean) {
        val payload = JSONObject().apply {
            put("allDevices", allDevices)
        }
        callJson(baseUrl, "POST", "/logout", payload, accessToken)
    }

    override fun getMe(baseUrl: String, accessToken: String): Pair<AuthUser, AuthSessionInfo> {
        val res = callJson(baseUrl, "GET", "/me", null, accessToken)
        return AuthJsonParser.parseUser(res.getJSONObject("user")) to
            AuthJsonParser.parseSession(res.getJSONObject("session"))
    }

    override fun updateProfile(
        baseUrl: String,
        accessToken: String,
        displayName: String?,
        preferredHand: String?,
        bio: String?,
    ): AuthUser {
        val payload = JSONObject().apply {
            if (displayName != null) put("displayName", displayName)
            if (preferredHand != null) put("preferredHand", preferredHand)
            if (bio != null) put("bio", bio)
        }
        val res = callJson(baseUrl, "PUT", "/me", payload, accessToken)
        return AuthJsonParser.parseUser(res.getJSONObject("user"))
    }

    override fun listSessions(baseUrl: String, accessToken: String): List<AuthSessionInfo> {
        val res = callJson(baseUrl, "GET", "/sessions", null, accessToken)
        return AuthJsonParser.parseSessionsList(res.getJSONArray("sessions"))
    }

    override fun revokeSession(baseUrl: String, accessToken: String, sessionId: String) {
        callJson(baseUrl, "DELETE", "/sessions/$sessionId", null, accessToken)
    }

    override fun changePassword(
        baseUrl: String,
        accessToken: String,
        currentPassword: String,
        newPassword: String,
        revokeOtherSessions: Boolean,
    ) {
        val payload = JSONObject().apply {
            put("currentPassword", currentPassword)
            put("newPassword", newPassword)
            put("revokeOtherSessions", revokeOtherSessions)
        }
        callJson(baseUrl, "POST", "/password/change", payload, accessToken)
    }

    override fun requestVerification(baseUrl: String, accessToken: String?): String {
        val res = callJson(baseUrl, "POST", "/verification/request", JSONObject(), accessToken)
        return res.optString("message", "Verification email requested.")
    }

    override fun confirmVerification(baseUrl: String, token: String): AuthUser {
        val res = callJson(baseUrl, "POST", "/verification/confirm", JSONObject().put("token", token))
        return AuthJsonParser.parseUser(res.getJSONObject("user"))
    }

    override fun requestPasswordReset(baseUrl: String, email: String): String {
        val res = callJson(baseUrl, "POST", "/password-reset/request", JSONObject().put("email", email))
        return res.optString("message", "If an account exists, reset instructions have been sent.")
    }

    override fun confirmPasswordReset(baseUrl: String, token: String, newPassword: String) {
        val payload = JSONObject().apply {
            put("token", token)
            put("newPassword", newPassword)
        }
        callJson(baseUrl, "POST", "/password-reset/confirm", payload)
    }
}
