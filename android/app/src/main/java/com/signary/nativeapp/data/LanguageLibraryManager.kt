package com.signary.nativeapp.data

import java.security.MessageDigest

enum class LanguageCode(val code: String, val displayName: String) {
    ASL("asl", "American Sign Language (ASL)"),
    ISL("isl", "Indian Sign Language (ISL)"),
    ;

    companion object {
        fun fromCode(raw: String?): LanguageCode =
            entries.firstOrNull { it.code.equals(raw, ignoreCase = true) } ?: ASL
    }
}

enum class LibraryInstallStatus {
    NOT_INSTALLED,
    DOWNLOADING,
    PAUSED,
    VERIFYING,
    INSTALLED,
    ERROR,
}

enum class LibraryValidationTier {
    PROTOTYPE_CORE_STARTER,
    COMMUNITY_COHORT_PENDING,
    LINGUISTICALLY_VALIDATED,
}

data class LanguageLibraryEntry(
    val id: String,
    val languageCode: LanguageCode,
    val name: String,
    val version: String,
    val sizeBytes: Long,
    val sha256: String,
    val builtInStarter: Boolean,
    val validationTier: LibraryValidationTier,
    val scopeDisclosure: String,
    val status: LibraryInstallStatus,
    val progressPercent: Int = 0,
    val bytesDownloaded: Long = 0L,
    val errorMessage: String? = null,
)

class LanguageLibraryManager {
    private val entries = linkedMapOf<String, LanguageLibraryEntry>()

    init {
        defaultCatalog().forEach { entries[it.id] = it }
    }

    fun list(): List<LanguageLibraryEntry> = entries.values.toList()

    fun get(id: String): LanguageLibraryEntry? = entries[id]

    fun beginDownload(id: String): LanguageLibraryEntry {
        val current = entries[id] ?: error("Unknown language library: $id")
        val next = current.copy(
            status = LibraryInstallStatus.DOWNLOADING,
            errorMessage = null,
            progressPercent = if (current.status == LibraryInstallStatus.PAUSED) current.progressPercent else 0,
            bytesDownloaded = if (current.status == LibraryInstallStatus.PAUSED) current.bytesDownloaded else 0L,
        )
        entries[id] = next
        return next
    }

    fun advanceProgress(id: String, bytesDownloaded: Long): LanguageLibraryEntry {
        val current = entries[id] ?: error("Unknown language library: $id")
        val clamped = bytesDownloaded.coerceIn(0L, current.sizeBytes)
        val pct = if (current.sizeBytes > 0) ((clamped * 100L) / current.sizeBytes).toInt().coerceIn(0, 99) else 99
        val next = current.copy(
            status = LibraryInstallStatus.DOWNLOADING,
            bytesDownloaded = clamped,
            progressPercent = pct,
        )
        entries[id] = next
        return next
    }

    fun pauseDownload(id: String): LanguageLibraryEntry {
        val current = entries[id] ?: error("Unknown language library: $id")
        val next = current.copy(status = LibraryInstallStatus.PAUSED)
        entries[id] = next
        return next
    }

    fun resumeDownload(id: String): LanguageLibraryEntry {
        val current = entries[id] ?: error("Unknown language library: $id")
        require(current.status == LibraryInstallStatus.PAUSED || current.status == LibraryInstallStatus.ERROR) {
            "Library $id is not paused or failed."
        }
        val next = current.copy(status = LibraryInstallStatus.DOWNLOADING, errorMessage = null)
        entries[id] = next
        return next
    }

    fun cancelDownload(id: String): LanguageLibraryEntry {
        val current = entries[id] ?: error("Unknown language library: $id")
        val next = current.copy(
            status = if (current.builtInStarter) LibraryInstallStatus.INSTALLED else LibraryInstallStatus.NOT_INSTALLED,
            progressPercent = if (current.builtInStarter) 100 else 0,
            bytesDownloaded = if (current.builtInStarter) current.sizeBytes else 0L,
            errorMessage = null,
        )
        entries[id] = next
        return next
    }

    fun verifyAndInstall(id: String, payload: ByteArray, expectedSha256: String? = null): LanguageLibraryEntry {
        val current = entries[id] ?: error("Unknown language library: $id")
        entries[id] = current.copy(status = LibraryInstallStatus.VERIFYING, errorMessage = null)
        val actualHash = sha256Hex(payload)
        val targetHash = (expectedSha256 ?: current.sha256).lowercase()
        if (actualHash != targetHash) {
            val failed = current.copy(
                status = LibraryInstallStatus.ERROR,
                errorMessage = "Integrity verification failed (SHA-256 mismatch). Existing packs preserved.",
            )
            entries[id] = failed
            return failed
        }
        val installed = current.copy(
            status = LibraryInstallStatus.INSTALLED,
            progressPercent = 100,
            bytesDownloaded = payload.size.toLong(),
            errorMessage = null,
        )
        entries[id] = installed
        return installed
    }

    fun restoreInstalled(installedIds: Set<String>) {
        installedIds.forEach { id ->
            val current = entries[id] ?: return@forEach
            entries[id] = current.copy(
                status = LibraryInstallStatus.INSTALLED,
                progressPercent = 100,
                bytesDownloaded = current.sizeBytes,
                errorMessage = null,
            )
        }
    }

    fun failDownload(id: String, message: String): LanguageLibraryEntry {
        val current = entries[id] ?: error("Unknown language library: $id")
        val next = current.copy(
            status = LibraryInstallStatus.ERROR,
            errorMessage = message,
        )
        entries[id] = next
        return next
    }

    fun removeLibrary(id: String): LanguageLibraryEntry {
        val current = entries[id] ?: error("Unknown language library: $id")
        require(!current.builtInStarter) { "Built-in offline starter pack cannot be removed." }
        val removed = current.copy(
            status = LibraryInstallStatus.NOT_INSTALLED,
            progressPercent = 0,
            bytesDownloaded = 0L,
            errorMessage = null,
        )
        entries[id] = removed
        return removed
    }

    companion object {
        fun sha256Hex(bytes: ByteArray): String =
            MessageDigest.getInstance("SHA-256")
                .digest(bytes)
                .joinToString("") { "%02x".format(it) }

        fun defaultCatalog(): List<LanguageLibraryEntry> = listOf(
            LanguageLibraryEntry(
                id = "asl-starter-v1",
                languageCode = LanguageCode.ASL,
                name = "American Sign Language (ASL)",
                version = "1.0.0",
                sizeBytes = 7_820_000L,
                sha256 = "8e092497e197f565ec91b92e8dceb1c9ec9c84f75c0956c874045d02515fb627",
                builtInStarter = true,
                validationTier = LibraryValidationTier.PROTOTYPE_CORE_STARTER,
                scopeDisclosure = "Offline 12-pose static starter vocabulary. Full continuous ASL translation ships as a future validated download.",
                status = LibraryInstallStatus.INSTALLED,
                progressPercent = 100,
                bytesDownloaded = 7_820_000L,
            ),
            LanguageLibraryEntry(
                id = "isl-foundation-v1",
                languageCode = LanguageCode.ISL,
                name = "Indian Sign Language (ISL)",
                version = "1.0.0-alpha",
                sizeBytes = 18_400_000L,
                sha256 = "1bac47cbfeba9aaea9aea5a9e1132c7f2d977f2e24d2f3c0dd1260d0648fc055",
                builtInStarter = false,
                validationTier = LibraryValidationTier.COMMUNITY_COHORT_PENDING,
                scopeDisclosure = "Separate ISL namespace. Optional downloadable foundation library awaiting multi-signer ISL validation.",
                status = LibraryInstallStatus.NOT_INSTALLED,
                progressPercent = 0,
                bytesDownloaded = 0L,
            ),
        )
    }
}
