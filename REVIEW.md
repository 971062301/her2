# 审查请求

## 当前版本

```
v0.9.2
tests: 722 pass / 0 fail / 2 xfail
matrix: 旧 22/24 作废；真实 seed 矩阵待重跑
```

哈希见 [STATE.md](STATE.md)。

## 请重点审什么

### 1. `her2/will.py`

```python
body = raw / max(1, max|raw|)
final = onehot + lam * body
```

问题：

- signed scaling 是否足够，还是 `idle raw=0` 在 go 全负时仍必然赢？
- `λ=3` 与 one-hot `1.0` 的响度关系是否合理？
- 是否应该给 idle 机会成本，还是给未知格探索价值？

### 2. `her2/scoring.py`

重点：

- `idle` / `look` / `eat` / `go_*` 的基础分
- `eat` 的 `expected_disgust`
- `idle` 是否应存在正收益

### 3. `cloud_grid3_taste.py` 的决策链

重点：

- `will.vote` 后，`fallback` 的分数源是否一致
- `hard_gate` 拦 eat 后，fallback 优先 `go_*` 是否正确
- `blocked_layer` / `advisory log` 是否能区分“劝住 / 拦住 / 心情”

### 4. 当前失败

旧矩阵（22/24、map14 10/12）已作废：runner 曾把布局写死为 0/1/3/4/8，SEED 不换图。  
v0.9.3 已删除写死布局，真实 seed 矩阵尚未重跑。  
本包中的 `transcripts/` 仅作历史对照，不能作为当前结论。

## 请回答

1. 当前代码的布局/seed、START_FED、cell 初始化是否还有可复现性问题？
2. `idle raw=0` 与 signed scaling 的结构关系是什么？
3. `will` / fallback / hard_gate 是否还有分数源不一致？
4. 如果只允许再改一处，改哪里收益最大？

## 约束

- 不读 env 真值做决策
- 不读 think 做仲裁
- 反射只做“做不了”，不替她选方向
- 记忆必须可消退
- 不用结果拟合参数
