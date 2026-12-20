import { beforeEach, describe, expect, it } from 'vitest'
import {
  computeSha256Hex,
  EVERYDAY_PHRASES,
  LanguageLibraryManager,
} from './languageLibraries'

describe('Downloadable ASL & ISL Language Libraries & Offline Persistence', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('keeps ASL and ISL strictly isolated, persists selection offline without accounts, and includes starter pack', () => {
    const mgr = new LanguageLibraryManager()
    const libs = mgr.list()

    const asl = libs.find((l) => l.languageCode === 'asl')
    const isl = libs.find((l) => l.languageCode === 'isl')
    expect(asl).toBeDefined()
    expect(isl).toBeDefined()
    expect(asl!.id).not.toBe(isl!.id)
    expect(asl!.status).toBe('installed')
    expect(isl!.status).toBe('not_installed')

    mgr.switchActiveLanguage('isl')
    const reloaded = new LanguageLibraryManager()
    expect(reloaded.getActiveLanguage()).toBe('isl')
    expect(EVERYDAY_PHRASES.length).toBeGreaterThanOrEqual(5)
  })

  it('supports resumable download pause, resume, cancel, SHA-256 verification fail-closed, install, and removal', async () => {
    const mgr = new LanguageLibraryManager()
    const packId = 'isl-foundation-v1'

    mgr.beginDownload(packId)
    mgr.advanceProgress(packId, 9_200_000)
    const paused = mgr.pauseDownload(packId)
    expect(paused.status).toBe('paused')
    expect(paused.progress).toBe(50)

    const resumed = mgr.resumeDownload(packId)
    expect(resumed.status).toBe('downloading')
    expect(resumed.bytesDownloaded).toBe(9_200_000)

    // Tampered payload fails integrity gate cleanly without marking installed
    const tamperedBytes = new TextEncoder().encode('corrupted-isl-pack')
    const badResult = await mgr.verifyAndInstall(packId, tamperedBytes)
    expect(badResult.status).toBe('error')
    expect(badResult.errorMessage).toMatch(/SHA-256 mismatch/i)

    // Cancel clears download state cleanly
    const canceled = mgr.cancelDownload(packId)
    expect(canceled.status).toBe('not_installed')
    expect(canceled.progress).toBe(0)

    // Valid checksum payload installs cleanly and survives reload
    const validBytes = new TextEncoder().encode('valid-isl-pack-payload')
    const expectedHash = await computeSha256Hex(validBytes)
    mgr.beginDownload(packId)
    const installed = await mgr.verifyAndInstall(packId, validBytes, expectedHash)
    expect(installed.status).toBe('installed')
    expect(installed.progress).toBe(100)

    const persisted = new LanguageLibraryManager()
    expect(persisted.get(packId)?.status).toBe('installed')

    // Removal uninstalls cleanly and resets active fallback to ASL starter
    persisted.switchActiveLanguage('isl')
    const removed = persisted.removeLibrary(packId)
    expect(removed.status).toBe('not_installed')
    expect(persisted.getActiveLanguage()).toBe('asl')
  })
})
