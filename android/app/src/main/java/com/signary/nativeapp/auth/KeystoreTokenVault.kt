package com.signary.nativeapp.auth

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.first
import org.json.JSONObject
import java.nio.charset.StandardCharsets
import java.security.KeyStore
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

private val Context.identityVaultStore: DataStore<Preferences> by preferencesDataStore(name = "signary_identity_vault")

interface SecretCipher {
    fun encrypt(plaintext: ByteArray): String
    fun decrypt(encoded: String): ByteArray?
}

interface AuthTokenVault {
    suspend fun load(): PersistedAuthRecord?
    suspend fun save(record: PersistedAuthRecord)
    suspend fun loadBackendUrl(): String?
    suspend fun saveBackendUrl(url: String)
    suspend fun clearSession()
}

/**
 * Encrypts serialized session blobs with an AES-256-GCM key held inside AndroidKeyStore.
 * Never persists raw user passwords.
 */
class AndroidKeyStoreCipher(
    private val keyAlias: String = "signary_identity_aes_v1",
) : SecretCipher {

    private fun getOrCreateKey(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        val existing = ks.getEntry(keyAlias, null) as? KeyStore.SecretKeyEntry
        if (existing != null) {
            return existing.secretKey
        }
        val keyGenerator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        val spec = KeyGenParameterSpec.Builder(
            keyAlias,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
        )
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .setRandomizedEncryptionRequired(true)
            .build()
        keyGenerator.init(spec)
        return keyGenerator.generateKey()
    }

    override fun encrypt(plaintext: ByteArray): String {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey())
        val iv = cipher.iv
        val ciphertext = cipher.doFinal(plaintext)
        val combined = ByteArray(1 + iv.size + ciphertext.size)
        combined[0] = iv.size.toByte()
        System.arraycopy(iv, 0, combined, 1, iv.size)
        System.arraycopy(ciphertext, 0, combined, 1 + iv.size, ciphertext.size)
        return Base64.encodeToString(combined, Base64.NO_WRAP)
    }

    override fun decrypt(encoded: String): ByteArray? {
        return try {
            val combined = Base64.decode(encoded, Base64.DEFAULT)
            if (combined.size < 14) return null
            val ivLen = combined[0].toInt() and 0xFF
            if (ivLen < 12 || combined.size <= 1 + ivLen) return null
            val iv = combined.copyOfRange(1, 1 + ivLen)
            val ciphertext = combined.copyOfRange(1 + ivLen, combined.size)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, getOrCreateKey(), GCMParameterSpec(128, iv))
            cipher.doFinal(ciphertext)
        } catch (_: Throwable) {
            null
        }
    }
}

class KeystoreDataStoreVault(
    private val context: Context,
    private val cipher: SecretCipher = AndroidKeyStoreCipher(),
) : AuthTokenVault {

    private companion object {
        val KEY_ENCRYPTED_SESSION = stringPreferencesKey("encrypted_session_v1")
        val KEY_BACKEND_URL = stringPreferencesKey("backend_url_v1")
    }

    override suspend fun load(): PersistedAuthRecord? {
        val prefs = context.identityVaultStore.data.first()
        val blob = prefs[KEY_ENCRYPTED_SESSION] ?: return null
        val decrypted = cipher.decrypt(blob) ?: return null
        return try {
            val json = JSONObject(String(decrypted, StandardCharsets.UTF_8))
            val userJson = json.getJSONObject("user")
            val sessionJson = json.getJSONObject("session")
            PersistedAuthRecord(
                backendUrl = json.getString("backendUrl"),
                accessToken = json.getString("accessToken"),
                refreshToken = json.getString("refreshToken"),
                accessExpiresAtEpochSec = json.getLong("accessExpiresAtEpochSec"),
                session = AuthJsonParser.parseSession(sessionJson),
                user = AuthJsonParser.parseUser(userJson),
            )
        } catch (_: Throwable) {
            clearSession()
            null
        }
    }

    override suspend fun save(record: PersistedAuthRecord) {
        val payload = JSONObject().apply {
            put("backendUrl", record.backendUrl)
            put("accessToken", record.accessToken)
            put("refreshToken", record.refreshToken)
            put("accessExpiresAtEpochSec", record.accessExpiresAtEpochSec)
            put("session", AuthJsonParser.sessionToJson(record.session))
            put("user", AuthJsonParser.userToJson(record.user))
        }.toString()
        val encrypted = cipher.encrypt(payload.toByteArray(StandardCharsets.UTF_8))
        context.identityVaultStore.edit { prefs ->
            prefs[KEY_ENCRYPTED_SESSION] = encrypted
            prefs[KEY_BACKEND_URL] = record.backendUrl
        }
    }

    override suspend fun loadBackendUrl(): String? {
        val prefs = context.identityVaultStore.data.first()
        return prefs[KEY_BACKEND_URL]
    }

    override suspend fun saveBackendUrl(url: String) {
        context.identityVaultStore.edit { prefs ->
            prefs[KEY_BACKEND_URL] = url
        }
    }

    override suspend fun clearSession() {
        context.identityVaultStore.edit { prefs ->
            prefs.remove(KEY_ENCRYPTED_SESSION)
        }
    }
}

/**
 * Software AES-GCM cipher strictly for JVM unit tests where AndroidKeyStore is absent.
 */
internal class JvmTestAesCipher : SecretCipher {
    private val key = KeyGenerator.getInstance("AES").apply { init(256, SecureRandom()) }.generateKey()
    private val rng = SecureRandom()

    override fun encrypt(plaintext: ByteArray): String {
        val iv = ByteArray(12).also { rng.nextBytes(it) }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key, GCMParameterSpec(128, iv))
        val out = cipher.doFinal(plaintext)
        val combined = ByteArray(1 + iv.size + out.size)
        combined[0] = iv.size.toByte()
        System.arraycopy(iv, 0, combined, 1, iv.size)
        System.arraycopy(out, 0, combined, 1 + iv.size, out.size)
        return java.util.Base64.getEncoder().encodeToString(combined)
    }

    override fun decrypt(encoded: String): ByteArray? {
        return try {
            val combined = java.util.Base64.getDecoder().decode(encoded)
            val ivLen = combined[0].toInt() and 0xFF
            val iv = combined.copyOfRange(1, 1 + ivLen)
            val ct = combined.copyOfRange(1 + ivLen, combined.size)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, iv))
            cipher.doFinal(ct)
        } catch (_: Throwable) {
            null
        }
    }
}
