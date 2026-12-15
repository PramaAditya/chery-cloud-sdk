# Java / JVM SDK

Java 17+ 的同步云端客户端，包名为 `io.github.cheryvehiclesdk.javaapi`。覆盖奇瑞 NTSP、DTSP、STSP、奇瑞 QQ、智云互联及捷途。提供普通 Java 方法、`Duration`、函数式 HTTP 接口和提交前回调。

Java API 复用仓库中已维护的 Kotlin 云端协议核心。构建时移除 Android 资源入口和 UI，再把核心放入独立命名空间。运行时依赖 Kotlin 标准库和 JSON-java，普通 Maven 包会声明依赖，`standalone.jar` 已包含依赖。调用方只需编写 Java，无需 Android SDK 或个人车控服务器。Kotlin 与 Java 的互操作规则见[官方说明](https://kotlinlang.org/docs/java-to-kotlin-interop.html)。

## 构建和产物

在仓库根目录使用 JDK 17+、Gradle 8.14 和 Python 3 构建。

```sh
gradle -p java test distributionZip
python3 tools/verify_java_package.py
gradle -p java publishToMavenLocal
```

`java/build/distributions/chery-vehicle-sdk-java-0.17.3.zip` 内包含标准 JAR、包含运行时依赖的 `standalone.jar`、源码 JAR、Javadoc JAR、Maven POM、示例和许可说明。Java 模块的独立版本为 `0.17.3`，包含当前源码的 DTSP 空调关闭修复。它是新增 Java 交付物，不代表其他端已重新发布版本。

发布到本机 Maven 后可这样引用。远程 Maven 注册表尚未发布这个坐标。

```xml
<dependency>
  <groupId>io.github.q10283245</groupId>
  <artifactId>chery-vehicle-sdk-java</artifactId>
  <version>0.17.3</version>
</dependency>
```

Gradle 消费端需配置 `mavenLocal()` 并添加 `implementation("io.github.q10283245:chery-vehicle-sdk-java:0.17.3")`。只复制文件集成时使用 `standalone.jar` 即可。不要同时把 Android AAR、标准 JAR 和 standalone JAR 都加入同一模块。

### Maven Central 发布准备

Central 使用独立命名空间 `io.github.q10283245`，与 Git 仓库的推送权限分开。发布前须完成 Central 账号认证、命名空间验证和 PGP 公钥分发，见 [Central 要求](https://central.sonatype.org/publish/requirements/)及[发布 API](https://central.sonatype.org/publish/publish-portal-api/)。账号 token 和签名私钥不得加入源码或分发包。

```sh
gradle -p java test distributionZip
# 本地元数据、布局和校验和检查；此包没有签名，不能上传。
python3 tools/prepare_maven_central.py --unsigned --output /tmp/central-check.zip
# 提供自己的完整公钥指纹，GnuPG 在本地签名。每次使用新的输出文件名。
python3 tools/prepare_maven_central.py --signing-key FULL_PUBLIC_FINGERPRINT \
    --output /tmp/chery-java-central.zip
```

非交互签名可使用 `--gpg-home` 选择本机密钥目录，并用 `--passphrase-env` 指定存放口令的环境变量名称。脚本不会上传，也不会读取 Central token；只打包标准 JAR、源码、Javadoc、POM、逐文件签名与校验和，不上传含依赖的 standalone JAR。上传后需确认 Central 状态为 `PUBLISHED`，上传成功或验证通过不等于已经发布。同一 Maven 坐标版本不能覆盖。

解压分发包后，可用下面的纯 Java 源文件示例检查 JAR。该示例只调用内存模拟传输，不联网。

```sh
java -cp lib/chery-vehicle-sdk-java-0.17.3-standalone.jar examples/OfflineSmokeTest.java
```

## 奇瑞汽车与 QQ

下面的 `phoneFromUser`、`codeFromUser`、`selectedVin` 和 `proofFromManualVerification` 均由宿主提供。

```java
import io.github.cheryvehiclesdk.javaapi.*;
import java.time.Duration;
import org.json.JSONObject;

SdkOptions options = SdkOptions.builder()
    .timeout(Duration.ofSeconds(20))
    .beforeSubmit(ticket -> encryptedJournal.save(ticket.toJson()))
    .build();

try (CheryClient client = new CheryClient(options)) {
    // 首次由宿主生成并保存稳定设备 ID，再恢复到客户端。
    client.importSession(Session.withDeviceId(stableDeviceId));
    client.sendSmsCode(phoneFromUser, proofFromManualVerification);
    client.loginSms(phoneFromUser, codeFromUser);
    encryptedSessionStore.save(client.exportSession().toJson());

    var cars = client.vehicles();
    JSONObject state = client.state(selectedVin);
    JSONObject energy = VehicleData.energy(state);
    Object permissions = client.permissions(selectedVin);

    // 在用户明确点击关闭空调之后调用。
    CommandTicket ticket = client.controls().air(
        new JSONObject().put("airControlType", "0"), selectedVin, true);
    CommandResult result = client.waitForCommand(ticket);
}
```

密码登录使用 `login(phone, password)`。恢复会话使用 `importSession(Session.fromJson(savedJson))`。多车时始终选择当前账号列表里的 VIN。车况 `state(vin)` 自动按车辆 `platform` 分流，支持 `tripRecordState`、`tripRecords`、`lastTrip`、`lastTripDetail` 的范围见[行程文档](../docs/trip-records.md)。

QQ 使用同一个 `CheryClient` 的独立登录入口。

```java
String imageBase64 = client.qqImageChallenge(phoneFromUser);
// 宿主展示图片，用户输入答案后发短信。
client.sendQQSMS(phoneFromUser, imageAnswerFromUser);
client.loginQQSMS(phoneFromUser, smsCodeFromUser);
var cars = client.qqVehicles();
JSONObject state = client.readNtspState(selectedVin);
```

QQ 的共享账号车辆列表可能为空，应由宿主保存用户有权使用的 VIN。提供 `qqControl`、`qqChargeSchedule`、`setQQChargeSchedule` 和 `controlQQCharging`，沿用[QQ 控制合约](../docs/qq-controls.md)。

## 智云互联

```java
ZhiyunClient zhiyun = new ZhiyunClient(ZhiyunSession.withDeviceId(stableDeviceId));
zhiyun.sendLoginCode(phoneFromUser);
zhiyun.login(phoneFromUser, smsCodeFromUser);
// 要求设备验证时，再由用户明确触发 sendDeviceCode / verifyDevice。
var cars = zhiyun.vehicles();
JSONObject state = zhiyun.normalizedState(selectedVin);
JSONObject trips = zhiyun.tripRecords(selectedVin);

ZhiyunTicket ticket = zhiyun.submit(
    ZhiyunCommand.of("lock"), selectedVin, "native_passwordless", null);
ZhiyunReceipt receipt = zhiyun.waitForCommand(ticket);
```

需要车控密码时，按本车实际流程使用 `numeric_pin` 并传入用户密码。智云保留自身未决指令机制，使用 `outstandingTicket()`、`restoreTicket()` 和 `commandResult()`。只有用户实际核实车辆后才能调用 `acknowledgeVehicleChecked()`。`BeforeSubmit` 针对奇瑞及捷途，给智云配置该回调会明确拒绝。

## 捷途

```java
JetourAccountClient account = new JetourAccountClient(stableDeviceId);
account.sendSMS(phoneFromUser);
JetourSession session = account.loginSMS(phoneFromUser, smsCodeFromUser);

try (JetourClient jetour = JetourClient.fromSession(session, options)) {
    var cars = jetour.vehicles();
    JSONObject state = jetour.state(selectedVin);
    // NTSP platform=0 使用当前车辆的正常车控密码校验。
    jetour.verifyNTSPControlPassword(selectedVin, controlPasswordFromUser);
    CommandTicket ticket = jetour.submitNTSPCommand(selectedVin, "air",
        new JSONObject().put("airControlType", "0"));
    CommandResult result = jetour.waitForCommand(ticket);
}
```

`JetourAccountClient` 默认使用现有 App 登录流程。库的实现语言是 Java，不会据此自动选择历史的 `java` 登录协议。STSP platform=2 继续使用 `submitControl`、`submitFeature`、`submitCommand` 并显式给出 `modelCode` 和本车要求的 `pcode`。NTSP 的 53 项命名入口为 `ntspControls()`，不覆盖 STSP 提交方法。详见[捷途 NTSP](../docs/jetour-ntsp.md)和[STSP](../docs/jetour-stsp.md)。

## 验证码、状态、错误和回执

手机端手动滑块完成后的结果可作为 `JSONObject` 传给短信接口。还提供 `SliderSession` 的验证来源、过期、手机号绑定和一次性消费逻辑。JVM 库不创建 Android 弹窗，桌面或 Web 宿主负责展示人工验证界面并转交结果，见[验证码合约](../docs/slider-captcha.md)。

`VehicleData` 提供电量和续航、胎压告警、12V 电瓶、动力类型及车辆能力解析。能力和权限中的未知值仍为 `null`，JSON 原始未知字段保留。`ControlAPI.catalog()` 和 53 个命名方法取自同一份控制目录。接口存在不能证明本车具有对应硬件。

```java
try {
    CommandResult result = client.commandResult(originalTicket);
} catch (SdkException error) {
    String kind = error.getKind();
    String code = error.getCode();
    String serverMessage = error.getServerMessage();
    CommandTicket pending = error.getTicket();
    // uncertain / timeout 保留原 ticket 并继续查原回执，不自动重发。
}
```

`CommandTicket.accepted()` 表示已受理，`CommandResult.succeeded()` 才表示原指令回执成功。业务拒绝原样保留代码，已提供的业务说明通过 `getServerMessage()` 返回。DTSP 业务 401 保留参数错误提示，与 HTTP 401 的认证错误区分。构造、恢复、查询均不自动控车。

默认 HTTPS 传输禁用重定向、缓存和应用层命令重试。自定义 `HTTPTransport` 也应遵守这些约束。同步调用放在工作线程，导出会话与票据由宿主加密存储，默认 `toString()` 不输出 token 或完整车辆标识。

## 验证范围

测试通过 Java API 执行 DTSP 参数补全、业务 401 与 HTTP 401 区分、提交前落盘失败阻断、网络中断后的原票据查询、QQ 人工图片验证码登录、捷途登录和完整 NTSP 控制目录、智云行程等流程。构建同时将既有 Kotlin 云端协议测试放在 JVM 下运行。所有网络均由测试传输替代，未新增实车操作。

Java 最低字节码目标为 17。实际本机测试运行于 JDK 21，CI 配置使用 JDK 17。六端之前的实车结果属于共享协议的历史证据，不能替代这个新 JAR 的独立实车验证。源码生成器会核对共享核心清单，新增平台依赖或核心文件时需要复核，避免把 Android UI 引入 JAR。

蓝牙钥匙仍保持独立私有交付，本 Java 模块只封装云端接口。
