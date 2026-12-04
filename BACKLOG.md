# 她2 挂账清单

> 目的：防止跨天/跨对话遗忘。
> 最后更新：2026-12-02
> 当前代码：v0.11.7（novelty 已从 runner 撤掉）

## 当前真实状态

```
T8 true=8：18/24（回退后已重跑确认）
veto 后假格访问：13 → 2
死法：idle/站桩
H 臂：30/30（但 true 全在 cell1/2）
A（旧记忆）：19/30
B（清记忆+START_FED）：30/30
C（清记忆+无START_FED）：24/30
```

## 已确认的结论

```
TasteMemory 跨局污染是 1/3 的主因
RESET_MEM=1 修复它
route × aversion 能清掉车辙
veto 能清掉回假格
但 veto 后死法迁移到 idle/站桩
novelty 单刀：T8 7/24，已撤回
```

## v0.13.2 集成已落代码

```
curiosity.py
loop_guard.py
P0-1/P0-2 修复
```

## 世界契约 v0.13.0 已落代码

```
桌子格不可进入
邻格 eat
墙可见
能量按时间
```

## 新设计（v0.13）

见 `DESIGN-v0.13.md`：

```
食物在桌上，不可踩入
吃是选择，不自动吞
墙写进 observation/prompt
能量按时间，不按步
好奇 = 未知 × 安全 × 饥饿 × 熟悉
```

## P0 待办

### 1. 确认回退后的 T8 基线

```
跑 T8（FORCE_TRUE=8, RESET_MEM=1, START_FED=0）
确认回到 18/24
```

这是下一次实验的对照基线。

### 2. 查清 7/24 是哪几项叠加

```
novelty 部署时：
  气味抑制上了吗
  route decay 上了吗
  腿门软化上了吗
  λ 还活着吗
```

不要在没查清前把 7/24 当成“探索被证伪”。

### 3. route decay（负车辙）

```
只松 route，不松 place_aversion
trap 是活危险，不能忘
```

### 4. 腿门软化

```
绝对 veto → 强折（-0.5 级）
让毒格可穿不可吃
嘴门（eat）保持绝对
```

### 5. λ 出身审计

```
λ=8 是 P0 前调的吗
若是，重审
站桩拍 will 里 llm 项到底在不在
```

### 6. H 臂零伤亡

```
任何 novelty/veto 改动后
H 都要跑一次
```

### 7. stickiness 若上，必须 go-only

```
不能粘 idle
否则 idle×5 变 idle×∞
```

## Her1 检索（另一个项目，暂挂）

```
混合检索：bigram + embedding + heat/time
查询扩展
rerank
离线评测：Recall@5 / nDCG
先做评测集，不直接替换 recall
```

## 不要做

```
不要单点加 novelty
不要把 7/24 写成“探索失败”
不要把 18/24 写成 stable
不要用旧 22/24
不要混 Her1 和 Her2 的结论
```

## 下一次开口先看

```
1. 这份 BACKLOG
2. STATE.md
3. 最新 T8 日志
```
