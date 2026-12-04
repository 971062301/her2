# 她2：身体先行的数字生命（公开审查版）

这是一个 3×3 网格实验：身体/物理状态先存在，LLM 只能提出动作建议，身体评分、记忆、路线、意志投票共同决定是否执行。

本仓库只用于外部代码审查，不包含模型、云端密钥或完整历史日志。

## 怎么跑

```bash
pip install -r requirements.txt
python smoke_grid3.py
```

需要本地 Ollama，模型默认：

```
qwen2.5:14b
```

入口：

```
cloud_grid3_taste.py
```

## 当前状态

- 完整私有测试：722 pass / 0 fail / 2 xfail
- 公开包只带 `smoke_grid3.py`；完整 `tests.py` 混有旧陪伴模块，未纳入公开副本
- 旧 22/24 作废：runner 曾把布局写死（0/1/3/4/8），SEED 不换图
- v0.9.3 已删除写死布局；真实 seed 矩阵待重跑
- map12 × LLM 42/43/44/45：12/12
- 旧矩阵全部作废；真实 seed 矩阵待重跑
- 未 stable

## 已知问题

- `idle` 的 raw 票为 0；go 全负时仍可能成为“最不坏”
- LLM 建议会无视 prompt 里的账本（seen but ignored）
- 假食物不消失，重复吃是设计后果，不是状态 bug
- `fallback` 与 `will` 的分数源曾经混用，现已统一
- 成功仍可能依赖 LLM 采样，而不是机制保证

## 审查重点

见 [REVIEW.md](REVIEW.md)。
