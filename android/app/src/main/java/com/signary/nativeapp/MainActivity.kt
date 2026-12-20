package com.signary.nativeapp

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Scaffold
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.signary.nativeapp.ui.SignaryViewModel
import com.signary.nativeapp.ui.components.SignaryBottomNavBar
import com.signary.nativeapp.ui.components.SignaryDestination
import com.signary.nativeapp.ui.components.SignaryTopBar
import com.signary.nativeapp.ui.screens.AuthAccountSettingsScreen
import com.signary.nativeapp.ui.screens.AuthPasswordRecoveryScreen
import com.signary.nativeapp.ui.screens.AuthProfileScreen
import com.signary.nativeapp.ui.screens.AuthRegisterScreen
import com.signary.nativeapp.ui.screens.AuthWelcomeSignInScreen
import com.signary.nativeapp.ui.screens.DatasetStudioScreen
import com.signary.nativeapp.ui.screens.HistoryScreen
import com.signary.nativeapp.ui.screens.HomeScreen
import com.signary.nativeapp.ui.screens.PersonalShortcutsScreen
import com.signary.nativeapp.ui.screens.PracticeScreen
import com.signary.nativeapp.ui.screens.RecognizeScreen
import com.signary.nativeapp.ui.screens.SettingsScreen
import com.signary.nativeapp.ui.theme.SignaryColors
import com.signary.nativeapp.ui.theme.SignaryTheme
import com.signary.nativeapp.vision.LandmarkerStatus

private const val ROUTE_DATASET = "dataset"
private const val ROUTE_SHORTCUTS = "personal_shortcuts"
private const val ROUTE_AUTH_WELCOME = "auth/welcome"
private const val ROUTE_AUTH_REGISTER = "auth/register"
private const val ROUTE_AUTH_RECOVERY = "auth/recovery"
private const val ROUTE_AUTH_PROFILE = "auth/profile"
private const val ROUTE_AUTH_SETTINGS = "auth/settings"

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        installSplashScreen()
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
        )
        setContent {
            SignaryTheme {
                SignaryAppShell()
            }
        }
    }
}

@Composable
private fun SignaryAppShell(vm: SignaryViewModel = viewModel()) {
    val navController = rememberNavController()
    val backStackEntry by navController.currentBackStackEntryAsState()
    val currentRoute = backStackEntry?.destination?.route
    val currentDest = SignaryDestination.entries.firstOrNull { it.route == currentRoute }

    val settings by vm.settings.collectAsStateWithLifecycle()
    val history by vm.historyRecords.collectAsStateWithLifecycle()
    val consents by vm.datasetConsents.collectAsStateWithLifecycle()
    val samples by vm.datasetSamples.collectAsStateWithLifecycle()
    val datasetMsg by vm.datasetMessage.collectAsStateWithLifecycle()
    val speechState by vm.speechState.collectAsStateWithLifecycle()
    val recognizeState by vm.recognizeState.collectAsStateWithLifecycle()
    val transcriptState by vm.transcriptState.collectAsStateWithLifecycle()
    val practiceChecks by vm.practiceChecks.collectAsStateWithLifecycle()
    val authState by vm.authState.collectAsStateWithLifecycle()
    val languageLibraries by vm.languageLibraries.collectAsStateWithLifecycle()
    val personalShortcuts by vm.personalShortcuts.collectAsStateWithLifecycle()
    val sentenceDraft by vm.sentenceDraft.collectAsStateWithLifecycle()
    val capturedSignature by vm.capturedShortcutSignature.collectAsStateWithLifecycle()
    val shortcutCollisions by vm.shortcutCollisions.collectAsStateWithLifecycle()
    val shortcutFeedback by vm.shortcutFeedback.collectAsStateWithLifecycle()

    var learnFocusId by remember { mutableStateOf<String?>(null) }

    fun navigateTo(dest: SignaryDestination) {
        navController.navigate(dest.route) {
            popUpTo(navController.graph.findStartDestination().id) {
                saveState = true
            }
            launchSingleTop = true
            restoreState = true
        }
    }

    fun openDatasetStudio() {
        vm.clearDatasetMessage()
        navController.navigate(ROUTE_DATASET) {
            launchSingleTop = true
        }
    }

    fun openPersonalShortcuts() {
        navController.navigate(ROUTE_SHORTCUTS) {
            launchSingleTop = true
        }
    }

    fun openAccount() {
        vm.clearAuthFeedback()
        val route = if (authState.isAuthenticated) ROUTE_AUTH_PROFILE else ROUTE_AUTH_WELCOME
        navController.navigate(route) {
            launchSingleTop = true
        }
    }

    val topBarTitle = currentDest?.label ?: when (currentRoute) {
        ROUTE_SHORTCUTS -> "My Gestures"
        ROUTE_AUTH_WELCOME -> "Sign in"
        ROUTE_AUTH_REGISTER -> "Create Account"
        ROUTE_AUTH_RECOVERY -> "Password Recovery"
        ROUTE_AUTH_PROFILE -> "Profile"
        ROUTE_AUTH_SETTINGS -> "Account Settings"
        else -> "Dataset Studio"
    }

    val (barStatus, barAccent) = when (recognizeState.landmarkerStatus) {
        is LandmarkerStatus.Ready -> "On-device · Offline ready" to SignaryColors.Success
        LandmarkerStatus.Initializing -> "Loading hand landmarker…" to SignaryColors.Warn
        is LandmarkerStatus.Failed -> "Engine error" to SignaryColors.Danger
    }

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        containerColor = SignaryColors.Paper,
        topBar = {
            SignaryTopBar(
                title = topBarTitle,
                statusLabel = barStatus,
                statusAccent = barAccent,
            )
        },
        bottomBar = {
            SignaryBottomNavBar(
                currentRoute = currentRoute,
                onNavigate = ::navigateTo,
            )
        },
    ) { innerPadding ->
        NavHost(
            navController = navController,
            startDestination = SignaryDestination.HOME.route,
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding),
        ) {
            composable(SignaryDestination.HOME.route) {
                HomeScreen(
                    landmarkerStatus = recognizeState.landmarkerStatus,
                    speechState = speechState,
                    settings = settings,
                    recentRecords = history,
                    datasetSampleCount = samples.size,
                    authState = authState,
                    onStartRecognizing = {
                        vm.setPracticeTarget(null)
                        navigateTo(SignaryDestination.RECOGNIZE)
                    },
                    onOpenLearn = { focusId ->
                        learnFocusId = focusId
                        navigateTo(SignaryDestination.PRACTICE)
                    },
                    onOpenDatasetStudio = ::openDatasetStudio,
                    onOpenHistory = { navigateTo(SignaryDestination.HISTORY) },
                    onOpenPersonalShortcuts = ::openPersonalShortcuts,
                    personalShortcutCount = personalShortcuts.size,
                    onOpenAccount = ::openAccount,
                )
            }
            composable(SignaryDestination.RECOGNIZE.route) {
                RecognizeScreen(
                    uiState = recognizeState,
                    settings = settings,
                    speechState = speechState,
                    transcriptState = transcriptState,
                    sentenceDraft = sentenceDraft,
                    analysisExecutor = vm.analysisExecutor,
                    onAnalyzeFrame = vm::analyzeCameraFrame,
                    onCameraStatus = vm::onCameraStarted,
                    onSelectEngineMode = vm::setEngineMode,
                    onSelectPresenter = vm::setPresenterProfile,
                    onToggleCameraLens = vm::setPreferFrontCamera,
                    onTogglePause = vm::setCameraPaused,
                    onConfirmPending = { vm.confirmPendingGesture(speakPhrase = true) },
                    onRejectPending = vm::rejectPendingGesture,
                    onRetryPending = vm::retryPendingGesture,
                    onReplayLast = vm::replayLastConfirmedSpeech,
                    onClearPracticeTarget = { vm.setPracticeTarget(null) },
                    onAppendSpace = vm::appendTranscriptSpace,
                    onUndoTranscript = vm::undoTranscriptToken,
                    onClearTranscript = vm::clearTranscript,
                    onEditTranscript = vm::updateTranscriptText,
                    onSpeakTranscript = { vm.speakTranscript() },
                    onUndoSentenceToken = vm::undoSentenceToken,
                    onClearSentenceDraft = vm::clearSentenceDraft,
                    onUseSentenceDraft = vm::applySentenceDraftToTranscript,
                    onSpeakSentenceDraft = { vm.speakSentenceDraft() },
                    onOpenPersonalShortcuts = ::openPersonalShortcuts,
                )
            }
            composable(SignaryDestination.PRACTICE.route) {
                PracticeScreen(
                    sampleChecks = practiceChecks,
                    initialFocusId = learnFocusId,
                    onPractiseLiveCore = { spec ->
                        vm.setPracticeTarget(spec.id)
                        navigateTo(SignaryDestination.RECOGNIZE)
                    },
                    onPractiseLiveMvp = { spec ->
                        vm.setPracticeTarget(spec.id.code)
                        navigateTo(SignaryDestination.RECOGNIZE)
                    },
                    onRunReferenceCheck = vm::runPracticeSelfCheck,
                )
            }
            composable(SignaryDestination.HISTORY.route) {
                HistoryScreen(
                    records = history,
                    onDeleteRecord = vm::deleteHistoryRecord,
                    onClearAll = vm::clearHistory,
                )
            }
            composable(SignaryDestination.SETTINGS.route) {
                SettingsScreen(
                    settings = settings,
                    speechState = speechState,
                    authState = authState,
                    languageLibraries = languageLibraries,
                    historyCount = history.size,
                    datasetConsentCount = consents.size,
                    datasetSampleCount = samples.size,
                    onSetEngineMode = vm::setEngineMode,
                    onSetPresenterProfile = vm::setPresenterProfile,
                    onSetSpeechEnabled = vm::setSpeechEnabled,
                    onSetSpeechRate = vm::setSpeechRate,
                    onSetVoiceName = vm::setSelectedVoiceName,
                    onSetPreferFrontCamera = vm::setPreferFrontCamera,
                    onSetShowLandmarkOverlay = vm::setShowLandmarkOverlay,
                    onSetHapticOnRecognized = vm::setHapticOnRecognized,
                    onSelectLanguage = vm::setSelectedLanguageCode,
                    onDownloadLibrary = vm::downloadLanguageLibrary,
                    onPauseLibrary = vm::pauseLanguageLibraryDownload,
                    onResumeLibrary = vm::resumeLanguageLibraryDownload,
                    onCancelLibrary = vm::cancelLanguageLibraryDownload,
                    onRemoveLibrary = vm::removeLanguageLibrary,
                    onSetShowAdvancedOptions = vm::setShowAdvancedOptions,
                    onSetStaticDwellMs = vm::setStaticDwellMs,
                    onOpenPersonalShortcuts = ::openPersonalShortcuts,
                    onTestSpeech = { vm.testSpeechOutput() },
                    onOpenDatasetStudio = ::openDatasetStudio,
                    onOpenAccount = ::openAccount,
                    onClearHistory = vm::clearHistory,
                )
            }
            composable(ROUTE_SHORTCUTS) {
                PersonalShortcutsScreen(
                    shortcuts = personalShortcuts,
                    latestHandCount = recognizeState.liveDetectedHandCount,
                    capturedSignature = capturedSignature,
                    collisions = shortcutCollisions,
                    feedbackMessage = shortcutFeedback?.first,
                    feedbackIsError = shortcutFeedback?.second ?: false,
                    onCaptureFromLiveCamera = vm::captureLivePersonalShortcut,
                    onSaveShortcut = vm::savePersonalShortcut,
                    onUpdateShortcut = vm::updatePersonalShortcut,
                    onDeleteShortcut = vm::deletePersonalShortcut,
                    onTestSpeakPhrase = { vm.speakCustomPhrase(it) },
                    onExportJson = vm::exportPersonalShortcutsJson,
                    onImportJson = vm::importPersonalShortcutsJson,
                    onOpenCamera = { navigateTo(SignaryDestination.RECOGNIZE) },
                )
            }
            composable(ROUTE_DATASET) {
                DatasetStudioScreen(
                    uiState = recognizeState,
                    settings = settings,
                    consents = consents,
                    samples = samples,
                    statusMessage = datasetMsg,
                    analysisExecutor = vm.analysisExecutor,
                    onAnalyzeFrame = vm::analyzeCameraFrame,
                    onGrantConsent = vm::grantParticipantConsent,
                    onCaptureLiveSample = vm::captureLiveLandmarkSample,
                    onWithdrawParticipant = vm::withdrawAndDeleteParticipant,
                    onPurgeAll = vm::purgeAllDataset,
                    onBack = { navController.popBackStack() },
                )
            }
            composable(ROUTE_AUTH_WELCOME) {
                AuthWelcomeSignInScreen(
                    authState = authState,
                    onSignIn = { email, password, url ->
                        vm.signIn(email, password, url) {
                            navController.navigate(ROUTE_AUTH_PROFILE) {
                                popUpTo(ROUTE_AUTH_WELCOME) { inclusive = true }
                                launchSingleTop = true
                            }
                        }
                    },
                    onNavigateRegister = {
                        vm.clearAuthFeedback()
                        navController.navigate(ROUTE_AUTH_REGISTER) { launchSingleTop = true }
                    },
                    onNavigateRecovery = {
                        vm.clearAuthFeedback()
                        navController.navigate(ROUTE_AUTH_RECOVERY) { launchSingleTop = true }
                    },
                    onContinueOffline = { navigateTo(SignaryDestination.RECOGNIZE) },
                    onRetryRefresh = vm::refreshAccount,
                )
            }
            composable(ROUTE_AUTH_REGISTER) {
                AuthRegisterScreen(
                    authState = authState,
                    onRegister = { email, password, displayName, url ->
                        vm.registerAccount(email, password, displayName, url) {
                            navController.navigate(ROUTE_AUTH_PROFILE) {
                                popUpTo(ROUTE_AUTH_WELCOME) { inclusive = true }
                                launchSingleTop = true
                            }
                        }
                    },
                    onBackToSignIn = {
                        vm.clearAuthFeedback()
                        navController.popBackStack()
                    },
                )
            }
            composable(ROUTE_AUTH_RECOVERY) {
                AuthPasswordRecoveryScreen(
                    authState = authState,
                    onRequestReset = vm::requestPasswordReset,
                    onConfirmReset = { token, newPw, url ->
                        vm.confirmPasswordReset(token, newPw, url) {
                            navController.navigate(ROUTE_AUTH_WELCOME) {
                                popUpTo(ROUTE_AUTH_RECOVERY) { inclusive = true }
                                launchSingleTop = true
                            }
                        }
                    },
                    onBack = {
                        vm.clearAuthFeedback()
                        navController.popBackStack()
                    },
                )
            }
            composable(ROUTE_AUTH_PROFILE) {
                AuthProfileScreen(
                    authState = authState,
                    onRefreshProfile = vm::refreshAccount,
                    onSaveProfile = vm::updateAccountProfile,
                    onRequestVerification = vm::requestEmailVerification,
                    onConfirmVerification = vm::confirmEmailVerification,
                    onOpenAccountSettings = {
                        vm.clearAuthFeedback()
                        navController.navigate(ROUTE_AUTH_SETTINGS) { launchSingleTop = true }
                    },
                    onSignOutRequested = { allDevices ->
                        vm.signOutAccount(allDevices) {
                            navController.navigate(ROUTE_AUTH_WELCOME) {
                                popUpTo(ROUTE_AUTH_PROFILE) { inclusive = true }
                                launchSingleTop = true
                            }
                        }
                    },
                    onOpenSignIn = {
                        vm.clearAuthFeedback()
                        navController.navigate(ROUTE_AUTH_WELCOME) { launchSingleTop = true }
                    },
                )
            }
            composable(ROUTE_AUTH_SETTINGS) {
                AuthAccountSettingsScreen(
                    authState = authState,
                    onSaveServerUrl = vm::setAuthBackendUrl,
                    onChangePassword = vm::changeAccountPassword,
                    onRevokeSession = vm::revokeAccountSession,
                    onRefreshSessions = vm::refreshAccount,
                    onSignOutRequested = { allDevices ->
                        vm.signOutAccount(allDevices) {
                            navController.navigate(ROUTE_AUTH_WELCOME) {
                                popUpTo(ROUTE_AUTH_PROFILE) { inclusive = true }
                                launchSingleTop = true
                            }
                        }
                    },
                    onBack = { navController.popBackStack() },
                )
            }
        }
    }
}
