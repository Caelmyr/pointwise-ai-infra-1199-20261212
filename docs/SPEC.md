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

本部署的放行策略为**按线路先行**（持久化于 `release_strategy`）。线路凭证至少包含：

- `certificate_id`（`cl-` 前缀）
- `kind=lane`
- `strategy=lane-first`
- `rule_version`
- `lanes`（单线路）
- `biases`
- `evidence_ids`
- `lane_evidence`：按配对绑定 `pair_id`、配对差值 `difference` 与 `revision`
- `evidence_digest`
- `status`

完整整单凭证（`kind=complete`）作为保留的旧契约仍可签发，至少包含
`certificate_id`、`kind=complete`、`rule_version`、`lanes`、`biases`、
`evidence_ids`、`status`。

创建（预览/正式放行）和读取凭证不改变领取状态。已签发凭证不可改写：同一
`certificate_id` 只有在全部字段（含证据快照）一致时才视为幂等重放，否则冲突。

## 领取

`POST /v1/claims` 接收：

```json
{"certificate_id": "cl-...", "lane_id": "lane-2", "consignment_id": "shipment-1"}
```

成功领取会产生持久化回执。正式领取依次检查：凭证存在且 `status=active`、线路在
`lanes` 内、`rule_version` 等于当前规则、线路有偏置且偏置等于其所绑定证据的均值、
绑定证据未被更高修订替代或同修订内容冲突。未成熟线路的凭证不存在，因此领取返回
`lane-not-covered`。同一凭证对同一线路只能领取一次；换批次复用返回
`already-claimed`，同批次重放幂等。

明确拒绝原因包括：`unknown-certificate`、`inactive-certificate`、
`lane-not-covered`、`rule-mismatch`、`missing-bias-source`、
`bias-source-mismatch`、`evidence-superseded`、`evidence-conflict`、
`already-claimed`。

## 配置

`POST /v1/configure` 接收 `rule_version`、`min_pairs` 和 `lanes`。规则版本必须单调增加，线路集合不得为空。新规则不重写旧凭证；旧凭证领取返回 `rule-mismatch`，但仍可按编号读回。

