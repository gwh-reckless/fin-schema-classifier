"""BM25 索引与打分"""
import math
from collections import Counter
from typing import List, Dict, Tuple, Any


class Bm25Index:
    """
    BM25 索引
    每条数据项构成一个文档，文档内容由各级分类与说明拼接而成，不同字段有不同权重
    tokenizer 只要提供 .tokenize(text) -> List[str] 方法即可（鸭子类型）
    """

    def __init__(self,
                 index: List[Dict],
                 tokenizer: Any,
                 weights: Dict[str, int] = None):
        """
        weights: 文档拼接时每个字段的重复次数，通过 TF 放大权重
        """
        self.tokenizer = tokenizer
        self.weights = weights or {
            "四级分类": 4,
            "三级分类": 2,
            "二级分类": 1,
            "一级分类": 1,
            "说明": 2,
        }
        self.docs: List[Counter] = []
        self.df: Counter = Counter()
        self.N: int = 0
        self.avgdl: float = 0.0
        self._build(index)

    def _build(self, index: List[Dict]) -> None:
        for item in index:
            text = (
                (item["四级分类"] + " ") * self.weights["四级分类"] +
                (item["三级分类"] + " ") * self.weights["三级分类"] +
                (item["二级分类"] + " ") * self.weights["二级分类"] +
                (item["一级分类"] + " ") * self.weights["一级分类"] +
                (item["说明"] + " ") * self.weights["说明"]
            )
            tokens = self.tokenizer.tokenize(text)
            tf = Counter(tokens)
            self.docs.append(tf)
            for term in tf.keys():
                self.df[term] += 1
        self.N = len(self.docs)
        self.avgdl = sum(sum(d.values()) for d in self.docs) / max(self.N, 1)

    def idf(self, term: str) -> float:
        """BM25 IDF：df 越小，IDF 越大"""
        df = self.df.get(term, 0)
        return math.log((self.N - df + 0.5) / (df + 0.5) + 1)

    def score(self, query_tokens: List[str], doc_idx: int,
              stopwords: set = None,
              k1: float = 1.5, b: float = 0.75) -> Tuple[float, List[tuple]]:
        """
        计算查询与第 doc_idx 个文档的 BM25 分数
        返回 (总分, 每个词的贡献明细)
        """
        stopwords = stopwords or set()
        tf = self.docs[doc_idx]
        dl = sum(tf.values())
        score = 0.0
        contributions = []
        seen = set()
        for term in query_tokens:
            if term in seen or term in stopwords:
                continue
            seen.add(term)
            idf = self.idf(term)
            f = tf.get(term, 0)
            if f == 0:
                continue
            contrib = idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * dl / self.avgdl))
            score += contrib
            contributions.append((term, round(idf, 2), f, round(contrib, 2)))
        contributions.sort(key=lambda x: x[3], reverse=True)
        return score, contributions
