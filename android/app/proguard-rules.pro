# ui/HelperFactory starts the root helper by its name.
-keep class dev.autospinner.client.root.RootHelper, dev.autospinner.client.root.RootHelper$Companion { *; }

# Readable stack traces. The APK is for one phone, so short names give no advantage.
-dontobfuscate
