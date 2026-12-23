# Readable stack traces. The APK is for one phone, so short names give no advantage.
-dontobfuscate
# The root helper: `app_process` starts it by its name, and no code of the app calls it.
-keep class dev.autospinner.client.root.Helper { public static void main(java.lang.String[]); }
