# Signary Native Android ProGuard / R8 Rules
-keep class com.google.mediapipe.** { *; }
-dontwarn com.google.mediapipe.**
-keepclassmembers class com.signary.nativeapp.** { *; }
