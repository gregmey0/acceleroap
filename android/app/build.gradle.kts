plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "fr.lapec.acceleroap"
    compileSdk = 35

    defaultConfig {
        applicationId = "fr.lapec.acceleroap"
        minSdk = 26
        targetSdk = 35
        versionCode = 5
        versionName = "2.1.0"
    }

    // Signature. Avec les secrets du dépôt GitHub (voir docs/publication.md), l'APK est signée par
    // votre clé privée, que personne d'autre ne possède. Sans eux, elle est signée par la clé de
    // TEST ci-dessous, publique : pratique pour les essais, à éviter pour une étude.
    val privateKey = System.getenv("ACCELEROAP_KEYSTORE")?.takeIf { it.isNotBlank() && file(it).exists() }
    signingConfigs {
        create("test") {
            storeFile = file("acceleroap-test.jks")
            storePassword = "acceleroap"
            keyAlias = "acceleroap"
            keyPassword = "acceleroap"
        }
        if (privateKey != null) create("prive") {
            storeFile = file(privateKey)
            storePassword = System.getenv("ACCELEROAP_KEYSTORE_MDP")
            keyAlias = System.getenv("ACCELEROAP_CLE_ALIAS") ?: "acceleroap"
            keyPassword = System.getenv("ACCELEROAP_CLE_MDP") ?: System.getenv("ACCELEROAP_KEYSTORE_MDP")
        }
    }

    buildTypes {
        debug {
            signingConfig = signingConfigs.getByName("test")
        }
        release {
            // version distribuée : code réduit et optimisé, non débogable
            isMinifyEnabled = true
            isShrinkResources = true
            signingConfig = signingConfigs.getByName(if (privateKey != null) "prive" else "test")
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
    testOptions {
        unitTests {
            isIncludeAndroidResources = true
            all {
                it.systemProperty("robolectric.graphicsMode", "NATIVE")
                it.systemProperty("roborazzi.test.record", "true")
                it.maxHeapSize = "2g"
            }
        }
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
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
    // lecture du code QR, sur l'appareil et hors ligne
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    implementation("androidx.work:work-runtime-ktx:2.9.1")
    debugImplementation("androidx.compose.ui:ui-tooling")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.robolectric:robolectric:4.14.1")
    testImplementation(composeBom)
    testImplementation("androidx.compose.ui:ui-test-junit4")
    debugImplementation("androidx.compose.ui:ui-test-manifest")
    testImplementation("io.github.takahirom.roborazzi:roborazzi:1.32.2")
    testImplementation("io.github.takahirom.roborazzi:roborazzi-compose:1.32.2")
}
