# 智云只读行程契约

本次给六端 ZhiyunClient 新增 `trip_records(vin, search_date_id='')` / `TripRecords(ctx,vin,searchDateId)` / `tripRecords(vin,searchDateId='')`。构造、恢复不查询；只有宿主显式调用时读取。

1. 在任何 HTTP 前校验 VIN：17位大写ASCII `[A-HJ-NPR-Z0-9]`，不纠正大小写或默认选车。searchDateId必须为字符串，允许空串；非空仅ASCII33..126，最多128字节。它是原厂游标/标识，不当作任意日期字段、不猜格式。
2. 沿用当前智云 globalId 正常会话、原 endpoint/version/businessId/nonce与超时。先用已有 service900 当前车辆列表，目标VIN必须恰好出现一次，再读service973。缺车/重复车时不发973，不跨账号或协议回退。
3. 正常请求data仅 `{vin:当前选定VIN,searchDateId:显式值或空串}`。不看车辆列表内空dateList、不把is_tracks_open或车况tripSwitchStatus当成读权限前置条件。真实样本这些值看似不一致时，973仍返回7个日期、11段行程、1318轨迹点。
4. 只返回解码后的data对象，须有dateList数组；每一项须为对象。保留dateList[].list[]及其中points/未知字段的原值，不改坐标、不做公里/时长互换，也不输出日志。内层可选list缺失/null允许；存在则必须数组，其内各trip为对象。points若存在/null不在此猜测枚举或改写，原样保留。拒绝顶层数组/缺dateList/畸形day/list，不把协议错误变成空列表。
5. 沿用原有业务错误类型，保留resultCode/resultMsg；非0200（含0204）不伪造成成功空数据。0406正常清失效session，不自动登录/重试。传输、HTTP或JSON错误不重试。正常一次调用只有900+973，不调用任何控车、开启记录或定位的服务。
6. 此方法不缓存轨迹，不把凭证/globalId写入返回对象或导出行程文件；原始轨迹是敏感业务数据，宿主自行决定显示和保存。清空数据不是默认成功；dateList=[]的真实0200响应可返回原样。

依据：原厂 TravelRecordsActivity.java:363 初次调用 net973(new DataReq973(vin,""))；DataReq973声明vin/searchDateId；assistant/d/a.java:1148-1152发service973。2026-12-12对用户指定智云车辆做一次900确认和973只读实测成功，未开关记录/定位、未控车。

六端共用 `protocol/trip_vectors.json.zhiyun` 合成向量，由 `tools/generate_trip_vectors.py` 同步测试副本，不使用真实VIN、账号、globalId、轨迹或原始日志。模拟HTTP覆盖正常头/body、同账号绑定、空标记仍读973、非0200/0406、协议坏形、无重试和无写服务。奇瑞使用独立的[NTSP/DTSP行程契约](chery-trip-contract.md)，不把本契约套到CheryClient。
