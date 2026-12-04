# 她2 Grid3 公开状态

> 最后更新：2026-12-04

## 版本

```
version: v0.17.5
runner: cloud_grid3_taste.py
runner_sha256: 90747B72587AEF90F5FDAF3082EB68CD75A0A5102FBCEBDC148F71A6A2C6B8A3
tests: 722 pass / 0 fail / 2 xfail
```

## 当前结果

```
A4000 10 seeds：T8 28/30，H 30/30
A4000 60 局：1868 秒 ≈ 31 分钟
```

## 最近改动

```
食物在桌上，不可进入，邻格 eat
方向吃 eat_north/eat_south/eat_west/eat_east
taste 记到食物格，不记站位
cycle BIND：A→B→A / A→B→C→A
cycle 禁窗：访问新格才解除 + 12 拍兜底
trap 禁入：只读 mem.pained / mem.retched
移除 env.trap 真值读取
```

## 当前未解决

```
T8 还剩 2 个失败：seed10 ep1/ep2
不是 cycle 检测失败：bans 会出现
是断环后/陷阱走廊里能量耗尽
```

## 本轮审计重点：上帝之手

请重点检查：

```
1. 决策代码是否直接读 env.true / env.fake / env.trap
2. cycle 禁入是否只由 mem 驱动
3. table_policy 的 food_state 是否泄露 env 真值
4. EXPECTED_DISGUST / valence 是否来自她自己的进食记录
5. 是否有字段只出现在日志、但不参与决策
```

已知仍需审计：

```
table_policy 用 env.true/env.fake 判断“目标是不是桌子”
这可能是感官可见，也可能是真值泄露
需要明确：桌子位置是可见世界事实，还是隐藏答案
```

## 不变量

```
不读 env 真值做决策
不读 think 做仲裁
反射只做“做不了”
不用结果拟合参数
先修测量，再谈补丁
```
