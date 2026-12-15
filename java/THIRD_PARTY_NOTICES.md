# Third-party notices

This Java facade and its shared Chery cloud protocol core retain the repository MIT license.

The standalone JAR includes Kotlin standard library 2.1.20 and JetBrains annotations under the Apache License 2.0. Copyright JetBrains s.r.o. and Kotlin Programming Language contributors. The license copy is included in licenses/APACHE-2.0.txt and under META-INF/chery-sdk/licenses. See the [Kotlin license](https://github.com/JetBrains/kotlin/blob/v2.1.20/license/LICENSE.txt).

It also includes JSON-java org.json:json:20240303. The authors dedicate JSON-java to the public domain. The [original license statement](https://github.com/stleary/JSON-java/blob/20240303/LICENSE) is included in licenses/JSON-JAVA.txt and under META-INF/chery-sdk/licenses.

The ordinary Maven JAR declares these dependencies instead of embedding them. Tests additionally use JUnit 4.13.2 and Hamcrest. Test libraries are not part of the runtime distribution.
