package com.signary.nativeapp.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.signary.nativeapp.recognition.ContractStatus
import com.signary.nativeapp.recognition.CoreGestureSpec
import com.signary.nativeapp.recognition.CoreLandmarkVocabulary
import com.signary.nativeapp.recognition.LearningDeckBuilder
import com.signary.nativeapp.recognition.MvpFourVocabulary
import com.signary.nativeapp.recognition.MvpGestureId
import com.signary.nativeapp.recognition.MvpGestureSpec
import com.signary.nativeapp.recognition.ReferenceVocabulary19
import com.signary.nativeapp.recognition.Target19Status
import com.signary.nativeapp.ui.PracticeSampleCheckResult
import com.signary.nativeapp.ui.components.AssetGestureImage
import com.signary.nativeapp.ui.components.HandGlyphCanvas
import com.signary.nativeapp.ui.components.SignaryCard
import com.signary.nativeapp.ui.components.StatusPill
import com.signary.nativeapp.ui.theme.SignaryColors

@Composable
fun PracticeScreen(
    sampleChecks: Map<MvpGestureId, PracticeSampleCheckResult>,
    initialFocusId: String? = null,
    onPractiseLiveCore: (CoreGestureSpec) -> Unit,
    onPractiseLiveMvp: (MvpGestureSpec) -> Unit,
    onRunReferenceCheck: (MvpGestureSpec) -> Unit,
) {
    var selectedTab by remember(initialFocusId) {
        mutableIntStateOf(
            if (initialFocusId != null && initialFocusId.startsWith("G0")) 2 else 0
        )
    }

    Column(modifier = Modifier.fillMaxSize()) {
        TabRow(
            selectedTabIndex = selectedTab,
            containerColor = SignaryColors.PaperCard,
            contentColor = SignaryColors.Brand600,
        ) {
            listOf("Flashcards (12)", "Quiz (12)", "Reference").forEachIndexed { idx, title ->
                Tab(
                    selected = selectedTab == idx,
                    onClick = { selectedTab = idx },
                    text = { Text(title, maxLines = 1) },
                )
            }
        }

        when (selectedTab) {
            0 -> FlashcardsTab(
                initialId = initialFocusId,
                onPractiseLive = onPractiseLiveCore,
            )
            1 -> QuizTab()
            else -> ReferenceIndexTab(
                sampleChecks = sampleChecks,
                onPractiseLiveCore = onPractiseLiveCore,
                onPractiseLiveMvp = onPractiseLiveMvp,
                onRunReferenceCheck = onRunReferenceCheck,
            )
        }
    }
}

@Composable
private fun FlashcardsTab(
    initialId: String?,
    onPractiseLive: (CoreGestureSpec) -> Unit,
) {
    var deck by remember { mutableStateOf(CoreLandmarkVocabulary.specs) }
    var cardIndex by remember(initialId) {
        val found = deck.indexOfFirst { it.id == initialId }
        mutableIntStateOf(if (found >= 0) found else 0)
    }
    var flipped by remember { mutableStateOf(false) }

    val card = deck[cardIndex.coerceIn(0, deck.lastIndex)]

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = "CARD ${cardIndex + 1} OF ${deck.size}",
                    style = MaterialTheme.typography.labelMedium,
                    color = SignaryColors.Brand600,
                )
                OutlinedButton(
                    onClick = {
                        deck = CoreLandmarkVocabulary.specs.shuffled()
                        cardIndex = 0
                        flipped = false
                    },
                    shape = RoundedCornerShape(50),
                ) {
                    Text("Shuffle Deck")
                }
            }
        }

        item {
            SignaryCard(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { flipped = !flipped },
                borderColor = if (flipped) SignaryColors.Brand500 else SignaryColors.LineStrong,
            ) {
                Column(
                    modifier = Modifier.padding(20.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    StatusPill(
                        text = if (flipped) "MEANING & DETAILS" else "HAND SHAPE PROMPT (TAP TO FLIP)",
                        textColor = SignaryColors.Brand700,
                        backgroundColor = SignaryColors.Brand50,
                    )
                    Spacer(Modifier.height(16.dp))
                    HandGlyphCanvas(
                        gestureId = card.id,
                        modifier = Modifier.size(164.dp),
                    )
                    Spacer(Modifier.height(14.dp))
                    if (!flipped) {
                        Text(
                            text = card.label,
                            style = MaterialTheme.typography.headlineMedium,
                            color = SignaryColors.Ink,
                        )
                        Spacer(Modifier.height(4.dp))
                        Text(
                            text = "Tap card to reveal sign meaning & geometry cues",
                            style = MaterialTheme.typography.bodySmall,
                        )
                    } else {
                        Text(
                            text = card.display,
                            style = MaterialTheme.typography.displaySmall,
                            color = SignaryColors.Brand600,
                        )
                        Text(
                            text = "${card.label} (${card.id})",
                            style = MaterialTheme.typography.titleMedium,
                        )
                        Spacer(Modifier.height(10.dp))
                        Text(
                            text = card.handConfiguration,
                            style = MaterialTheme.typography.bodyMedium,
                        )
                        Spacer(Modifier.height(8.dp))
                        Text(
                            text = card.limitations,
                            style = MaterialTheme.typography.bodySmall,
                            color = SignaryColors.InkMuted,
                        )
                        if (!card.semanticOverlapNote.isNullOrBlank()) {
                            Spacer(Modifier.height(6.dp))
                            Text(
                                text = card.semanticOverlapNote,
                                style = MaterialTheme.typography.labelSmall,
                                color = SignaryColors.Warn,
                            )
                        }
                    }
                }
            }
        }

        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                OutlinedButton(
                    onClick = {
                        cardIndex = (cardIndex - 1 + deck.size) % deck.size
                        flipped = false
                    },
                    modifier = Modifier.weight(1f).defaultMinSize(minHeight = 48.dp),
                    shape = RoundedCornerShape(50),
                ) {
                    Text("Previous")
                }
                OutlinedButton(
                    onClick = { flipped = !flipped },
                    modifier = Modifier.weight(1f).defaultMinSize(minHeight = 48.dp),
                    shape = RoundedCornerShape(50),
                ) {
                    Text(if (flipped) "Show Pose" else "Reveal")
                }
                Button(
                    onClick = {
                        cardIndex = (cardIndex + 1) % deck.size
                        flipped = false
                    },
                    modifier = Modifier.weight(1f).defaultMinSize(minHeight = 48.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = SignaryColors.Brand500),
                    shape = RoundedCornerShape(50),
                ) {
                    Text("Next", color = Color.White)
                }
            }
        }

        item {
            Button(
                onClick = { onPractiseLive(card) },
                modifier = Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp),
                colors = ButtonDefaults.buttonColors(containerColor = SignaryColors.Ink),
                shape = RoundedCornerShape(50),
            ) {
                Text("Try ${card.display} in Camera Studio", color = Color.White)
            }
        }
    }
}

@Composable
private fun QuizTab() {
    var questions by remember { mutableStateOf(LearningDeckBuilder.buildQuizQuestions()) }
    var qIndex by remember { mutableIntStateOf(0) }
    var selectedChoiceId by remember { mutableStateOf<String?>(null) }
    var score by remember { mutableIntStateOf(0) }
    var completed by remember { mutableStateOf(false) }

    val currentQ = questions[qIndex]

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (completed) {
            item {
                SignaryCard {
                    Column(
                        modifier = Modifier.padding(20.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        StatusPill(
                            text = "QUIZ COMPLETE",
                            textColor = SignaryColors.Success,
                            backgroundColor = SignaryColors.SuccessSoft,
                        )
                        Spacer(Modifier.height(12.dp))
                        Text(
                            text = "$score / ${questions.size} Correct",
                            style = MaterialTheme.typography.displaySmall,
                        )
                        Spacer(Modifier.height(8.dp))
                        Text(
                            text = "You reviewed all 12 core static handshape meanings offline.",
                            style = MaterialTheme.typography.bodyMedium,
                        )
                        Spacer(Modifier.height(16.dp))
                        Button(
                            onClick = {
                                questions = LearningDeckBuilder.buildQuizQuestions()
                                qIndex = 0
                                selectedChoiceId = null
                                score = 0
                                completed = false
                            },
                            colors = ButtonDefaults.buttonColors(containerColor = SignaryColors.Brand500),
                            shape = RoundedCornerShape(50),
                        ) {
                            Text("Retry New Quiz", color = Color.White)
                        }
                    }
                }
            }
        } else {
            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        text = "QUESTION ${qIndex + 1} / ${questions.size}",
                        style = MaterialTheme.typography.labelMedium,
                        color = SignaryColors.Brand600,
                    )
                    StatusPill(
                        text = "SCORE: $score",
                        textColor = SignaryColors.InkSoft,
                        backgroundColor = SignaryColors.PaperDeep,
                    )
                }
            }

            item {
                SignaryCard {
                    Column(
                        modifier = Modifier.padding(18.dp).fillMaxWidth(),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Text(
                            text = "Which sign does this 21-point hand pose represent?",
                            style = MaterialTheme.typography.titleMedium,
                        )
                        Spacer(Modifier.height(12.dp))
                        HandGlyphCanvas(
                            gestureId = currentQ.target.id,
                            modifier = Modifier.size(150.dp),
                        )
                    }
                }
            }

            items(currentQ.choices, key = { it.id }) { choice ->
                val answered = selectedChoiceId != null
                val isSelected = selectedChoiceId == choice.id
                val isCorrectChoice = choice.id == currentQ.target.id
                val bg = when {
                    !answered -> SignaryColors.PaperCard
                    isCorrectChoice -> SignaryColors.SuccessSoft
                    isSelected -> SignaryColors.DangerSoft
                    else -> SignaryColors.PaperCard
                }
                val border = when {
                    !answered -> SignaryColors.LineStrong
                    isCorrectChoice -> SignaryColors.Success
                    isSelected -> SignaryColors.Danger
                    else -> SignaryColors.Line
                }
                val prefix = when {
                    !answered -> ""
                    isCorrectChoice -> "✓ "
                    isSelected -> "✗ "
                    else -> ""
                }
                SignaryCard(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable(enabled = !answered) {
                            selectedChoiceId = choice.id
                            if (choice.id == currentQ.target.id) score++
                        },
                    containerColor = bg,
                    borderColor = border,
                ) {
                    Row(
                        modifier = Modifier.padding(14.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "$prefix${choice.display} — ${choice.label}",
                                style = MaterialTheme.typography.titleMedium,
                            )
                            if (answered && isCorrectChoice) {
                                Text(choice.handConfiguration, style = MaterialTheme.typography.bodySmall)
                            }
                        }
                    }
                }
            }

            if (selectedChoiceId != null) {
                item {
                    Button(
                        onClick = {
                            if (qIndex + 1 >= questions.size) {
                                completed = true
                            } else {
                                qIndex++
                                selectedChoiceId = null
                            }
                        },
                        modifier = Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = SignaryColors.Brand500),
                        shape = RoundedCornerShape(50),
                    ) {
                        Text(if (qIndex + 1 >= questions.size) "Finish Quiz" else "Next Question", color = Color.White)
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ReferenceIndexTab(
    sampleChecks: Map<MvpGestureId, PracticeSampleCheckResult>,
    onPractiseLiveCore: (CoreGestureSpec) -> Unit,
    onPractiseLiveMvp: (MvpGestureSpec) -> Unit,
    onRunReferenceCheck: (MvpGestureSpec) -> Unit,
) {
    var indexExpanded by remember { mutableStateOf(true) }
    var statusFilter by remember { mutableStateOf<Target19Status?>(null) }

    val filtered19 = remember(statusFilter) {
        if (statusFilter == null) ReferenceVocabulary19.targets else ReferenceVocabulary19.targets.filter { it.status == statusFilter }
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth().clickable { indexExpanded = !indexExpanded },
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f).padding(end = 12.dp)) {
                            Text(
                                text = "GESTURE REFERENCE INDEX (19 TARGETS + 12 ACTIVE)",
                                style = MaterialTheme.typography.labelMedium,
                                color = SignaryColors.Brand600,
                            )
                            Text(
                                text = "Transparent capability classification without false ASL claims",
                                style = MaterialTheme.typography.bodySmall,
                            )
                        }
                        Text(
                            text = if (indexExpanded) "Collapse" else "Expand",
                            style = MaterialTheme.typography.labelMedium,
                            color = SignaryColors.Brand600,
                        )
                    }

                    if (indexExpanded) {
                        Spacer(Modifier.height(10.dp))
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            FilterChip(
                                selected = statusFilter == null,
                                onClick = { statusFilter = null },
                                label = { Text("All (${ReferenceVocabulary19.targets.size})") },
                            )
                            Target19Status.entries.forEach { st ->
                                val count = ReferenceVocabulary19.targets.count { it.status == st }
                                FilterChip(
                                    selected = statusFilter == st,
                                    onClick = { statusFilter = st },
                                    label = { Text("${st.badgeLabel} ($count)") },
                                    colors = FilterChipDefaults.filterChipColors(
                                        selectedContainerColor = SignaryColors.Brand100,
                                        selectedLabelColor = SignaryColors.Brand700,
                                    ),
                                )
                            }
                        }
                        Spacer(Modifier.height(8.dp))
                        filtered19.forEachIndexed { idx, target ->
                            if (idx > 0) HorizontalDivider(modifier = Modifier.padding(vertical = 8.dp), color = SignaryColors.Line)
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(10.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                if (target.shippedAliasId != null) {
                                    HandGlyphCanvas(
                                        gestureId = target.shippedAliasId,
                                        modifier = Modifier.size(46.dp),
                                    )
                                }
                                Column(modifier = Modifier.weight(1f)) {
                                    Text(target.targetLabel, style = MaterialTheme.typography.titleMedium)
                                    Text(
                                        text = "${target.status.badgeLabel}${if (target.shippedAliasId != null) " · alias: ${target.shippedAliasId}" else ""}",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = SignaryColors.Brand700,
                                    )
                                    Text(target.notes, style = MaterialTheme.typography.bodySmall)
                                }
                            }
                        }
                    }
                }
            }
        }

        item {
            Text(
                text = "12 ACTIVE SINGLE-HAND STATIC SIGNS",
                style = MaterialTheme.typography.labelMedium,
                color = SignaryColors.Brand600,
            )
        }

        items(CoreLandmarkVocabulary.specs, key = { it.id }) { spec ->
            SignaryCard {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(12.dp),
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    HandGlyphCanvas(gestureId = spec.id, modifier = Modifier.size(64.dp))
                    Column(modifier = Modifier.weight(1f)) {
                        Text("${spec.display} · ${spec.label}", style = MaterialTheme.typography.titleMedium)
                        Text(spec.handConfiguration, style = MaterialTheme.typography.bodySmall)
                    }
                    OutlinedButton(
                        onClick = { onPractiseLiveCore(spec) },
                        shape = RoundedCornerShape(50),
                    ) {
                        Text("Try Live")
                    }
                }
            }
        }

        item {
            Text(
                text = "TWO-HAND MVP PROTOTYPE REFERENCE (G01–G04)",
                style = MaterialTheme.typography.labelMedium,
                color = SignaryColors.Brand600,
            )
        }

        items(MvpFourVocabulary.specs, key = { it.id.code }) { spec ->
            val check = sampleChecks[spec.id]
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        AssetGestureImage(
                            assetPath = spec.referenceAssetPath,
                            contentDescription = "${spec.label} reference hand pose",
                            modifier = Modifier
                                .width(104.dp)
                                .height(104.dp)
                                .clip(RoundedCornerShape(12.dp)),
                        )
                        Column(modifier = Modifier.weight(1f)) {
                            StatusPill(
                                text = "${spec.id.code} · ${if (spec.temporalRequired) "TEMPORAL SEQUENCE" else "TWO-HAND POSE"}",
                                textColor = SignaryColors.Brand700,
                                backgroundColor = SignaryColors.Brand50,
                            )
                            Spacer(Modifier.height(6.dp))
                            Text(spec.label, style = MaterialTheme.typography.headlineSmall)
                            Text(spec.meaning, style = MaterialTheme.typography.bodyMedium, color = SignaryColors.InkSoft)
                        }
                    }

                    Spacer(Modifier.height(10.dp))
                    Text(spec.handConfiguration, style = MaterialTheme.typography.bodySmall, color = SignaryColors.InkSoft)
                    Spacer(Modifier.height(4.dp))
                    Text(spec.limitations, style = MaterialTheme.typography.bodySmall, color = SignaryColors.InkMuted)

                    if (check != null) {
                        Spacer(Modifier.height(10.dp))
                        val res = check.result
                        val bg = when {
                            check.running -> SignaryColors.PaperDeep
                            check.error != null -> SignaryColors.DangerSoft
                            res?.contractStatus == ContractStatus.RECOGNIZED -> SignaryColors.SuccessSoft
                            else -> SignaryColors.WarnSoft
                        }
                        val fg = when {
                            check.running -> SignaryColors.InkSoft
                            check.error != null -> SignaryColors.Danger
                            res?.contractStatus == ContractStatus.RECOGNIZED -> SignaryColors.Success
                            else -> SignaryColors.Warn
                        }
                        SignaryCard(containerColor = bg, borderColor = fg.copy(alpha = 0.35f)) {
                            Text(
                                text = when {
                                    check.running -> "Running MediaPipe + ${spec.id.code} rules on device…"
                                    check.error != null -> "Check failed: ${check.error}"
                                    res != null && res.contractStatus == ContractStatus.RECOGNIZED ->
                                        "Verified on-device: ${res.displayLabel} (${(res.confidence * 100).toInt()}%, ${res.inferenceTimeMs} ms)"
                                    res != null ->
                                        "Rejected static frame honestly (${res.rejectionReason}, ${res.inferenceTimeMs} ms)"
                                    else -> ""
                                },
                                style = MaterialTheme.typography.bodySmall,
                                color = fg,
                                modifier = Modifier.padding(12.dp),
                            )
                        }
                    }

                    Spacer(Modifier.height(14.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Button(
                            onClick = { onPractiseLiveMvp(spec) },
                            modifier = Modifier.weight(1.2f).defaultMinSize(minHeight = 48.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = SignaryColors.Brand500),
                            shape = RoundedCornerShape(50),
                        ) {
                            Text("Practise Live", color = Color.White)
                        }
                        OutlinedButton(
                            onClick = { onRunReferenceCheck(spec) },
                            enabled = check?.running != true,
                            modifier = Modifier.weight(1f).defaultMinSize(minHeight = 48.dp),
                            shape = RoundedCornerShape(50),
                        ) {
                            Text("Test Photo")
                        }
                    }
                }
            }
        }
    }
}
