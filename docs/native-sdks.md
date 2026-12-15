# 原生客户端库 0.3.0

以下为原生库首次接入记录。新增 [Java 17+ 云端封装](../java/README.md)，输出独立 JAR 和 Maven 包，复用 JVM 协议核心。当前开发版六端行程支持与方法名见[行程记录](trip-records.md)：奇瑞 NTSP/DTSP 使用 `CheryClient`，智云使用独立 `ZhiyunClient`。

此次新增的是三个可单独集成、直接访问云端接口的原生库，复用现有协议说明，不依赖个人车控服务器：

| 平台 | 目录与产物 | 最低环境 |
|---|---|---|
| Apple | 根目录 Swift Package / `apple/` | Swift 5.9；iOS 15、watchOS 8、macOS 12 |
| Android | `android/`，release AAR | Android API 26；JDK 17；Gradle 8.14 |
| HarmonyOS NEXT | `harmony/`，HAR | API 23 / 6.1.0；DevEco 6.1.1 SDK |

三端实现：手机号密码登录、App refresh token、SDK token 交换与过期检查、会话导入导出/清除、绑定车辆选择、车况、权限、只读路由 allowlist、锁车、解锁、发动机启停、车窗、尾门、实验 raw 控制、精确匹配命令回执、轮询。

基础协议仍是 Android 3.7.4 的已知 NTSP profile。苹果/鸿蒙原生代码沿用该 profile 的请求头和登录字段，**不表示厂商已支持这些第三方客户端**，不代表平台身份认证或设备证明已通过。只支持 `platform=0`；多车必须选 VIN。

三端状态暂以平台 JSON 类型返回，不把未知字段猜成“关闭/正常”。`state` 会验证响应 VIN，`permissions` 从已绑定车辆的 `vehicleTypeId`/`autMethod` 构建参数。

## 控制规则

- 构造、恢复、登录、查询均不会自动控车；应用必须在用户主动操作后调用控制 API。
- `A00079` 只代表请求受理。票据包含 VIN、seq、action、accepted；成功只由对应回执判定。
- 发动机启动带数值 `times`；车窗用字符串 `controlType`。raw API 不允许覆盖 VIN、seq、clientType。
- 解锁、熄火、尾门及 raw 控制要求显式实验开关。其他 raw 参数也只验证已知结构，不表示所有车型支持。
- 网络失败、5xx、无法解析的控制响应转成不确定结果，保留 ticket；业务拒绝与明确 4xx 分开处理。没有应用层自动重发。
- 回执匹配 VIN/seq；`hasAsy=1,result=2` 仍在执行；其他 result 规则见云端协议文档。超时保留票据，不推断车辆未执行。

## 凭证与并发

默认内存 session；没有隐式写文件、同步云端或保存密码。导出 token 数据由宿主应用用 Keychain、Android Keystore、HUKS 等保护。导出只保留既有 SDK 约定的鉴权字段；不要在日志、崩溃上报、剪贴板、Git 中暴露会话。导出的 JSON 不是加密缓存。

Swift actor 与 ArkTS busy gate 拒绝并发顶层操作；Kotlin 同步方法串行化，必须在工作线程使用。不要跨实例竞争刷新同一份持久会话。恢复不会验证 token，直到下一次显式请求。

默认传输只接受 HTTPS 配置，禁止重定向，无应用层命令重试。注入自定义 HTTPTransport 时调用方要保留这些规则。

## 本轮验证与边界

2026-11-28 本地离线验证：

- Swift：真实 CommonCrypto/URLSession SDK 编译，iOS 与 watchOS 通用设备目标均编译成功；11 项 XCTest，通过跨语言 AES/密码/签名向量与模拟 HTTP 契约测试。
- Android：真实 Android Library 编译生成 release AAR；12 项 JVM 单元测试，使用 JCA crypto 与 org.json 测试依赖。
- HarmonyOS：真实 ArkTS 编译器生成 release HAR，并通过独立消费模块的本地依赖安装与编译；Node 转译执行实际 `.ets` 源码并模拟平台加密与 HTTP，核对同一向量与业务契约。**尚未在鸿蒙真机运行原生 cryptoFramework、HTTP 或持久化。**
- 测试包含只读鉴权失败后最多刷新一次、无效参数前置拒绝、VIN/seq 不匹配、受理与执行区别、不确定结果不重发。所有输入为合成数据。

本轮没有真实登录、刷新线上 token、签到或车辆动作，也没有重新部署手机/手表 App。新原生库的真车互通尚未验证；旧版本历史验证不能代替它。

每日签到当前仍为协议文档。蓝牙钥匙、无感进入、NFC/UWB、独立手表授权不包含在本次云端库中。

## 分发

仓库根目录 Package.swift 可直接供 Xcode 添加远程 Swift Package；Android 可本地子项目、AAR 或本机 Maven；HarmonyOS 可源码 HAR 或本地 HAR 依赖。当前没有 Maven Central / OHPM 公共注册表发布。

构建产物与本机 SDK 路径不进入 Git。GitHub Actions 执行 Swift、Android、ArkTS 模拟契约和原有三语言测试；鸿蒙原生编译需要本地 DevEco SDK，未在公共 CI 假称已验证。
