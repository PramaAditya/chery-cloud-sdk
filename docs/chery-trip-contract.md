# 奇瑞 NTSP 只读行程补齐契约

用户日志对应NTSP platform=0、车辆尾号2193，原有tripRecordState/lastTrip/lastTripDetail在本地只允许DTSP platform=1，因此日志仅有车辆列表/车况，没有行程请求。原厂NTSPDataRequest和bfg_f/bfg_p.java:377-432已确认以下正常只读路径，不是猜测。

## 现有入口按平台分流

三个既有入口签名/返回类型不变（Python snake_case、Go首字母大写、其他端camelCase）：

| 方法 | NTSP platform=0 | DTSP platform=1 |
| --- | --- | --- |
| tripRecordState | POST `/asd/v1/vehicle/drive/record/state`，body仅vin | 原 `/cheryAppData/vehicleTripRecord/switchData`，vin+当前dtspUserId |
| lastTrip | POST `/asd/v1/vehicle/drive/record/last`，body仅vin | 原lastTime，vin |
| lastTripDetail | POST `/asd/v1/vehicle/drive/record/last/detail`，body仅vin | 原lastTimeDetailed，vin |

platform=2/缺失/其他未知/布尔仍报不支持，不从一种协议错误回退另一种，不改角色或身份。每次先沿用CheryClient当前账号车辆查询和选车，NTSP使用正常本次SDK token/userId签名，不能混智云globalId；NTSP分支不要求/注入dtspUserId。已知JSON数值0/1（含数学整数浮点）与字符串0/1按同一平台处理，bool拒绝。

## 新增周列表

CheryClient新增 trip_records(vin=None) / TripRecords(ctx,vin) / tripRecords(vin?)，仅NTSP平台0：POST `/asd/v1/vehicle/drive/record`，body仅已绑定选定vin。不把它变成DTSP猜测的week路径；DTSP若调用该周列表仍明确不支持，原有单日/最近方法保留。

原生NTSP返回body可为JSON字符串，沿用现有解包规则；返回原始对象/数组/null，不归一化、截断或换字段，不猜与智云dateList结构相同，不把非成功业务错误转为空数组。当前接入不改行程记录、定位开关、不删除轨迹，也不根据权限列表空/记录关闭来禁止只读查询。记录是否开启、能否读历史与账号权限分别对待。

共用向量为 `protocol/trip_vectors.json.ntsp`，由 `tools/generate_trip_vectors.py` 同步六端测试。模拟HTTP与原DTSP回归验证三条NTSP路径和周列表都仅vin、无DTSP身份、跨平台不误发、A00088等原业务码保留、无自动回退/写操作，原DTSP请求体不变。测试仅使用合成标识与坐标，六端沿用现有请求封装。

2026-12-12以当前账号重新确认车辆绑定后，通过Python公共方法各读一次，四路均HTTP200/code000000。周列表实际是 `{dataList: []}`；最近详情是对象并含points空数组，记录设置返回switchState=0、positionSwitchState字符串0。没有修改开关；本次空结果不代表无全部历史或无权限。SDK不把列表强制转换为智云dateList结构。
