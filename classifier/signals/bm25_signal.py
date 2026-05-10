"""BM25 语义相关度信号（使用可配置的 tokenizer）"""
from typing import Dict, List, Any
from .base import Signal, SignalResult
from ..bm25 import Bm25Index
from ..tokenizer import STOPWORDS
from ..text_utils import clean_table_name


class Bm25Signal(Signal):
    """
    BM25 信号
    接受任意 tokenizer（鸭子类型，需提供 tokenize(text) 方法）
    查询由字段名(×2) + 表名(×1) 组成
    """
    name = "bm25"

    def __init__(self,
                 index: List[Dict],
                 tokenizer: Any,
                 field_weight: int = 2,
                 table_weight: int = 1,
                 k1: float = 1.5,
                 b: float = 0.75,
                 doc_weights: Dict[str, int] = None):
        """
        Args:
            index: 数据项列表（每条 = 一个 BM25 文档）
            tokenizer: 提供 tokenize(text) -> List[str] 的对象
            field_weight: 字段名在查询中的权重
            table_weight: 表名在查询中的权重
            k1, b: BM25 参数
            doc_weights: 每个字段在构建文档时的重复次数
        """
        self.tokenizer = tokenizer
        self.field_weight = field_weight
        self.table_weight = table_weight
        self.k1 = k1
        self.b = b
        self.bm25 = Bm25Index(index, tokenizer, weights=doc_weights)

    def compute(self, item: Dict, doc_idx: int,
                field_name: str, table_name: str,
                context: Dict) -> SignalResult:
        ct = clean_table_name(table_name) if table_name else ""
        field_tokens = self.tokenizer.tokenize(field_name)
        table_tokens = self.tokenizer.tokenize(ct) if ct else []
        query_tokens = (
            field_tokens * self.field_weight
            + table_tokens * self.table_weight
        )
        bm25_score, contributions = self.bm25.score(
            query_tokens, doc_idx,
            stopwords=STOPWORDS, k1=self.k1, b=self.b,
        )

        # 展示查询词 IDF
        idf_items = []
        seen = set()
        for t in field_tokens + table_tokens:
            if t in seen or t in STOPWORDS:
                continue
            seen.add(t)
            src = "字段" if t in field_tokens else "表名"
            idf_items.append((t, round(self.bm25.idf(t), 2), src))
        idf_items.sort(key=lambda x: x[1], reverse=True)
        idf_desc = "; ".join(f"\"{t}\"({s},IDF={i})" for t, i, s in idf_items[:6])

        if contributions:
            hit_desc = "; ".join(
                f"\"{t}\"(IDF={i},TF={tf})→{c:.2f}" for t, i, tf, c in contributions[:5]
            )
            detail = f"[IDF: {idf_desc}] 命中: {hit_desc}"
            top = [c[0] for c in contributions[:3]]
            reason = f"BM25稀有词: {', '.join(top)}"
        else:
            detail = f"[IDF: {idf_desc or '无'}] 未命中任何查询词"
            reason = ""

        return SignalResult(
            name=self.name,
            score=round(bm25_score, 2),
            max_score=None,
            detail=detail,
            reason=reason,
        )
