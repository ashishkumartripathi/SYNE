package com.signary.nativeapp.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.DeleteSweep
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.signary.nativeapp.data.RecognitionHistoryRecord
import com.signary.nativeapp.recognition.ConfirmationStatus
import com.signary.nativeapp.ui.components.SignaryCard
import com.signary.nativeapp.ui.components.StatusPill
import com.signary.nativeapp.ui.theme.SignaryColors
import java.text.DateFormat
import java.util.Date

@Composable
fun HistoryScreen(
    records: List<RecognitionHistoryRecord>,
    onDeleteRecord: (Long) -> Unit,
    onClearAll: () -> Unit,
) {
    var confirmClear by remember { mutableStateOf(false) }
    val dateFormatter = remember { DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT) }

    if (confirmClear) {
        AlertDialog(
            onDismissRequest = { confirmClear = false },
            title = { Text("Clear local history?") },
            text = { Text("This permanently deletes all ${records.size} stored recognition events from this device.") },
            confirmButton = {
                TextButton(onClick = {
                    confirmClear = false
                    onClearAll()
                }) {
                    Text("Clear all", color = SignaryColors.Danger)
                }
            },
            dismissButton = {
                TextButton(onClick = { confirmClear = false }) {
                    Text("Cancel")
                }
            },
        )
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SignaryCard(containerColor = SignaryColors.PaperDeep.copy(alpha = 0.65f)) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(14.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "LOCAL SQLITE LOG (${records.size})",
                            style = MaterialTheme.typography.labelMedium,
                            color = SignaryColors.Brand600,
                        )
                        Spacer(Modifier.height(4.dp))
                        Text(
                            text = "Only gesture labels, timestamps, and confirmation status are saved on-device. No camera frames or video are stored.",
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                    if (records.isNotEmpty()) {
                        Spacer(Modifier.width(8.dp))
                        OutlinedButton(
                            onClick = { confirmClear = true },
                            modifier = Modifier.defaultMinSize(minHeight = 44.dp),
                        ) {
                            Icon(Icons.Outlined.DeleteSweep, contentDescription = null, tint = SignaryColors.Danger)
                            Spacer(Modifier.width(4.dp))
                            Text("Clear", color = SignaryColors.Danger)
                        }
                    }
                }
            }
        }

        if (records.isEmpty()) {
            item {
                SignaryCard {
                    Column(modifier = Modifier.padding(20.dp)) {
                        Text("No recognition history yet", style = MaterialTheme.typography.titleMedium)
                        Spacer(Modifier.height(4.dp))
                        Text(
                            text = "Confirmed and rejected predictions from Recognize and Practice appear here locally and persist across app restarts.",
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                }
            }
        } else {
            items(records, key = { it.id }) { item ->
                SignaryCard {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(14.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                Text(
                                    text = "${item.gestureLabel} (${item.gestureId})",
                                    style = MaterialTheme.typography.titleMedium,
                                )
                                StatusPill(
                                    text = item.engineMode,
                                    textColor = SignaryColors.InkSoft,
                                    backgroundColor = SignaryColors.PaperDeep,
                                )
                                if (item.practiceMode) {
                                    StatusPill(
                                        text = "PRACTICE",
                                        textColor = SignaryColors.Brand700,
                                        backgroundColor = SignaryColors.Brand50,
                                    )
                                }
                            }
                            Spacer(Modifier.height(4.dp))
                            Text(
                                text = "${dateFormatter.format(Date(item.createdAtMs))} · Score ${(item.confidence * 100).toInt()}% (+${(item.margin * 100).toInt()})",
                                style = MaterialTheme.typography.bodySmall,
                            )
                            Spacer(Modifier.height(6.dp))
                            val confirmed = item.confirmationStatus == ConfirmationStatus.CONFIRMED
                            StatusPill(
                                text = when {
                                    confirmed && item.spoken -> "CONFIRMED · SPOKEN"
                                    confirmed -> "CONFIRMED · SILENT"
                                    else -> "REJECTED BY USER"
                                },
                                textColor = if (confirmed) SignaryColors.Success else SignaryColors.Danger,
                                backgroundColor = if (confirmed) SignaryColors.SuccessSoft else SignaryColors.DangerSoft,
                            )
                        }
                        IconButton(
                            onClick = { onDeleteRecord(item.id) },
                            modifier = Modifier.defaultMinSize(minWidth = 48.dp, minHeight = 48.dp),
                        ) {
                            Icon(
                                imageVector = Icons.Outlined.Delete,
                                contentDescription = "Delete record",
                                tint = SignaryColors.InkMuted,
                            )
                        }
                    }
                }
            }
        }
    }
}
