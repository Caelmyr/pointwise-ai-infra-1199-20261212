# 运维说明

## 启动检查

```bash
PYTHONPATH=src python3 -m coldlanes demo
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## 数据文件

默认命令行数据库为内存库，适合探测。服务部署应显式传入持久化文件路径。SQLite 使用 WAL 和普通事务，备份时同时保留主文件及 WAL 文件。

## 排障顺序

1. 查看 `/v1/report` 中每条线路的证据数和缺失线路。
2. 核对被隔离配对的 `reason`。
3. 核对凭证保存的规则版本和线路范围。
4. 检查领取回执是否已经消费同一凭证。

## 重开验证

重开后先读报告，再按编号读凭证，最后检查领取回执。凭证金额和证据摘要不应随新样本变化。

