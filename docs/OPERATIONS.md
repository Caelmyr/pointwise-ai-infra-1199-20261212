# 运维说明

## 启动检查

```bash
PYTHONPATH=src python3 -m coldlanes demo
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## 数据文件

默认命令行数据库为内存库，适合探测。服务部署应显式传入持久化文件路径。SQLite 使用 WAL 和普通事务，备份时同时保留主文件及 WAL 文件。

## 排障顺序

1. 查看 `/v1/report`：`strategy` 应为 `lane-first`，`summary` 区分成熟/留置/已签发/已领取线路。
2. 用 `/v1/release/prepare` 预览将要签发哪些线路凭证（该动作不写凭证、不领取）。
3. 核对被隔离配对的 `reason`（`revision-conflict`、`stale-revision`、`rule-version`、`masked` 等）。
4. 核对凭证保存的策略、规则版本、线路范围与 `lane_evidence` 证据快照。
5. 检查领取回执是否已经消费同一凭证；换批次复用返回 `already-claimed`。

## 领取拒绝原因

| reason | 含义 |
|---|---|
| `unknown-certificate` | 凭证不存在 |
| `inactive-certificate` | 凭证非 active |
| `lane-not-covered` | 线路不在凭证覆盖范围（未成熟线路无凭证即为此原因） |
| `rule-mismatch` | 凭证规则版本与当前规则不一致 |
| `missing-bias-source` | 凭证未绑定偏置证据 |
| `bias-source-mismatch` | 凭证偏置与其绑定证据均值不符 |
| `evidence-superseded` | 绑定证据已被更高修订替代 |
| `evidence-conflict` | 绑定证据与账本同修订内容不一致 |
| `already-claimed` | 该凭证该线路已按其它批次领取 |

## 重开验证

重开后先读 `/v1/config`（策略）与 `/v1/report`，再按编号读凭证，最后检查领取回执。
凭证的策略、证据快照、偏置和金额不应随新样本变化；已领取线路换批次重放应返回
`already-claimed`。

