# 行程记录与油耗

当前私有仓库开发版已在六端补齐智云历史行程和奇瑞 NTSP 行程分流。没有新增发布标签；集成时使用包含本次实现的源码，不将旧版本号当作已含这些方法。

| 客户端 | 平台 | 已封装的只读范围 |
| --- | --- | --- |
| CheryClient | NTSP，platform=0 | 记录设置、周列表、最近行程、最近行程详情 |
| CheryClient | DTSP，platform=1 | 原有记录设置、最近行程、最近行程详情；Go 另有单日查询 |
| ZhiyunClient | 独立智云会话 | 按日期分组的历史行程、每段行程与轨迹点 |

只在调用方显式查询时联网，不自动开启记录或定位、不删除轨迹。车辆必须来自当前账号的最新车辆列表，并且目标唯一；不跨账号或协议回退。奇瑞多车账号必须指定 VIN；智云始终要求明确 VIN。

## 奇瑞 NTSP / DTSP

| 查询 | Python | Go | Swift / PHP / Kotlin / ArkTS |
|---|---|---|---|
| 记录设置 | trip_record_state | TripRecordState | tripRecordState |
| 周列表（仅 NTSP） | trip_records | TripRecords | tripRecords |
| 最近行程摘要 | last_trip | LastTrip | lastTrip |
| 最近行程详情 | last_trip_detail | LastTripDetail | lastTripDetail |

三个既有入口按车辆平台分流；新增周列表明确仅支持 NTSP。STSP/未知平台报不支持，不尝试其他平台的路径。

| 查询 | NTSP POST 路径 | DTSP POST 路径 |
| --- | --- | --- |
| 记录设置 | `/asd/v1/vehicle/drive/record/state` | `/cheryAppData/vehicleTripRecord/switchData` |
| 周列表 | `/asd/v1/vehicle/drive/record` | 未封装，不猜测路径 |
| 最近行程 | `/asd/v1/vehicle/drive/record/last` | `/cheryAppData/vehicleTripRecord/lastTime` |
| 最近详情 | `/asd/v1/vehicle/drive/record/last/detail` | `/cheryAppData/vehicleTripRecord/lastTimeDetailed` |

NTSP body 只有当前选定 VIN，使用当前 NTSP token/userId，不要求 DTSP 身份。DTSP 保留原签名、路径和请求体，只有 switchData 另传当前登录态的 dtspUserId，调用方不能覆盖身份。契约见[奇瑞行程分流](chery-trip-contract.md)。

返回解包后的原始 JSON，不统一单位或坐标系。NTSP 周列表本次实测使用 `dataList`；不要套用智云的 `dateList`。空数组、空对象、null 保留原值，不把业务错误包装成成功空列表。最近摘要已观察字段：consumeTime、distance、consumeTimeSum、distanceSum。详情已观察字段：startTime、endTime、distance、mileage、points（lon/lat）；并非每个响应都具备全部字段。轨迹与起止时间属于敏感数据，库不自动记录响应。

```python
settings = client.trip_record_state(vin)
week = client.trip_records(vin)  # 仅 NTSP；周列表在原始 dataList 中
summary = client.last_trip(vin)
detail = client.last_trip_detail(vin)
points = detail.get('points', []) if isinstance(detail, dict) else []
```

Swift：`try await client.lastTripDetail(vin: selectedVIN)`；Go：`client.LastTripDetail(ctx, selectedVIN)`；PHP：`$client->lastTripDetail($vin)`；Kotlin：`client.lastTripDetail(vin)`；ArkTS：`await client.lastTripDetail(vin)`。各端其他两个方法同表。同步 SDK 请在后台执行网络调用。

2026-12-12 用当前账号绑定的 NTSP 车辆实际调用四个新分流方法，均返回 HTTP200、业务码000000；当时周列表为 `dataList: []`，最近详情的 points 也为空。记录设置返回 switchState=0、positionSwitchState字符串0；本次仅读取，没有修改开关。空结果只说明这次查询未取到记录，不能推导没有全部历史或没有权限。

此前 DTSP 三个 Python 公共方法曾取得行程详情及64个点；这属于历史验证。其余五端本次完成合成 HTTP 测试，不将构建成功等同于各车型实测。NTSP 指定日期和删除接口本次未新增。

## 智云历史行程

六端使用独立 `ZhiyunClient`，不能混入奇瑞 App/NTSP token。方法先发送900核对当前账号的唯一车辆，再发973，data 为 `{vin, searchDateId}`。首次查询用空字符串；非空 searchDateId 是原厂不透明游标，SDK 不把它当作日期、不生成下一页、不自动翻页。

| 平台 | 调用 |
| --- | --- |
| Python | `zhiyun.trip_records(vin, search_date_id='')` |
| Go | `zhiyun.TripRecords(ctx, vin, "")` |
| Swift | `try await zhiyun.tripRecords(vin: vin, searchDateId: "")` |
| PHP | `$zhiyun->tripRecords($vin, '')` |
| Kotlin | `zhiyun.tripRecords(vin, "")` |
| ArkTS | `await zhiyun.tripRecords(vin, '')` |

返回原始 data 对象，结构为 `dateList[] → list[] → points[]`。日分组还可含 date/curDate；行程可含 startTime/endTime/mileage/distance。缺失或 null 的可选 list 保留原值。字段类型、坐标及未知字段不改写；例如 distance 不能直接当作里程，实测及原厂样例可能含时长。

```python
data = zhiyun.trip_records(selected_vin)
for day in data['dateList']:
    for trip in day.get('list') or []:
        # 按原始 startTime/endTime 展示；不在日志中输出 points。
        render_trip(trip)
```

车辆列表的 `dateList: []` 只是该列表的元数据，不能替代973查询。也不能根据 is_tracks_open、车况 tripSwitchStatus 或未知角色权限值隐藏入口。服务端0204仍是业务错误，0406按原逻辑清理失效会话；协议坏形报错，不伪造空列表。完整规则见[智云行程契约](zhiyun-trip-contract.md)。

2026-12-12 使用用户提供的正常智云会话和当前绑定车辆做一次只读900/973查询，返回7个日期、11段行程、1318个点。未开启记录、未开定位、未控车。六端共享合成向量覆盖当前绑定、空数据、坏形、原始值、业务错误和不重试；其他五端未独立联网读取实车。

## 显示层接入

显示层应根据已选择的账号协议创建对应 client，奇瑞再按车辆平台自动分流。请求成功但列表为空、业务拒绝、协议错误和网络失败应分别显示。刷新车况或车辆列表不会自动查询行程；“行程记录”入口需要显式调用上表方法。智云读取 `dateList`，奇瑞 NTSP 周列表读取 `dataList`；不能用一种 JSON 路径解析所有协议。

## 行程角色权限

六端 `vehicleProfile`（Python `vehicle_profile`）新增三个三态字段：

| 字段 | 奇瑞权限ID | 原App名称 |
|---|---|---|
| trip_view_authorized | 105 | myTrip，行程入口 |
| trip_management_authorized | 40301 | carManagerTripRecord，车辆管理行程记录 |
| trip_settings_authorized | 40704 | settingTripRecord，记录设置 |

将同一账号、同一VIN的 `permissions(vin)` 结果传给 profile。明确出现且唯一的对应ID返回true；已识别的旧式权限列表（platform=0或207家族明确出现）有效且非空但缺少该ID时返回false；空列表、缺失、重复目标、未确认的列表结构保留null。DTSP使用另一套映射时，不根据缺失ID推断拒绝。智云未验证这些ID的含义，三个字段均返回null。

这些值表示原App角色功能授权，不是记录开关，也不证明有历史数据或本次调用一定成功。switchState、positionSwitchState仍通过tripRecordState读取。不要因为null隐藏所有行程功能；允许只读查询并处理服务器拒绝。

本轮已观察到DTSP车辆行程接口成功、权限接口却返回空列表，因此这类情况三项均为null，不会因查询成功自动改为true。字段没有根据车主/授权账号身份猜值，也不会自动禁止或执行查询。

## 油耗与油量

原始车况已经透传 `averageFuel`（平均油耗）和 `oilSurplus`（剩余油量百分比）。它们不是同一指标，不能互相替代。油耗尚无统一的单独对象或 summary 字段，也没有每次行程耗油量的计算。缺失字段保持缺失，不当成0，不根据累计距离猜测油耗。

Python：`client.state(vin).values.get('averageFuel')`；Swift：`try await client.state(vin: vin)` 返回 JSON 的 averageFuel；Go：`state.Values["averageFuel"]`；PHP：`$state->values['averageFuel'] ?? null`；Kotlin：车况 JSONObject 的 opt("averageFuel")；ArkTS：原始车况对象的 averageFuel。

本轮该 DTSP 车辆实际返回 averageFuel字符串8.6、oilSurplus字符串14。SDK保留原值，本次未验证油耗单位或针对各车型做数值转换。智云仍通过原始 vehicleState 返回字段；既有 normalizeZhiyunState 不新增油耗字段。

## Go 单日查询与记录开关

Go 新增两个显式方法，仅用于当前账号车辆列表内的 DTSP 车辆（platform=1）：

```go
day, err := client.OneDayTrips(ctx, selectedVIN, "2026-12-12")
// 只在用户明确操作时调用：1 开启记录，0 关闭记录。
result, err := client.SwitchOperate(ctx, selectedVIN, 1)
```

`OneDayTrips` 调用 `/cheryAppData/vehicleTripRecord/oneDay`，请求体为所选 VIN 与 `searchDate`。日期必须是有效的 `yyyy-MM-dd`；不完整日期或不存在的日期在联网前报错。

`SwitchOperate` 是主动写操作，调用 `/cheryAppData/vehicleTripRecord/switchOperate`，传入 VIN、当前登录态的 `dtspUserId` 和整数 `switchState`（仅 0/1）。它不是权限查询；只读方法不会隐式调用它，也不会自动开启记录或位置开关。服务端错误原样返回，响应丢失时不自动重发，应先读取 `TripRecordState` 核对状态。

两个方法返回服务端原始 JSON，不推断轨迹单位、坐标系或是否已经保存历史记录。本次通过离线合成 transport 校验正常请求、日期与开关非法输入、身份和单次发送；尚未以真实账号验收这两个新增路由。其他五端未新增同名方法。
