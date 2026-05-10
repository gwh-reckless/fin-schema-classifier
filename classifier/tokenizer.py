"""分词器：jieba 自然分词 + 字符级 bigram 回退"""
import re
from typing import List, Iterable, Set


# 停用词：高频通用词，不参与打分
STOPWORDS: Set[str] = {
    "信息", "数据", "表", "字段", "管理", "业务", "类型",
    "基本", "相关", "一般", "综合", "普通", "主要", "包括",
    "以及", "其他", "等等", "等",
    "的", "和", "与", "及", "或", "号", "日", "月", "年",
}


# 业务领域高频专有名词（2-4字）
DOMAIN_TERMS = [
    "反洗钱", "可疑交易", "黑名单", "白名单", "风险偏好",
    "信用卡", "借记卡", "准备金", "再贷款", "再贴现",
    "最低还款", "账户余额", "交易流水", "交易对手",
    "身份证", "身份鉴别", "生物特征",
    "指纹", "虹膜", "人脸", "声纹",
    "个人信贷", "企业信贷",
    "国库", "金银", "钞票",
    "代理人", "代收代付", "委托贷款",
    "托管业务", "投资银行",
    "再保险", "理赔", "核保", "保全",
    "信托产品", "信托合同",
]


class CharBigramTokenizer:
    """字符级 bigram 分词器。用于 V5 和 V6 的兜底。"""

    def tokenize(self, text: str) -> List[str]:
        if not text:
            return []
        clean = re.sub(r'[^\u4e00-\u9fff\w]+', '', text)
        if len(clean) < 2:
            return [clean] if clean else []
        return [clean[i:i + 2] for i in range(len(clean) - 1)]


class JiebaTokenizer:
    """
    基于 jieba 的自然分词器，延迟导入 jieba 以避免环境缺失时影响 V1-V4
    支持从数据索引加载自定义词典
    """

    def __init__(self):
        self._jieba = None
        self._loaded = False

    def _ensure_jieba(self):
        if self._jieba is None:
            import jieba
            jieba.setLogLevel(60)
            self._jieba = jieba

    def load_dict_from_index(self, index: list) -> None:
        """从数据索引中提取短词加入 jieba 自定义词典"""
        self._ensure_jieba()
        if self._loaded:
            return
        custom_terms: Set[str] = set()
        for item in index:
            desc = item.get("说明", "")
            for token in re.split(r'[，、；。：（）/\s,;:()]+', desc):
                token = token.strip()
                if 2 <= len(token) <= 4 and not token.endswith("等"):
                    custom_terms.add(token)
        for t in DOMAIN_TERMS:
            custom_terms.add(t)
        for term in custom_terms:
            if term not in STOPWORDS:
                self._jieba.add_word(term, freq=10000)
        self._loaded = True

    def tokenize(self, text: str) -> List[str]:
        if not text:
            return []
        self._ensure_jieba()
        clean = re.sub(r'[^\u4e00-\u9fff\w]+', '', text)
        if not clean:
            return []
        tokens = []
        for word in self._jieba.lcut(clean):
            word = word.strip()
            if not word:
                continue
            if len(word) <= 6:
                tokens.append(word)
            else:
                # 超长未登录词回退 bigram
                for i in range(len(word) - 1):
                    tokens.append(word[i:i + 2])
        return tokens


def split_description(desc: str) -> List[str]:
    """按中文标点拆分说明字段（非 jieba 分词，用于 LCS 类评分）"""
    tokens = re.split(r'[，、。；：（）/\s,;:()]+', desc)
    return [t.strip() for t in tokens if t.strip() and len(t.strip()) >= 2]
