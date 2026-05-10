# Scorer 配置文件

所有 `.json` 文件都可以通过 `--config <path>` 加载：

```bash
python classify.py --config scorers/bm25_heavy.json 客户表.手机号
```

## 配置文件 Schema

```jsonc
{
  "name": "my-scorer",              // 必填: scorer 名称
  "description": "...",             // 可选: 人类可读描述
  "tokenizer": "jieba",             // 可选: "jieba" | "bigram" (供 bm25 信号用)
  "min_score": 0,                   // 可选: 过滤低于此分的结果
  "signals": [                      // 必填: 至少一个信号
    {
      "type": "bm25",               // 必填: 信号类型
      "weight": 1.0,                // 可选: 权重 (默认 1.0)
      "show_in_reason": true,       // 可选: 是否在 match_type 展示
      "config": {                   // 可选: 信号自己的配置
        // ...信号特定参数
      }
    }
  ]
}
```

## 可用的信号类型

| `type` | 描述 | 关键配置参数 |
|--------|------|------------|
| `bm25` | BM25 语义相关度 | `field_weight`, `table_weight`, `k1`, `b`, `doc_weights` |
| `l4_match` | 字段⇄四级分类 | `max_score`, `exact_score`, `field_in_l4`, `l4_in_field`, `lcs_coefficient` |
| `desc_match` | 字段⇄说明 | `max_score`, `field_in_desc`, `lcs_coefficient` |
| `table_match` | 表名⇄分类路径 | `max_score`, `level_weights`, `ratio_denominator` |
| `residual_match` | 表名残余⇄说明 | `max_score`, `residual_in_desc`, `lcs_coefficient` |
| `substring` | V1 硬子串 | `exact_l4`, `field_in_desc`, `l4_fuzzy` |
| `field_overlap` | V3 重合度比例 | `max_score`, `exact_l4_ratio`, `field_in_desc_bonus` |

> `table_match` 写入 `matched_substr` 到 context，`residual_match` 读取。如果启用 `residual_match`，需要在它之前先声明 `table_match`。

## 现有预设

- `hybrid_default.json` — 等价于 `--scorer hybrid-jieba` 预设
- `bm25_heavy.json` — BM25 主导，弱化结构化加成
- `struct_heavy.json` — 结构化主导，弱化 BM25
- `field_only.json` — 忽略表名，只看字段
- `v1_substring.json` — V1 朴素方案
