package com.signary.nativeapp.data

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import com.signary.nativeapp.recognition.ActiveEnginePath
import com.signary.nativeapp.recognition.ConfirmationStatus
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext

data class RecognitionHistoryRecord(
    val id: Long,
    val gestureId: String,
    val gestureLabel: String,
    val spokenPhrase: String,
    val engineMode: String,
    val confidence: Float,
    val margin: Float,
    val confirmationStatus: ConfirmationStatus,
    val spoken: Boolean,
    val practiceMode: Boolean,
    val createdAtMs: Long,
)

private class HistoryDatabaseHelper(context: Context, dbName: String) :
    SQLiteOpenHelper(context.applicationContext, dbName, null, 2) {

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE history_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                gesture_id TEXT NOT NULL,
                gesture_label TEXT NOT NULL,
                spoken_phrase TEXT NOT NULL,
                engine_mode TEXT NOT NULL DEFAULT 'landmark_core',
                confidence REAL NOT NULL,
                margin REAL NOT NULL,
                confirmation_status TEXT NOT NULL,
                spoken INTEGER NOT NULL,
                practice_mode INTEGER NOT NULL,
                created_at_ms INTEGER NOT NULL
            )
            """.trimIndent()
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        if (oldVersion < 2) {
            db.execSQL("ALTER TABLE history_records ADD COLUMN engine_mode TEXT NOT NULL DEFAULT 'landmark_mvp4'")
        }
    }
}

/**
 * Local SQLite store for confirmed/rejected recognition events across both
 * single-hand (landmark_core) and two-hand (landmark_mvp4) paths.
 * Stores metadata only — never saves camera frames or raw video.
 */
class HistoryRepository(
    context: Context,
    dbName: String = "signary_history.db",
) {
    private val helper = HistoryDatabaseHelper(context, dbName)
    private val _records = MutableStateFlow<List<RecognitionHistoryRecord>>(loadAllSync())
    val records: StateFlow<List<RecognitionHistoryRecord>> = _records.asStateFlow()

    private fun loadAllSync(): List<RecognitionHistoryRecord> {
        val db = helper.writableDatabase
        val out = mutableListOf<RecognitionHistoryRecord>()
        db.query(
            "history_records",
            null,
            null,
            null,
            null,
            null,
            "created_at_ms DESC, id DESC",
        ).use { cursor ->
            val idxId = cursor.getColumnIndexOrThrow("id")
            val idxGid = cursor.getColumnIndexOrThrow("gesture_id")
            val idxLbl = cursor.getColumnIndexOrThrow("gesture_label")
            val idxPhrase = cursor.getColumnIndexOrThrow("spoken_phrase")
            val idxEngine = cursor.getColumnIndexOrThrow("engine_mode")
            val idxConf = cursor.getColumnIndexOrThrow("confidence")
            val idxMargin = cursor.getColumnIndexOrThrow("margin")
            val idxStatus = cursor.getColumnIndexOrThrow("confirmation_status")
            val idxSpoken = cursor.getColumnIndexOrThrow("spoken")
            val idxPractice = cursor.getColumnIndexOrThrow("practice_mode")
            val idxCreated = cursor.getColumnIndexOrThrow("created_at_ms")

            while (cursor.moveToNext()) {
                val statusStr = cursor.getString(idxStatus)
                val status = if (statusStr == ConfirmationStatus.REJECTED.dbValue) {
                    ConfirmationStatus.REJECTED
                } else {
                    ConfirmationStatus.CONFIRMED
                }
                out.add(
                    RecognitionHistoryRecord(
                        id = cursor.getLong(idxId),
                        gestureId = cursor.getString(idxGid),
                        gestureLabel = cursor.getString(idxLbl),
                        spokenPhrase = cursor.getString(idxPhrase),
                        engineMode = cursor.getString(idxEngine),
                        confidence = cursor.getFloat(idxConf),
                        margin = cursor.getFloat(idxMargin),
                        confirmationStatus = status,
                        spoken = cursor.getInt(idxSpoken) == 1,
                        practiceMode = cursor.getInt(idxPractice) == 1,
                        createdAtMs = cursor.getLong(idxCreated),
                    )
                )
            }
        }
        return out
    }

    suspend fun insert(
        gestureId: String,
        gestureLabel: String,
        spokenPhrase: String,
        engineMode: ActiveEnginePath,
        confidence: Float,
        margin: Float,
        confirmationStatus: ConfirmationStatus,
        spoken: Boolean,
        practiceMode: Boolean = false,
        createdAtMs: Long = System.currentTimeMillis(),
    ): RecognitionHistoryRecord = withContext(Dispatchers.IO) {
        val db = helper.writableDatabase
        val values = ContentValues().apply {
            put("gesture_id", gestureId)
            put("gesture_label", gestureLabel)
            put("spoken_phrase", spokenPhrase)
            put("engine_mode", engineMode.wireName)
            put("confidence", confidence)
            put("margin", margin)
            put("confirmation_status", confirmationStatus.dbValue)
            put("spoken", if (spoken) 1 else 0)
            put("practice_mode", if (practiceMode) 1 else 0)
            put("created_at_ms", createdAtMs)
        }
        val rowId = db.insertOrThrow("history_records", null, values)
        val refreshed = loadAllSync()
        _records.value = refreshed
        refreshed.firstOrNull { it.id == rowId } ?: RecognitionHistoryRecord(
            id = rowId,
            gestureId = gestureId,
            gestureLabel = gestureLabel,
            spokenPhrase = spokenPhrase,
            engineMode = engineMode.wireName,
            confidence = confidence,
            margin = margin,
            confirmationStatus = confirmationStatus,
            spoken = spoken,
            practiceMode = practiceMode,
            createdAtMs = createdAtMs,
        )
    }

    suspend fun deleteById(id: Long) = withContext(Dispatchers.IO) {
        helper.writableDatabase.delete("history_records", "id = ?", arrayOf(id.toString()))
        _records.value = loadAllSync()
    }

    suspend fun clearAll() = withContext(Dispatchers.IO) {
        helper.writableDatabase.delete("history_records", null, null)
        _records.value = emptyList()
    }

    fun close() {
        helper.close()
    }
}
