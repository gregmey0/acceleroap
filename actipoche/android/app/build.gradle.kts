plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "fr.lapec.actipochelab"
    compileSdk = 35

    defaultConfig {
        applicationId = "fr.lapec.actipochelab"
        minSdk = 26
        targetSdk = 35
        versionCode = 5
        versionName = "1.2.0-lab"
    }

    // Clé de signature de TEST, versionnée pour que chaque nouvelle APK puisse
    // remplacer la précédente sans désinstaller l'appli (et sans perdre les données).
    // Ne pas l'utiliser pour une diffusion sur le Play Store.
    signingConfigs {
        create("test") {
            storeFile = file("acceleroap-test.jks")
            storePassword = "acceleroap"
            keyAlias = "acceleroap"
            keyPassword = "acceleroap"
        }
    }

    buildTypes {
        debug {
            signingConfig = signingConfigs.getByName("test")
        }
        release {
            isMinifyEnabled = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    buildFeatures {
        compose = true
    }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.12.01")
    implementation(composeBom)
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    implementation("androidx.work:work-runtime-ktx:2.9.1")
    debugImplementation("androidx.compose.ui:ui-tooling")

    testImplementation("junit:junit:4.13.2")
}
