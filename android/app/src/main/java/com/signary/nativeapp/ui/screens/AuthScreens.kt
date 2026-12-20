package com.signary.nativeapp.ui.screens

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
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.outlined.Logout
import androidx.compose.material.icons.outlined.LockReset
import androidx.compose.material.icons.outlined.ManageAccounts
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.material.icons.outlined.WifiOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import com.signary.nativeapp.auth.AuthSessionInfo
import com.signary.nativeapp.auth.AuthUiState
import com.signary.nativeapp.ui.components.SignaryBrandMark
import com.signary.nativeapp.ui.components.SignaryCard
import com.signary.nativeapp.ui.components.StatusPill
import com.signary.nativeapp.ui.theme.SignaryColors

@Composable
private fun AuthFeedbackBanners(
    state: AuthUiState,
    onRetry: (() -> Unit)? = null,
) {
    if (state.isOffline) {
        SignaryCard(
            containerColor = SignaryColors.WarnSoft,
            borderColor = SignaryColors.Warn,
        ) {
            Row(
                modifier = Modifier.padding(12.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Icon(Icons.Outlined.WifiOff, contentDescription = null, tint = SignaryColors.Warn)
                Column(modifier = Modifier.weight(1f)) {
                    Text("Offline mode", style = MaterialTheme.typography.titleSmall, color = SignaryColors.Warn)
                    Text(
                        "On-device recognition, Learn, and History continue working without internet.",
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
        }
    }
    if (state.errorMessage != null) {
        SignaryCard(
            containerColor = SignaryColors.DangerSoft,
            borderColor = SignaryColors.Danger,
        ) {
            Column(modifier = Modifier.padding(12.dp)) {
                Text(state.errorMessage, style = MaterialTheme.typography.bodyMedium, color = SignaryColors.Danger)
                if (state.errorRetryable && onRetry != null) {
                    Spacer(Modifier.height(6.dp))
                    OutlinedButton(onClick = onRetry, shape = RoundedCornerShape(50)) {
                        Text("Retry")
                    }
                }
            }
        }
    }
    if (state.statusMessage != null && state.errorMessage == null) {
        SignaryCard(
            containerColor = SignaryColors.SuccessSoft,
            borderColor = SignaryColors.Success,
        ) {
            Text(
                text = state.statusMessage,
                style = MaterialTheme.typography.bodyMedium,
                color = SignaryColors.Success,
                modifier = Modifier.padding(12.dp),
            )
        }
    }
}

@Composable
fun AuthWelcomeSignInScreen(
    authState: AuthUiState,
    onSignIn: (email: String, password: String, serverUrl: String) -> Unit,
    onNavigateRegister: () -> Unit,
    onNavigateRecovery: () -> Unit,
    onContinueOffline: () -> Unit,
    onRetryRefresh: () -> Unit,
) {
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var serverUrl by remember(authState.backendUrl) { mutableStateOf(authState.backendUrl) }
    var showServerField by remember { mutableStateOf(false) }
    var showPassword by remember { mutableStateOf(false) }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            SignaryCard(containerColor = SignaryColors.PaperCard, borderColor = SignaryColors.LineStrong) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        SignaryBrandMark(size = 34.dp)
                        Column {
                            Text("WELCOME TO SYNE ACCOUNT", style = MaterialTheme.typography.labelMedium, color = SignaryColors.Brand600)
                            Text("Sign in with your shared Syne identity", style = MaterialTheme.typography.headlineSmall)
                        }
                    }
                    Spacer(Modifier.height(8.dp))
                    Text(
                        "Use the same email and password across Windows desktop and Android. Local camera recognition stays 100% offline.",
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
        }

        item { AuthFeedbackBanners(state = authState, onRetry = onRetryRefresh) }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedTextField(
                        value = email,
                        onValueChange = { email = it },
                        label = { Text("Email address") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedTextField(
                        value = password,
                        onValueChange = { password = it },
                        label = { Text("Password") },
                        singleLine = true,
                        visualTransformation = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                        trailingIcon = {
                            IconButton(onClick = { showPassword = !showPassword }) {
                                Icon(
                                    imageVector = if (showPassword) Icons.Outlined.VisibilityOff else Icons.Outlined.Visibility,
                                    contentDescription = "Toggle password visibility",
                                )
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        TextButton(onClick = { showServerField = !showServerField }) {
                            Text(if (showServerField) "Hide server URL" else "Server: $serverUrl")
                        }
                        TextButton(onClick = onNavigateRecovery) {
                            Text("Forgot password?")
                        }
                    }
                    if (showServerField) {
                        OutlinedTextField(
                            value = serverUrl,
                            onValueChange = { serverUrl = it },
                            label = { Text("Syne Backend URL") },
                            supportingText = { Text("Emulator local backend default: http://10.0.2.2:8000") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                        )
                    }
                    Button(
                        onClick = { onSignIn(email, password, serverUrl) },
                        enabled = !authState.isLoading && email.isNotBlank() && password.isNotEmpty(),
                        modifier = Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp),
                        shape = RoundedCornerShape(50),
                        colors = ButtonDefaults.buttonColors(containerColor = SignaryColors.Brand500),
                    ) {
                        if (authState.isLoading) {
                            CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp, color = SignaryColors.PaperCard)
                            Spacer(Modifier.width(8.dp))
                        }
                        Text("Sign in")
                    }
                    OutlinedButton(
                        onClick = onNavigateRegister,
                        modifier = Modifier.fillMaxWidth().defaultMinSize(minHeight = 46.dp),
                        shape = RoundedCornerShape(50),
                    ) {
                        Text("Create a Syne account")
                    }
                    TextButton(
                        onClick = onContinueOffline,
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text("Continue offline with local recognition & Learn")
                    }
                }
            }
        }
    }
}

@Composable
fun AuthRegisterScreen(
    authState: AuthUiState,
    onRegister: (email: String, password: String, displayName: String, serverUrl: String) -> Unit,
    onBackToSignIn: () -> Unit,
) {
    var displayName by remember { mutableStateOf("") }
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var confirmPassword by remember { mutableStateOf("") }
    var serverUrl by remember(authState.backendUrl) { mutableStateOf(authState.backendUrl) }
    var showPassword by remember { mutableStateOf(false) }

    val hasLen = password.length >= 10
    val hasUpper = password.any { it.isUpperCase() }
    val hasLower = password.any { it.isLowerCase() }
    val hasDigit = password.any { it.isDigit() }
    val matches = password.isNotEmpty() && password == confirmPassword

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = onBackToSignIn) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back")
                }
                Text("Create Syne Account", style = MaterialTheme.typography.headlineSmall)
            }
        }

        item { AuthFeedbackBanners(state = authState) }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedTextField(
                        value = displayName,
                        onValueChange = { displayName = it },
                        label = { Text("Display name") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedTextField(
                        value = email,
                        onValueChange = { email = it },
                        label = { Text("Email address") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedTextField(
                        value = password,
                        onValueChange = { password = it },
                        label = { Text("Password (10+ characters)") },
                        singleLine = true,
                        visualTransformation = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                        trailingIcon = {
                            IconButton(onClick = { showPassword = !showPassword }) {
                                Icon(
                                    imageVector = if (showPassword) Icons.Outlined.VisibilityOff else Icons.Outlined.Visibility,
                                    contentDescription = "Toggle password visibility",
                                )
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedTextField(
                        value = confirmPassword,
                        onValueChange = { confirmPassword = it },
                        label = { Text("Confirm password") },
                        singleLine = true,
                        visualTransformation = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text(
                            "Password rules: ${if (hasLen) "OK" else "Missing"} 10+ chars · " +
                                "${if (hasUpper) "OK" else "Missing"} uppercase · " +
                                "${if (hasLower) "OK" else "Missing"} lowercase · " +
                                "${if (hasDigit) "OK" else "Missing"} digit",
                            style = MaterialTheme.typography.bodySmall,
                        )
                        if (confirmPassword.isNotEmpty() && !matches) {
                            Text("Passwords do not match.", style = MaterialTheme.typography.bodySmall, color = SignaryColors.Danger)
                        }
                    }
                    OutlinedTextField(
                        value = serverUrl,
                        onValueChange = { serverUrl = it },
                        label = { Text("Syne Backend URL") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Button(
                        onClick = { onRegister(email, password, displayName, serverUrl) },
                        enabled = !authState.isLoading &&
                            displayName.trim().length >= 2 &&
                            email.isNotBlank() &&
                            hasLen && hasUpper && hasLower && hasDigit && matches,
                        modifier = Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp),
                        shape = RoundedCornerShape(50),
                        colors = ButtonDefaults.buttonColors(containerColor = SignaryColors.Brand500),
                    ) {
                        if (authState.isLoading) {
                            CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp, color = SignaryColors.PaperCard)
                            Spacer(Modifier.width(8.dp))
                        }
                        Text("Create account")
                    }
                }
            }
        }
    }
}

@Composable
fun AuthPasswordRecoveryScreen(
    authState: AuthUiState,
    onRequestReset: (email: String, serverUrl: String) -> Unit,
    onConfirmReset: (token: String, newPassword: String, serverUrl: String) -> Unit,
    onBack: () -> Unit,
) {
    var email by remember { mutableStateOf("") }
    var recoveryToken by remember { mutableStateOf("") }
    var newPassword by remember { mutableStateOf("") }
    var serverUrl by remember(authState.backendUrl) { mutableStateOf(authState.backendUrl) }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back")
                }
                Text("Password Recovery", style = MaterialTheme.typography.headlineSmall)
            }
        }

        item { AuthFeedbackBanners(state = authState) }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Icon(Icons.Outlined.LockReset, contentDescription = null, tint = SignaryColors.Brand600)
                        Text("1. Request recovery email", style = MaterialTheme.typography.titleMedium)
                    }
                    OutlinedTextField(
                        value = serverUrl,
                        onValueChange = { serverUrl = it },
                        label = { Text("Backend URL") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedTextField(
                        value = email,
                        onValueChange = { email = it },
                        label = { Text("Account email") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Button(
                        onClick = { onRequestReset(email, serverUrl) },
                        enabled = !authState.isLoading && email.isNotBlank(),
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(50),
                    ) {
                        Text("Send recovery instructions")
                    }
                }
            }
        }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("2. Confirm recovery code", style = MaterialTheme.typography.titleMedium)
                    OutlinedTextField(
                        value = recoveryToken,
                        onValueChange = { recoveryToken = it },
                        label = { Text("Recovery code from email") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedTextField(
                        value = newPassword,
                        onValueChange = { newPassword = it },
                        label = { Text("New password (10+ characters)") },
                        singleLine = true,
                        visualTransformation = PasswordVisualTransformation(),
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedButton(
                        onClick = { onConfirmReset(recoveryToken, newPassword, serverUrl) },
                        enabled = !authState.isLoading && recoveryToken.trim().length >= 16 && newPassword.length >= 10,
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(50),
                    ) {
                        Text("Reset password")
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun AuthProfileScreen(
    authState: AuthUiState,
    onRefreshProfile: () -> Unit,
    onSaveProfile: (displayName: String, preferredHand: String, bio: String) -> Unit,
    onRequestVerification: () -> Unit,
    onConfirmVerification: (token: String) -> Unit,
    onOpenAccountSettings: () -> Unit,
    onSignOutRequested: (allDevices: Boolean) -> Unit,
    onOpenSignIn: () -> Unit,
) {
    val user = authState.user
    if (user == null) {
        Column(
            modifier = Modifier.fillMaxSize().padding(20.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text("Not signed in", style = MaterialTheme.typography.headlineSmall)
            Spacer(Modifier.height(8.dp))
            Text(
                "Sign in or create a Syne account to sync your identity across Windows and Android.",
                style = MaterialTheme.typography.bodyMedium,
            )
            Spacer(Modifier.height(16.dp))
            Button(onClick = onOpenSignIn, shape = RoundedCornerShape(50)) {
                Text("Sign in or Register")
            }
        }
        return
    }

    var displayName by remember(user.id, user.displayName) { mutableStateOf(user.displayName) }
    var preferredHand by remember(user.id, user.preferredHand) { mutableStateOf(user.preferredHand) }
    var bio by remember(user.id, user.bio) { mutableStateOf(user.bio) }
    var verificationCode by remember { mutableStateOf("") }
    var showVerifyDialog by remember { mutableStateOf(false) }
    var showLogoutDialog by remember { mutableStateOf(false) }

    if (showLogoutDialog) {
        LogoutConfirmationDialog(
            onDismiss = { showLogoutDialog = false },
            onSignOutThisDevice = {
                showLogoutDialog = false
                onSignOutRequested(false)
            },
            onSignOutAllDevices = {
                showLogoutDialog = false
                onSignOutRequested(true)
            },
        )
    }

    if (showVerifyDialog) {
        AlertDialog(
            onDismissRequest = { showVerifyDialog = false },
            title = { Text("Confirm email verification") },
            text = {
                OutlinedTextField(
                    value = verificationCode,
                    onValueChange = { verificationCode = it },
                    label = { Text("Verification token from email") },
                    singleLine = true,
                )
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        showVerifyDialog = false
                        onConfirmVerification(verificationCode)
                    },
                    enabled = verificationCode.trim().length >= 16,
                ) {
                    Text("Verify")
                }
            },
            dismissButton = {
                TextButton(onClick = { showVerifyDialog = false }) { Text("Cancel") }
            },
        )
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item { AuthFeedbackBanners(state = authState, onRetry = onRefreshProfile) }

        item {
            SignaryCard(containerColor = SignaryColors.PaperCard, borderColor = SignaryColors.LineStrong) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text("SYNE ACCOUNT PROFILE", style = MaterialTheme.typography.labelMedium, color = SignaryColors.Brand600)
                    Spacer(Modifier.height(6.dp))
                    Text(user.displayName, style = MaterialTheme.typography.headlineSmall)
                    Text(user.email, style = MaterialTheme.typography.bodyMedium)
                    Spacer(Modifier.height(8.dp))
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        StatusPill(
                            text = "STATUS: ${user.status.uppercase()}",
                            textColor = SignaryColors.Success,
                            backgroundColor = SignaryColors.SuccessSoft,
                        )
                        StatusPill(
                            text = if (user.emailVerified) "EMAIL VERIFIED" else "EMAIL UNVERIFIED",
                            textColor = if (user.emailVerified) SignaryColors.Success else SignaryColors.Warn,
                            backgroundColor = if (user.emailVerified) SignaryColors.SuccessSoft else SignaryColors.WarnSoft,
                        )
                    }
                    if (!user.emailVerified) {
                        Spacer(Modifier.height(10.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(onClick = onRequestVerification, shape = RoundedCornerShape(50)) {
                                Text("Send verification")
                            }
                            TextButton(onClick = { showVerifyDialog = true }) {
                                Text("Enter code")
                            }
                        }
                    }
                }
            }
        }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("Edit profile", style = MaterialTheme.typography.titleMedium)
                    OutlinedTextField(
                        value = displayName,
                        onValueChange = { displayName = it },
                        label = { Text("Display name") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Text("Preferred signing hand", style = MaterialTheme.typography.labelLarge)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf("unspecified" to "Unspecified", "left" to "Left", "right" to "Right").forEach { (key, label) ->
                            FilterChip(
                                selected = preferredHand == key,
                                onClick = { preferredHand = key },
                                label = { Text(label) },
                            )
                        }
                    }
                    OutlinedTextField(
                        value = bio,
                        onValueChange = { bio = it.take(240) },
                        label = { Text("Profile bio (optional)") },
                        maxLines = 3,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(
                            onClick = { onSaveProfile(displayName, preferredHand, bio) },
                            enabled = !authState.isLoading && displayName.trim().length >= 2,
                            modifier = Modifier.weight(1f),
                            shape = RoundedCornerShape(50),
                            colors = ButtonDefaults.buttonColors(containerColor = SignaryColors.Brand500),
                        ) {
                            Text("Save profile")
                        }
                        OutlinedButton(
                            onClick = onRefreshProfile,
                            enabled = !authState.isLoading,
                            shape = RoundedCornerShape(50),
                        ) {
                            Text("Sync")
                        }
                    }
                }
            }
        }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("Account & Devices", style = MaterialTheme.typography.titleMedium)
                    Text(
                        "${authState.activeSessions.size} active session(s) across your devices.",
                        style = MaterialTheme.typography.bodySmall,
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(
                            onClick = onOpenAccountSettings,
                            modifier = Modifier.weight(1f),
                            shape = RoundedCornerShape(50),
                        ) {
                            Icon(Icons.Outlined.ManageAccounts, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(6.dp))
                            Text("Account settings")
                        }
                        OutlinedButton(
                            onClick = { showLogoutDialog = true },
                            modifier = Modifier.weight(1f),
                            shape = RoundedCornerShape(50),
                            colors = ButtonDefaults.outlinedButtonColors(contentColor = SignaryColors.Danger),
                        ) {
                            Icon(Icons.AutoMirrored.Outlined.Logout, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(6.dp))
                            Text("Sign out")
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun AuthAccountSettingsScreen(
    authState: AuthUiState,
    onSaveServerUrl: (String) -> Unit,
    onChangePassword: (current: String, next: String, revokeOthers: Boolean) -> Unit,
    onRevokeSession: (sessionId: String) -> Unit,
    onRefreshSessions: () -> Unit,
    onSignOutRequested: (allDevices: Boolean) -> Unit,
    onBack: () -> Unit,
) {
    var serverUrl by remember(authState.backendUrl) { mutableStateOf(authState.backendUrl) }
    var currentPw by remember { mutableStateOf("") }
    var newPw by remember { mutableStateOf("") }
    var revokeOthers by remember { mutableStateOf(true) }
    var showLogoutDialog by remember { mutableStateOf(false) }

    if (showLogoutDialog) {
        LogoutConfirmationDialog(
            onDismiss = { showLogoutDialog = false },
            onSignOutThisDevice = {
                showLogoutDialog = false
                onSignOutRequested(false)
            },
            onSignOutAllDevices = {
                showLogoutDialog = false
                onSignOutRequested(true)
            },
        )
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back")
                }
                Text("Account Settings", style = MaterialTheme.typography.headlineSmall)
            }
        }

        item { AuthFeedbackBanners(state = authState, onRetry = onRefreshSessions) }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("Backend endpoint & security", style = MaterialTheme.typography.titleMedium)
                    Text(
                        "Credentials are encrypted with Android Keystore AES-256-GCM. Passwords are never stored on this device.",
                        style = MaterialTheme.typography.bodySmall,
                    )
                    OutlinedTextField(
                        value = serverUrl,
                        onValueChange = { serverUrl = it },
                        label = { Text("Syne Backend URL") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedButton(
                        onClick = { onSaveServerUrl(serverUrl) },
                        shape = RoundedCornerShape(50),
                    ) {
                        Text("Save & test endpoint")
                    }
                }
            }
        }

        if (authState.isAuthenticated) {
            item {
                SignaryCard {
                    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text("Change password", style = MaterialTheme.typography.titleMedium)
                        OutlinedTextField(
                            value = currentPw,
                            onValueChange = { currentPw = it },
                            label = { Text("Current password") },
                            singleLine = true,
                            visualTransformation = PasswordVisualTransformation(),
                            modifier = Modifier.fillMaxWidth(),
                        )
                        OutlinedTextField(
                            value = newPw,
                            onValueChange = { newPw = it },
                            label = { Text("New password (10+ characters)") },
                            singleLine = true,
                            visualTransformation = PasswordVisualTransformation(),
                            modifier = Modifier.fillMaxWidth(),
                        )
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text("Revoke other signed-in devices", style = MaterialTheme.typography.bodyMedium)
                            Switch(checked = revokeOthers, onCheckedChange = { revokeOthers = it })
                        }
                        Button(
                            onClick = {
                                onChangePassword(currentPw, newPw, revokeOthers)
                                currentPw = ""
                                newPw = ""
                            },
                            enabled = !authState.isLoading && currentPw.isNotEmpty() && newPw.length >= 10,
                            shape = RoundedCornerShape(50),
                        ) {
                            Text("Update password")
                        }
                    }
                }
            }

            item {
                SignaryCard {
                    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text("Active sessions (${authState.activeSessions.size})", style = MaterialTheme.typography.titleMedium)
                            TextButton(onClick = onRefreshSessions) { Text("Refresh") }
                        }
                        authState.activeSessions.forEachIndexed { idx, session ->
                            if (idx > 0) HorizontalDivider(color = SignaryColors.Line)
                            SessionRow(
                                session = session,
                                onRevoke = { onRevokeSession(session.id) },
                            )
                        }
                    }
                }
            }

            item {
                OutlinedButton(
                    onClick = { showLogoutDialog = true },
                    modifier = Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp),
                    shape = RoundedCornerShape(50),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = SignaryColors.Danger),
                ) {
                    Text("Sign out / Revoke session")
                }
            }
        }
    }
}

@Composable
private fun SessionRow(
    session: AuthSessionInfo,
    onRevoke: () -> Unit,
) {
    Row(
        modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = if (session.current) "${session.deviceName} (This device)" else session.deviceName,
                style = MaterialTheme.typography.titleSmall,
            )
            Text(
                text = "Platform: ${session.platform} · Last active: ${session.lastUsedAt.take(16)}",
                style = MaterialTheme.typography.bodySmall,
            )
        }
        TextButton(onClick = onRevoke) {
            Text(if (session.current) "Sign out" else "Revoke", color = SignaryColors.Danger)
        }
    }
}

@Composable
fun LogoutConfirmationDialog(
    onDismiss: () -> Unit,
    onSignOutThisDevice: () -> Unit,
    onSignOutAllDevices: () -> Unit,
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Sign out of Syne?") },
        text = {
            Text(
                "Signing out revokes your session token on the server and clears Android Keystore credentials. " +
                    "Offline recognition and local history remain available on this device."
            )
        },
        confirmButton = {
            TextButton(onClick = onSignOutThisDevice) {
                Text("Sign out this device", color = SignaryColors.Danger)
            }
        },
        dismissButton = {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TextButton(onClick = onSignOutAllDevices) {
                    Text("All devices", color = SignaryColors.Danger)
                }
                TextButton(onClick = onDismiss) {
                    Text("Cancel")
                }
            }
        },
    )
}
