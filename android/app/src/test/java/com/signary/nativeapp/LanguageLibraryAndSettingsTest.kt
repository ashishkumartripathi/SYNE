package com.signary.nativeapp

import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import com.signary.nativeapp.data.LanguageCode
import com.signary.nativeapp.data.LanguageLibraryManager
import com.signary.nativeapp.data.LibraryInstallStatus
import com.signary.nativeapp.data.SettingsRepository
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import kotlin.io.path.createTempDirectory

class LanguageLibraryAndSettingsTest {

    @Test
    fun `ASL and ISL packs remain isolated and support pause resume cancel verify and removal offline`() {
        val mgr = LanguageLibraryManager()
        val list = mgr.list()
        val asl = list.first { it.languageCode == LanguageCode.ASL }
        val isl = list.first { it.languageCode == LanguageCode.ISL }
        assertNotEquals(asl.id, isl.id)
        assertEquals(LibraryInstallStatus.INSTALLED, asl.status)
        assertEquals(LibraryInstallStatus.NOT_INSTALLED, isl.status)

        mgr.beginDownload(isl.id)
        val partial = mgr.advanceProgress(isl.id, 9_200_000L)
        assertEquals(50, partial.progressPercent)

        val paused = mgr.pauseDownload(isl.id)
        assertEquals(LibraryInstallStatus.PAUSED, paused.status)

        val resumed = mgr.resumeDownload(isl.id)
        assertEquals(LibraryInstallStatus.DOWNLOADING, resumed.status)

        val failed = mgr.verifyAndInstall(isl.id, "corrupted".toByteArray())
        assertEquals(LibraryInstallStatus.ERROR, failed.status)
        assertTrue(failed.errorMessage!!.contains("SHA-256 mismatch"))

        val canceled = mgr.cancelDownload(isl.id)
        assertEquals(LibraryInstallStatus.NOT_INSTALLED, canceled.status)

        val validBytes = "valid-isl-pack".toByteArray()
        val validHash = LanguageLibraryManager.sha256Hex(validBytes)
        mgr.beginDownload(isl.id)
        val installed = mgr.verifyAndInstall(isl.id, validBytes, validHash)
        assertEquals(LibraryInstallStatus.INSTALLED, installed.status)
        assertEquals(100, installed.progressPercent)

        val removed = mgr.removeLibrary(isl.id)
        assertEquals(LibraryInstallStatus.NOT_INSTALLED, removed.status)
    }

    @Test
    fun `settings repository hides advanced engineering options by default and persists language choice offline`() = runBlocking {
        val tempDir = createTempDirectory("syne-settings-test").toFile()
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
        try {
            val ds = PreferenceDataStoreFactory.create(scope = scope) {
                File(tempDir, "test_settings.preferences_pb")
            }
            val repo = SettingsRepository(ds)
            val initial = repo.settings.first()
            assertFalse(initial.showAdvancedOptions)
            assertEquals(LanguageCode.ASL, initial.selectedLanguageCode)

            repo.setSelectedLanguageCode(LanguageCode.ISL)
            repo.setShowAdvancedOptions(true)
            repo.setInstalledLibraryIds(setOf("asl-starter-v1", "isl-foundation-v1"))
            val updated = repo.settings.first()
            assertEquals(LanguageCode.ISL, updated.selectedLanguageCode)
            assertTrue(updated.showAdvancedOptions)
            assertTrue(updated.installedLibraryIds.contains("isl-foundation-v1"))

            // Restoring installed packs in a fresh LanguageLibraryManager preserves installed status offline
            val restoredMgr = LanguageLibraryManager()
            restoredMgr.restoreInstalled(updated.installedLibraryIds)
            assertEquals(LibraryInstallStatus.INSTALLED, restoredMgr.get("isl-foundation-v1")?.status)
        } finally {
            scope.cancel()
            tempDir.deleteRecursively()
        }
    }
}
