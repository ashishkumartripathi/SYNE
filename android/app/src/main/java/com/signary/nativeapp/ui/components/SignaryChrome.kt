package com.signary.nativeapp.ui.components

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.School
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Videocam
import androidx.compose.material.icons.outlined.History
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.School
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.Videocam
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.signary.nativeapp.recognition.HandTopology
import com.signary.nativeapp.recognition.PendingConfirmation
import com.signary.nativeapp.recognition.StaticHandGlyphLibrary
import com.signary.nativeapp.recognition.TrackedHand
import com.signary.nativeapp.ui.theme.SignaryColors
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

enum class SignaryDestination(
    val route: String,
    val label: String,
    val selectedIcon: ImageVector,
    val unselectedIcon: ImageVector,
) {
    HOME("home", "Home", Icons.Filled.Home, Icons.Outlined.Home),
    RECOGNIZE("recognize", "Recognize", Icons.Filled.Videocam, Icons.Outlined.Videocam),
    PRACTICE("practice", "Learn", Icons.Filled.School, Icons.Outlined.School),
    HISTORY("history", "History", Icons.Filled.History, Icons.Outlined.History),
    SETTINGS("settings", "Settings", Icons.Filled.Settings, Icons.Outlined.Settings),
}

@Composable
fun SignaryBrandMark(size: Dp = 32.dp) {
    Canvas(modifier = Modifier.size(size)) {
        val s = this.size.minDimension
        drawRoundRect(
            color = SignaryColors.Ink,
            cornerRadius = CornerRadius(s * 0.28f, s * 0.28f),
        )
        // Palm block
        drawRoundRect(
            color = SignaryColors.Paper,
            topLeft = Offset(s * 0.30f, s * 0.45f),
            size = Size(s * 0.40f, s * 0.33f),
            cornerRadius = CornerRadius(s * 0.10f, s * 0.10f),
        )
        // Four upright fingers + thumb
        val fingerX = floatArrayOf(0.32f, 0.42f, 0.52f, 0.62f)
        val fingerTop = floatArrayOf(0.28f, 0.21f, 0.23f, 0.30f)
        for (i in fingerX.indices) {
            drawLine(
                color = SignaryColors.Paper,
                start = Offset(s * fingerX[i], s * 0.49f),
                end = Offset(s * fingerX[i], s * fingerTop[i]),
                strokeWidth = s * 0.068f,
                cap = StrokeCap.Round,
            )
        }
        drawLine(
            color = SignaryColors.Paper,
            start = Offset(s * 0.31f, s * 0.62f),
            end = Offset(s * 0.21f, s * 0.50f),
            strokeWidth = s * 0.068f,
            cap = StrokeCap.Round,
        )
        // Signal ember dot
        drawCircle(
            color = SignaryColors.Signal,
            radius = s * 0.075f,
            center = Offset(s * 0.72f, s * 0.23f),
        )
    }
}

@Composable
fun SignaryTopBar(
    title: String,
    statusLabel: String?,
    statusAccent: Color = SignaryColors.Success,
    trailingAction: @Composable () -> Unit = {},
) {
    Surface(
        color = SignaryColors.PaperCard,
        tonalElevation = 0.dp,
    ) {
        Column(modifier = Modifier.fillMaxWidth().statusBarsPadding()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.weight(1f),
                ) {
                    SignaryBrandMark(size = 30.dp)
                    Spacer(Modifier.width(10.dp))
                    Column {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                text = "Syne",
                                style = MaterialTheme.typography.titleMedium,
                                color = SignaryColors.Ink,
                            )
                            Text(
                                text = " · $title",
                                style = MaterialTheme.typography.bodyMedium,
                                color = SignaryColors.InkMuted,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                        if (!statusLabel.isNullOrBlank()) {
                            Spacer(Modifier.height(2.dp))
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Box(
                                    modifier = Modifier
                                        .size(7.dp)
                                        .clip(CircleShape)
                                        .background(statusAccent),
                                )
                                Spacer(Modifier.width(6.dp))
                                Text(
                                    text = statusLabel.uppercase(),
                                    style = MaterialTheme.typography.labelSmall,
                                    color = SignaryColors.InkMuted,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                        }
                    }
                }
                trailingAction()
            }
            HorizontalDivider(color = SignaryColors.Line, thickness = 1.dp)
        }
    }
}

@Composable
fun SignaryBottomNavBar(
    currentRoute: String?,
    onNavigate: (SignaryDestination) -> Unit,
) {
    Column {
        HorizontalDivider(color = SignaryColors.Line, thickness = 1.dp)
        NavigationBar(
            containerColor = SignaryColors.PaperCard,
            tonalElevation = 0.dp,
        ) {
            SignaryDestination.entries.forEach { dest ->
                val selected = currentRoute == dest.route
                NavigationBarItem(
                    selected = selected,
                    onClick = { onNavigate(dest) },
                    icon = {
                        Icon(
                            imageVector = if (selected) dest.selectedIcon else dest.unselectedIcon,
                            contentDescription = dest.label,
                        )
                    },
                    label = {
                        Text(
                            text = dest.label,
                            maxLines = 1,
                            style = MaterialTheme.typography.labelSmall.copy(
                                fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
                            ),
                        )
                    },
                    colors = NavigationBarItemDefaults.colors(
                        selectedIconColor = SignaryColors.Brand600,
                        selectedTextColor = SignaryColors.Brand600,
                        indicatorColor = SignaryColors.Brand100,
                        unselectedIconColor = SignaryColors.InkMuted,
                        unselectedTextColor = SignaryColors.InkMuted,
                    ),
                )
            }
        }
    }
}

@Composable
fun SignaryCard(
    modifier: Modifier = Modifier,
    containerColor: Color = SignaryColors.PaperCard,
    borderColor: Color = SignaryColors.Line,
    content: @Composable () -> Unit,
) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(18.dp),
        color = containerColor,
        border = BorderStroke(1.dp, borderColor),
        tonalElevation = 0.dp,
    ) {
        content()
    }
}

@Composable
fun StatusPill(
    text: String,
    textColor: Color,
    backgroundColor: Color,
    dotColor: Color = textColor,
    modifier: Modifier = Modifier,
) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(50),
        color = backgroundColor,
        border = BorderStroke(1.dp, dotColor.copy(alpha = 0.28f)),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                modifier = Modifier
                    .size(6.dp)
                    .clip(CircleShape)
                    .background(dotColor),
            )
            Spacer(Modifier.width(6.dp))
            Text(
                text = text,
                style = MaterialTheme.typography.labelSmall,
                color = textColor,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

@Composable
fun AssetGestureImage(
    assetPath: String,
    contentDescription: String,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    var bmp by remember(assetPath) { mutableStateOf<Bitmap?>(null) }
    LaunchedEffect(assetPath) {
        bmp = withContext(Dispatchers.IO) {
            runCatching {
                context.assets.open(assetPath).use { BitmapFactory.decodeStream(it) }
            }.getOrNull()
        }
    }
    if (bmp != null) {
        Image(
            bitmap = bmp!!.asImageBitmap(),
            contentDescription = contentDescription,
            modifier = modifier,
            contentScale = ContentScale.Crop,
        )
    } else {
        Box(
            modifier = modifier.background(SignaryColors.PaperDeep),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = "Loading reference…",
                style = MaterialTheme.typography.bodySmall,
            )
        }
    }
}

@Composable
fun HandLandmarkOverlay(
    trackedHands: List<TrackedHand>,
    mirrorX: Boolean,
    modifier: Modifier = Modifier,
) {
    Canvas(modifier = modifier.fillMaxSize()) {
        val w = size.width
        val h = size.height
        if (w <= 0f || h <= 0f) return@Canvas

        trackedHands.forEachIndexed { idx, hand ->
            val color = if (idx == 0) SignaryColors.Brand500 else SignaryColors.Success
            val jointFill = if (idx == 0) SignaryColors.SignalSoft else SignaryColors.SuccessSoft
            val pts = hand.landmarks
            if (pts.size < 21) return@forEachIndexed

            for ((startIdx, endIdx) in HandTopology.connections) {
                val p1 = pts[startIdx]
                val p2 = pts[endIdx]
                val x1 = (if (mirrorX) 1f - p1.x else p1.x) * w
                val y1 = p1.y * h
                val x2 = (if (mirrorX) 1f - p2.x else p2.x) * w
                val y2 = p2.y * h
                drawLine(
                    color = color.copy(alpha = 0.88f),
                    start = Offset(x1, y1),
                    end = Offset(x2, y2),
                    strokeWidth = 4.5f,
                    cap = StrokeCap.Round,
                )
            }
            for (pt in pts) {
                val cx = (if (mirrorX) 1f - pt.x else pt.x) * w
                val cy = pt.y * h
                drawCircle(color = color, radius = 6.5f, center = Offset(cx, cy))
                drawCircle(color = jointFill, radius = 3.2f, center = Offset(cx, cy))
            }
        }
    }
}

@Composable
fun HandGlyphCanvas(
    gestureId: String?,
    modifier: Modifier = Modifier,
    accent: Color = SignaryColors.Brand500,
    backgroundColor: Color = SignaryColors.PaperDeep,
) {
    val pose = StaticHandGlyphLibrary.poseFor(gestureId)
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(14.dp),
        color = backgroundColor,
        border = BorderStroke(1.dp, SignaryColors.Line),
    ) {
        Canvas(modifier = Modifier.fillMaxSize().padding(8.dp)) {
            val w = size.width
            val h = size.height
            if (w <= 0f || h <= 0f || pose.points.size < 21) return@Canvas

            val sx = w / 100f
            val sy = h / 100f
            val pts = pose.points

            // Palm webbing
            val palmIdx = listOf(0, 1, 5, 9, 13, 17, 0)
            for (i in 0 until palmIdx.lastIndex) {
                val p1 = pts[palmIdx[i]]
                val p2 = pts[palmIdx[i + 1]]
                drawLine(
                    color = SignaryColors.InkSoft.copy(alpha = 0.25f),
                    start = Offset(p1.x * sx, p1.y * sy),
                    end = Offset(p2.x * sx, p2.y * sy),
                    strokeWidth = 2.5f,
                    cap = StrokeCap.Round,
                )
            }

            // Finger chains
            for ((sIdx, eIdx) in HandTopology.connections) {
                val p1 = pts[sIdx]
                val p2 = pts[eIdx]
                val activeBone = sIdx in pose.activeTips || eIdx in pose.activeTips
                drawLine(
                    color = if (activeBone) accent else SignaryColors.InkSoft.copy(alpha = 0.72f),
                    start = Offset(p1.x * sx, p1.y * sy),
                    end = Offset(p2.x * sx, p2.y * sy),
                    strokeWidth = if (activeBone) 4.2f else 3.2f,
                    cap = StrokeCap.Round,
                )
            }

            if (pose.showOkPinchRing) {
                val thumbTip = pts[4]
                drawCircle(
                    color = accent,
                    radius = w * 0.085f,
                    center = Offset(thumbTip.x * sx, thumbTip.y * sy),
                    style = androidx.compose.ui.graphics.drawscope.Stroke(width = 3f),
                )
            }

            pts.forEachIndexed { idx, pt ->
                val isTip = idx in pose.activeTips
                val r = if (isTip) 5.5f else 3.2f
                val fill = if (isTip) accent else SignaryColors.Ink
                drawCircle(color = fill, radius = r, center = Offset(pt.x * sx, pt.y * sy))
            }
        }
    }
}

@Composable
fun SpeechWaveform(
    speaking: Boolean,
    modifier: Modifier = Modifier,
    accent: Color = SignaryColors.Brand500,
) {
    val transition = rememberInfiniteTransition(label = "speech_wave")
    val phase = transition.animateFloat(
        initialValue = 0f,
        targetValue = 6.28318f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 900, easing = LinearEasing),
            repeatMode = RepeatMode.Restart,
        ),
        label = "wave_phase",
    )
    Canvas(modifier = modifier.height(22.dp)) {
        val bars = 12
        val barWidth = (size.width / (bars * 1.8f)).coerceAtLeast(3f)
        val gap = (size.width - bars * barWidth) / (bars - 1).coerceAtLeast(1)
        val midY = size.height / 2f
        for (i in 0 until bars) {
            val amp = if (speaking) {
                val s = kotlin.math.sin(phase.value + i * 0.75f)
                (0.28f + 0.72f * kotlin.math.abs(s))
            } else {
                0.22f
            }
            val barH = size.height * amp
            val x = i * (barWidth + gap) + barWidth / 2f
            drawLine(
                color = if (speaking) accent else SignaryColors.InkFaint,
                start = Offset(x, midY - barH / 2f),
                end = Offset(x, midY + barH / 2f),
                strokeWidth = barWidth,
                cap = StrokeCap.Round,
            )
        }
    }
}

@Composable
fun ConfirmationGateCard(
    pending: PendingConfirmation,
    speechEnabled: Boolean,
    onConfirmAndSpeak: () -> Unit,
    onReject: () -> Unit,
    onRetry: () -> Unit,
) {
    SignaryCard(
        modifier = Modifier.fillMaxWidth(),
        containerColor = SignaryColors.Brand50,
        borderColor = SignaryColors.Brand500,
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = "CONFIRMATION REQUIRED",
                    style = MaterialTheme.typography.labelMedium,
                    color = SignaryColors.Brand700,
                )
                StatusPill(
                    text = "${pending.enginePath.wireName} · ${(pending.confidence * 100).toInt()}%",
                    textColor = SignaryColors.Brand700,
                    backgroundColor = SignaryColors.Brand100,
                )
            }
            Spacer(Modifier.height(8.dp))
            Text(
                text = pending.titleLabel,
                style = MaterialTheme.typography.headlineMedium,
                color = SignaryColors.Ink,
            )
            Text(
                text = if (pending.isSpaceControl) {
                    "${pending.meaning} — adds a space to your transcript"
                } else {
                    "${pending.meaning} (token: \"${pending.textToken}\")"
                },
                style = MaterialTheme.typography.bodyMedium,
                color = SignaryColors.InkSoft,
            )
            Spacer(Modifier.height(6.dp))
            Text(
                text = "Speech stays silent until you confirm. Margin: +${(pending.margin * 100).toInt()} pts.",
                style = MaterialTheme.typography.bodySmall,
                color = SignaryColors.InkMuted,
            )
            Spacer(Modifier.height(14.dp))
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Button(
                    onClick = onConfirmAndSpeak,
                    modifier = Modifier
                        .weight(1.4f)
                        .defaultMinSize(minHeight = 48.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = SignaryColors.Brand500,
                        contentColor = Color.White,
                    ),
                    shape = RoundedCornerShape(50),
                ) {
                    Text(if (speechEnabled) "Confirm & Speak" else "Confirm", color = Color.White)
                }
                OutlinedButton(
                    onClick = onReject,
                    modifier = Modifier
                        .weight(0.8f)
                        .defaultMinSize(minHeight = 48.dp),
                    shape = RoundedCornerShape(50),
                    border = BorderStroke(1.dp, SignaryColors.LineStrong),
                ) {
                    Text("Reject", color = SignaryColors.Danger)
                }
                OutlinedButton(
                    onClick = onRetry,
                    modifier = Modifier
                        .weight(0.8f)
                        .defaultMinSize(minHeight = 48.dp),
                    shape = RoundedCornerShape(50),
                    border = BorderStroke(1.dp, SignaryColors.LineStrong),
                ) {
                    Text("Retry", color = SignaryColors.InkSoft)
                }
            }
        }
    }
}
