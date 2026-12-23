import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "dev.autospinner.client"
    compileSdk = 35
    buildToolsVersion = "34.0.0"

    defaultConfig {
        applicationId = "dev.autospinner.client"
        minSdk = 29 // the one phone: Android 10
        targetSdk = 29
        versionCode = 1
        versionName = "0.1"
    }

    buildTypes {
        // The only build type in use. Android signs it with the debug key of the machine.
        debug {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    // Do not put the list of dependencies into the APK.
    dependenciesInfo {
        includeInApk = false
        includeInBundle = false
    }

    // Kotlin metadata that the app does not read.
    packaging {
        resources.excludes += setOf("kotlin/**", "META-INF/*.kotlin_module", "META-INF/*.version", "DebugProbesKt.bin")
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

// No release variant: a release needs a signing key, and this repository has none.
androidComponents {
    beforeVariants(selector().withBuildType("release")) { it.enable = false }
}

dependencies {
    // The Kotlin plugin adds the Kotlin standard library. No other library goes into the APK.
    testImplementation("junit:junit:4.13.2")
}
