English | [简体中文](README.md)

# Chery Cloud SDK / Chery Cloud Vehicle SDK

An unofficial cloud protocol SDK for Chery Automobile, Zhiyun Interconnect, Chery QQ, and Jetour, offering **six-platform implementations: Python, Go, PHP, Swift, Kotlin, and ArkTS**. The current public version is **v0.17.4**.

Added a [Java 17+ standalone JAR wrapper](java/README.md) and an [MCP / Agent adapter](mcp/README.md). MCP is read-only by default, and local configuration can enable vehicle control; neither includes the Bluetooth key. The current main branch synchronizes Zhiyun and Chery NTSP trip queries and the DTSP air-conditioning off parameter fix, retains the existing version identifier, and no new tag was created this time.

This release adds Jetour NTSP normal vehicle control password verification, in-memory credentials, three fixed controls, and full catalog invocation: the six platforms cover 53 actions and 47 paths, including untested features. Existing STSP calls remain compatible. For usage, see [Jetour NTSP Integration](docs/jetour-ntsp.md); for validation scope and known issues such as shutdown A08980 and power semantics, see [v0.17.4 Notes](docs/release-v0.17.4.md).

Many hands make light work. Contributions to extend protocols, fix issues, and improve documentation are welcome. If this project is helpful to you, please click **⭐ Star** so more people who need it can find it.

## Public Scope

This repository publishes login authentication, captcha handling, vehicle discovery, vehicle status queries, permissions and model capabilities, cloud vehicle control, and related protocol documentation. It covers NTSP, DTSP, STSP, Zhiyun Interconnect, Chery QQ, and Jetour; for specific interfaces, account roles, and model differences, refer to the respective protocol documentation.

**The Bluetooth key is outside the public scope of this repository**: it does not include key issuance, device registration, key retrieval, pairing algorithms, near-field authentication, Bluetooth connection implementation, experimental Apps, or historical materials. The cloud-returned "whether a Bluetooth key is supported" capability field is only used to describe vehicle configuration and does not provide a key implementation.

This repository uses an independent, clean Git history. It does not contain commits, branches, tags, or release attachments from the private development repository, nor does it contain complete phone/watch Apps, original manufacturer software, decompilation artifacts, personal login states, or real vehicle data.

## Features and Protocol Documentation

| Feature | Description |
| --- | --- |
| Login and Captcha | Password/SMS login, image captcha, slider interaction, and protocol adaptation; see [SMS Login](docs/sms-login.md), [Slider Captcha](docs/slider-captcha.md), [Protocol-only Captcha](docs/browserless-captcha.md) |
| Vehicles and Permissions | Vehicle list, account roles, control permissions, and model capability evidence; see [Permissions and Vehicle Capabilities](docs/vehicle-capabilities.md) |
| Vehicle State | Raw and normalized fields such as fuel level, battery level, range, mileage, doors and windows; see [Vehicle State JSON Chinese Reference](docs/vehicle-state-fields-zh.md) |
| Tire Pressure and Battery | Tire pressure, tire temperature, alerts, and 12V battery status; see [Vehicle Health Status](docs/vehicle-health.md) |
| Cloud Vehicle Control | Door locks, windows, air conditioning, engine, and vehicle finder; seats, sunroof, tailgate, charging, and others vary by protocol and model capability; see [Control Catalog](docs/vehicle-controls.md), [DTSP Air-conditioning Off](docs/dtsp.md#关闭空调), [STSP Common Controls](docs/stsp.md), [STSP Advanced Features](docs/stsp-features.md) |
| Execution Receipts | Distinguish accepted, in progress, succeeded, failed, and unknown results, and preserve server error descriptions; see [Receipt Error Messages](docs/control-result-messages.md) |
| Zhiyun Interconnect | Independent login state, device verification, vehicle status, control, and normalized responses; see [Zhiyun Integration](docs/zhiyun.md), [Zhiyun Response Specification](docs/zhiyun-responses.md) |
| Chery QQ | Login, owner vehicle discovery, explicit VIN, control, and scheduled charging; see [QQ Login](docs/qq-login.md), [Vehicle Discovery](docs/qq-vehicles.md), [Vehicle Control](docs/qq-controls.md), [Charging](docs/qq-charging.md) |
| Jetour | SDK session, bound and shared vehicle lists, vehicle status, and permission queries; see [Jetour STSP Integration](docs/jetour-stsp.md) |
| Jetour | Existing STSP controls, NTSP vehicle status / password verification / full catalog of 53 actions and receipts; see [NTSP Integration](docs/jetour-ntsp.md), [STSP Integration](docs/jetour-stsp.md) |
| Trips and Energy Consumption | Zhiyun trip history, Chery NTSP weekly lists and recent trips, DTSP recent trips and recording settings, fuel consumption fields, and hybrid battery level; see [Trips and Fuel Consumption](docs/trip-records.md), [Battery and Range](docs/vehicle-energy.md) |

Some features only have static analysis or offline testing and have not yet completed real-vehicle testing for the corresponding model. The existence of a function does not mean the vehicle has that hardware, and unknown permissions do not mean absence of permissions. Server interfaces and risk controls may change; redacted issue reports and fixes are welcome.

## Six-Platform Integration

| Directory | Purpose |
| --- | --- |
| [python](python/) | Python 3.10+ client, CLI, macOS Keychain / encrypted cache |
| [go](go/) | Go client, injectable HTTP transport, encrypted cache |
| [php](php/) | PHP 8.1+, requires curl, json, openssl |
| [apple](apple/) | Swift Package, supports iOS, watchOS, macOS |
| [android](android/) | Kotlin Android Library / AAR |
| [harmony](harmony/) | ArkTS HarmonyOS NEXT / HAR source |
| [java](java/) | Java 17+ API, local Maven repository, and standalone JAR |
| [mcp](mcp/) | Local stdio MCP, Agent tool adapter, and offline demo |
| [services/captcha](services/captcha/) | Optional captcha protocol helper service and container example |
| [protocol](protocol/) | Shared protocol configuration, control catalog, and synthetic contract vectors |

```bash
git clone https://github.com/q10283245/chery-cloud-sdk.git
cd chery-cloud-sdk
python3 -m pip install ./python
chery-sdk --help
```

Explicit Python login and read-only queries:

```bash
chery-sdk sms-send
chery-sdk login-sms
chery-sdk vehicles
chery-sdk state
chery-sdk permissions
```

For password login, use `chery-sdk login`. Multi-vehicle accounts require explicitly selecting a vehicle. Captcha steps must be completed according to the actual server requirements; the examples do not automatically send vehicle control commands.

The Go module is `github.com/q10283245/chery-cloud-sdk/go`, and you can use `go get github.com/q10283245/chery-cloud-sdk/go@v0.17.0`. The Swift Package product name remains `CheryVehicleSDK`. For package names, builds, and examples for the other platforms, see their respective READMEs and [Native SDK Documentation](docs/native-sdks.md). Distribution is currently source-based, with no claim of publication on PyPI, Packagist, Maven Central, or OHPM.

## Usage and Licensing Boundaries

- This project is not affiliated with Chery officially and is only for accounts and vehicles that you own or are legally authorized to use.
- `accepted` only indicates acceptance; use the original request's ticket/seq to query the final receipt. Do not blindly resend commands when a timeout occurs or the network result is uncertain.
- Vehicle status is usually a timestamped cloud snapshot; a successful API call does not mean the vehicle was just refreshed.
- Controls such as the engine, door locks, windows, and air conditioning actually affect the vehicle; callers should choose operations based on the actual environment and vehicle capabilities.
- MIT only covers the independent implementations and documentation that we have the right to license. **It does not grant any rights to Chery interfaces, data, trademarks, or original manufacturer software, nor does it represent obtaining Chery's commercial use authorization.** Whether a specific use is permitted by the service provider must be checked separately against their rules and corresponding authorization.

Fixed protocol parameters required for interoperability are provided with the source code. They are not personal account credentials or vehicle keys and cannot replace login and vehicle authorization. Do not disclose passwords, tokens, full VINs, device identifiers, locations, keys, or real server responses in Issues, PRs, screenshots, or logs; see [Privacy and Issue Reporting](SECURITY.md).

## Contributing Together

We hope this SDK can help everyone learn and adapt their own vehicles, and we also hope improvements return to the community. **Please do not repackage and resell the original project or simply renamed versions, and do not present free source code as an official paid service.**

This is a community initiative and will not add commercial or redistribution restrictions beyond MIT. Stars, PRs, documentation fixes, and redacted model validation feedback are all welcome; none of these is a condition for accessing features.

When submitting an issue, please state the SDK version, language, protocol, redacted error code, and expected versus actual results. When submitting a fix, please attach synthetic tests and indicate the respective scope of static analysis, offline verification, and real-vehicle verification; see [Contribution Guidelines](CONTRIBUTING.md) for details.

## Offline Verification

```bash
python3 tools/check_release.py
(cd python && python3 -m unittest discover -s tests -v)
(cd go && go test ./... && go vet ./...)
(cd php && php tests/run.php)
swift test
(cd android && gradle testReleaseUnitTest assembleRelease)
(cd harmony/tests && npm ci --ignore-scripts && npm test)
```

Tests use synthetic data and simulated HTTP, do not require real accounts, and do not perform vehicle operations. CI likewise does not configure vehicle credentials. For historical validation and this release's results, see [Validation Records](docs/validation.md).

## Voluntary Donations

If you wish, you can also support subsequent protocol adaptation and test maintenance. Donations are completely voluntary, do not unlock features, and do not represent a purchase of services or a promise of vehicle compatibility.

<a href="assets/sponsor/wechat.jpg"><img src="assets/sponsor/wechat.jpg" width="230" alt="WeChat voluntary donation"></a>
<a href="assets/sponsor/alipay.jpg"><img src="assets/sponsor/alipay.jpg" width="230" alt="Alipay voluntary donation"></a>

## License

[MIT](LICENSE). Use, modification, distribution, and commercial use are permitted, provided copyright and license notices are retained in accordance with the license. Third-party dependencies are subject to their respective licenses; this license does not replace the service provider's authorization for interface access and use.
