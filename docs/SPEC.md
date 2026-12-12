# Coldlanes 业务契约

## 配对记录

```json
{
  "pair_id": "l1-a",
  "lane_id": "lane-1",
  "reference_c": "5",
  "logger_c": "3",
  "revision": 1,
  "rule_version": 3,
  "condition": "transit",
  "valid": true
}
```

`reference_c` 与 `logger_c` 使用十进制字符串。空串、`-`、`N/A`、`NULL` 和 `unknown` 均视为缺失；有效记录缺值会被隔离。`valid=false` 的记录不会参与线路偏置。

## 报告

`GET /v1/report` 返回当前规则版本的各线路证据数、偏置、是否成熟及整单成熟状态。偏置为同一配对中参考探头读数减车载记录器读数的平均值。

## 凭证

完整凭证至少包含：

- `certificate_id`
- `kind=complete`
- `rule_version`
- `lanes`
- `biases`
- `evidence_ids`
- `status`

创建和读取凭证不改变领取状态。

## 领取

`POST /v1/claims` 接收：

```json
{"certificate_id": "cc-...", "lane_id": "lane-2", "consignment_id": "shipment-1"}
```

成功领取会产生持久化回执。同一凭证对同一线路只能领取一次；不同批次复用时返回冲突。

## 配置

`POST /v1/configure` 接收 `rule_version`、`min_pairs` 和 `lanes`。规则版本必须单调增加，线路集合不得为空。新规则不重写旧凭证。

