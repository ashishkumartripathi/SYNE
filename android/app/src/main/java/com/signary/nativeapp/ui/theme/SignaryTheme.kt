package com.signary.nativeapp.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

object SignaryColors {
    val Paper = Color(0xFFFAF7F2)
    val PaperDeep = Color(0xFFF0EAE0)
    val PaperCard = Color(0xFFFFFEFA)

    val Ink = Color(0xFF121110)
    val InkSoft = Color(0xFF302D2A)
    val InkMuted = Color(0xFF6E6860)
    val InkFaint = Color(0xFFA19B92)

    val Line = Color(0xFFE6DFD5)
    val LineStrong = Color(0xFFCEC5B9)

    val Brand50 = Color(0xFFFDF3EC)
    val Brand100 = Color(0xFFFADFD0)
    val Brand200 = Color(0xFFF4BC9E)
    val Brand300 = Color(0xFFEB8F62)
    val Brand400 = Color(0xFFE5632F)
    val Brand500 = Color(0xFFCC3F16)
    val Brand600 = Color(0xFFAA2E11)
    val Brand700 = Color(0xFF8A220D)

    val Signal = Color(0xFFFF5A1F)
    val SignalSoft = Color(0xFFFFF1EA)

    val Success = Color(0xFF157A54)
    val SuccessSoft = Color(0xFFE8F6EE)

    val Warn = Color(0xFFB85D0E)
    val WarnSoft = Color(0xFFFEF2E4)

    val Danger = Color(0xFFC83232)
    val DangerSoft = Color(0xFFFDECEC)
}

private val SignaryLightScheme = lightColorScheme(
    primary = SignaryColors.Brand500,
    onPrimary = Color.White,
    primaryContainer = SignaryColors.Brand100,
    onPrimaryContainer = SignaryColors.Brand700,
    secondary = SignaryColors.InkSoft,
    onSecondary = Color.White,
    secondaryContainer = SignaryColors.PaperDeep,
    onSecondaryContainer = SignaryColors.Ink,
    tertiary = SignaryColors.Success,
    onTertiary = Color.White,
    tertiaryContainer = SignaryColors.SuccessSoft,
    onTertiaryContainer = SignaryColors.Success,
    background = SignaryColors.Paper,
    onBackground = SignaryColors.Ink,
    surface = SignaryColors.PaperCard,
    onSurface = SignaryColors.Ink,
    surfaceVariant = SignaryColors.PaperDeep,
    onSurfaceVariant = SignaryColors.InkMuted,
    outline = SignaryColors.LineStrong,
    outlineVariant = SignaryColors.Line,
    error = SignaryColors.Danger,
    onError = Color.White,
    errorContainer = SignaryColors.DangerSoft,
    onErrorContainer = SignaryColors.Danger,
)

private val SignaryTypography = Typography(
    displaySmall = TextStyle(
        fontFamily = FontFamily.Serif,
        fontWeight = FontWeight.Normal,
        fontSize = 32.sp,
        lineHeight = 36.sp,
        letterSpacing = (-0.5).sp,
        color = SignaryColors.Ink,
    ),
    headlineMedium = TextStyle(
        fontFamily = FontFamily.Serif,
        fontWeight = FontWeight.Normal,
        fontSize = 26.sp,
        lineHeight = 31.sp,
        letterSpacing = (-0.3).sp,
        color = SignaryColors.Ink,
    ),
    headlineSmall = TextStyle(
        fontFamily = FontFamily.Serif,
        fontWeight = FontWeight.Normal,
        fontSize = 22.sp,
        lineHeight = 27.sp,
        color = SignaryColors.Ink,
    ),
    titleLarge = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 18.sp,
        lineHeight = 24.sp,
        color = SignaryColors.Ink,
    ),
    titleMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 16.sp,
        lineHeight = 22.sp,
        color = SignaryColors.Ink,
    ),
    bodyLarge = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Normal,
        fontSize = 15.sp,
        lineHeight = 22.sp,
        color = SignaryColors.InkSoft,
    ),
    bodyMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Normal,
        fontSize = 14.sp,
        lineHeight = 20.sp,
        color = SignaryColors.InkSoft,
    ),
    bodySmall = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Normal,
        fontSize = 12.sp,
        lineHeight = 17.sp,
        color = SignaryColors.InkMuted,
    ),
    labelMedium = TextStyle(
        fontFamily = FontFamily.Monospace,
        fontWeight = FontWeight.Medium,
        fontSize = 11.sp,
        lineHeight = 15.sp,
        letterSpacing = 0.8.sp,
        fontFeatureSettings = "tnum",
    ),
    labelSmall = TextStyle(
        fontFamily = FontFamily.Monospace,
        fontWeight = FontWeight.Medium,
        fontSize = 10.sp,
        lineHeight = 14.sp,
        letterSpacing = 0.7.sp,
        fontFeatureSettings = "tnum",
    ),
)

@Composable
fun SignaryTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = SignaryLightScheme,
        typography = SignaryTypography,
        content = content,
    )
}
