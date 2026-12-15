import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    `java-library`
    id("org.jetbrains.kotlin.jvm") version "2.1.20"
    `maven-publish`
}

group = "io.github.q10283245"
version = file("VERSION").readText().trim()
repositories { mavenCentral() }

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
    withSourcesJar()
    withJavadocJar()
}
kotlin { compilerOptions { jvmTarget = JvmTarget.JVM_17 } }
tasks.withType<JavaCompile>().configureEach {
    options.release = 17
    options.encoding = "UTF-8"
}

val generateCore by tasks.registering(Exec::class) {
    workingDir(rootDir.parentFile)
    commandLine("python3", "tools/generate_java_core.py")
    inputs.dir("../android/src/main/kotlin")
    inputs.dir("../android/src/test/kotlin")
    inputs.file("../tools/generate_java_core.py")
    outputs.dir(layout.buildDirectory.dir("generated/core"))
}
val checkJavaControls by tasks.registering(Exec::class) {
    workingDir(rootDir.parentFile)
    commandLine("python3", "tools/generate_java_controls.py", "--check")
    inputs.file("../protocol/controls.json")
    inputs.file("../tools/generate_java_controls.py")
    inputs.file("src/main/java/io/github/cheryvehiclesdk/javaapi/ControlAPI.java")
}
sourceSets {
    main {
        kotlin.srcDir(layout.buildDirectory.dir("generated/core/main"))
        resources.srcDir("../android/src/main/assets")
    }
    test {
        kotlin.srcDir(layout.buildDirectory.dir("generated/core/test"))
        resources.srcDir("../android/src/test/resources")
    }
}
tasks.named("compileKotlin") { dependsOn(generateCore) }
tasks.named("compileJava") { dependsOn(checkJavaControls) }
tasks.named("compileTestKotlin") { dependsOn(generateCore) }
tasks.named("sourcesJar") { dependsOn(generateCore) }
tasks.processResources {
    dependsOn(generateCore)
    from(layout.buildDirectory.file("generated/core/source-inventory.json")) {
        into("META-INF/chery-sdk")
    }
}
tasks.test {
    // Original protocol tests use paths relative to the Android module.
    workingDir(rootDir.parentFile.resolve("android"))
    useJUnit()
    maxParallelForks = 2
}
tasks.javadoc {
    options.encoding = "UTF-8"
    (options as StandardJavadocDocletOptions).addStringOption("Xdoclint:none", "-quiet")
}
tasks.withType<Jar>().configureEach {
    from("../LICENSE") { into("META-INF/chery-sdk") }
    from("THIRD_PARTY_NOTICES.md") { into("META-INF/chery-sdk") }
    from("licenses") { into("META-INF/chery-sdk/licenses") }
}
dependencies {
    api("org.json:json:20240303")
    implementation(kotlin("stdlib"))
    testImplementation("junit:junit:4.13.2")
}

val standaloneJar by tasks.registering(Jar::class) {
    dependsOn(tasks.classes)
    archiveClassifier = "standalone"
    duplicatesStrategy = DuplicatesStrategy.EXCLUDE
    from(sourceSets.main.get().output)
    from({ configurations.runtimeClasspath.get().map { if (it.isDirectory) it else zipTree(it) } })
    exclude("META-INF/*.SF", "META-INF/*.RSA", "META-INF/*.DSA", "module-info.class")
}
publishing {
    publications {
        create<MavenPublication>("mavenJava") {
            from(components["java"])
            artifactId = "chery-vehicle-sdk-java"
            pom {
                name = "Chery Vehicle SDK for Java"
                description = "Java 17 facade for Chery, Zhiyun, QQ and Jetour cloud protocols"
                url = "https://github.com/q10283245/chery-cloud-sdk"
                licenses { license { name = "MIT"; url = "https://opensource.org/licenses/MIT" } }
                developers {
                    developer {
                        id = "q10283245"
                        name = "q10283245"
                        url = "https://github.com/q10283245"
                    }
                }
                scm {
                    connection = "scm:git:https://github.com/q10283245/chery-cloud-sdk.git"
                    developerConnection = "scm:git:ssh://git@github.com/q10283245/chery-cloud-sdk.git"
                    url = "https://github.com/q10283245/chery-cloud-sdk"
                }
            }
        }
    }
}
val distributionZip by tasks.registering(Zip::class) {
    dependsOn(tasks.jar, tasks.named("sourcesJar"), tasks.named("javadocJar"), standaloneJar,
        tasks.named("generatePomFileForMavenJavaPublication"))
    archiveBaseName = "chery-vehicle-sdk-java"
    destinationDirectory = layout.buildDirectory.dir("distributions")
    into("lib") { from(tasks.jar, tasks.named("sourcesJar"), tasks.named("javadocJar"), standaloneJar) }
    from(layout.buildDirectory.file("publications/mavenJava/pom-default.xml")) { into("lib"); rename { "chery-vehicle-sdk-java-${project.version}.pom" } }
    from("README.md", "THIRD_PARTY_NOTICES.md", "../LICENSE")
    from("licenses") { into("licenses") }
    from("examples") { into("examples") }
}
