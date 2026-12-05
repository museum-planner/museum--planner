# README

# 逛得动 v2 · 宝鸡青铜器博物院

回答一个问题：**看完这几个展厅，该坐下歇多久？**

不用改一行代码就能跑。纯标准库，不需要装任何包。

## 1 跑起来（10 秒）

```bash
cd starter
python3 planner.py
```

你会看到两个观众画像的节奏卡、时间轴，以及两组对照（一口气看完 / 每次固定歇 20 分钟）。

## 2 三个公式在代码的哪几行

| 公式 | 函数 | 作用 |
| --- | --- | --- |
| 疲劳累积 | `fatigue_gain()` | 逛一个厅累多少 |
| 疲劳恢复 | `recover()` | 歇 r 分钟回到多少 |
| **反解休息时长** | `rest_minutes()` | **要降到目标值，得坐多久** ← 核心 |
| 下一段成本 | `segment_cost()` | 决定"该歇到多清爽" |

改参数就改文件顶部这几个常量：

```python
F_START = 8.0       # 刚进馆的疲劳
F_FLOOR = 15.0      # 休息也回不到 0，下限
MIN_REST = 12       # 少于 12 分钟不值得坐下
MAX_REST = 45       # 超过 45 分钟说明这段拉太长了
REST_CEILING = 68.0 # 下一段走完时，疲劳最多到 68
```

## 3 换成别的博物馆

只需要改 `museum_data.json`。一个展厅一条记录：

| 字段 | 含义 | 怎么估 |
| --- | --- | --- |
| `area` | 面积 ㎡ | 空手走一圈的分钟数 × 60 |
| `exhibits` | 展品件数 | 官方小程序 / 讲解词 / 数展柜 |
| `text_panels` | 说明牌块数 | **实地数一遍最准** |
| `walk_min` | 从上一个厅走过来的时间 | 手机秒表 |
| `fatigue_k` | 疲劳系数 0.2\~0.5 | 展线长、要站着看 = 0.4+ |
| `crowd` | 拥挤度 0\~1 | 周末下午 0.9，工作日上午 0.3 |
| `must_see` | 必看 | 你自己定，系统会保证它被排进去 |

**现有数据里带 ★ 的字段是估算值，踩点后请替换。** 展厅名称和单元结构来自博物院官方信息，可以直接用。

## 4 加自己的画像

在 `planner.py` 的 `profiles` 里加一条：

```python
{"name": "画像C｜带孩子 · 两小时", "stamina": 2, "mode": "exhibit",
 "time_budget": 120, "interests": ["青铜", "工艺"], "rest_min": 20}
```

`stamina` 1\~5 越大越耐走；`mode` 三选一：`text` / `exhibit` / `balanced`。

## 5 接大模型（第 4 周再做）

```bash
pip install openai
export LLM_API_KEY=你的key
export LLM_BASE_URL=https://api.deepseek.com/v1
export LLM_MODEL=deepseek-chat
python3 agent.py "我带我爸妈去，我爸膝盖不好，我妈爱看文字说明，大概逛四小时"
```

没 key 也能跑，会自动降级成默认画像走算法部分。

## 文件说明

| 文件 | 作用 |
| --- | --- |
| `planner.py` | 算法内核（310 行，含注释） |
| `agent.py` | 智能体层：自然语言 → 参数 → 方案 → 讲解词 |
| `museum_data.json` | 博物馆数据（你要改的就是这个） |
| `plan_*.json` | 跑完自动生成的方案，可直接画图 |

## 接下来自己动手的三件事

1. 把 json 里的 ★ 换成实测值，跑一次，看时间轴怎么变
2. 把 `REST_CEILING` 从 60 调到 75，看休息时长和总时间怎么动（这就是敏感性分析）
3. 加第 3、4 个画像，看结论稳不稳
