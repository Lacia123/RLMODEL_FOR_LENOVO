from __future__ import annotations

from typing import Any, Dict, List, Sequence

import numpy as np

try:
    from sentence_transformers import SentenceTransformer
except Exception:  # pragma: no cover
    SentenceTransformer = None


def _text(el: Dict[str, Any]) -> str:
    return str(el.get("content", "") or "").strip()


class SemanticFeatureBuilder:
    """轻量语义向量特征构造器。

    设计:
    - 对每个位置取 m1/cur/p1 三个文本 embedding
    - 组合为 [m1, cur, p1, cur-m1, p1-cur]
    - 最终维度 = 5 * embedding_dim
    """

    def __init__(self, model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"):
        if SentenceTransformer is None:
            raise ImportError(
                "缺少 sentence-transformers 依赖。请安装后再启用语义向量特征。"
            )
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)

    def _encode_texts(self, texts: Sequence[str]) -> np.ndarray:
        emb = self.model.encode(
            list(texts),
            convert_to_numpy=True,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        if emb.ndim == 1:
            emb = emb.reshape(1, -1)
        return emb.astype(np.float64)

    def encode_elements(self, elements: List[Dict[str, Any]]) -> np.ndarray:
        texts = [_text(e) for e in elements]
        if not texts:
            return np.zeros((0, 0), dtype=np.float64)
        return self._encode_texts(texts)

    def build_for_position(self, emb_mat: np.ndarray, i: int) -> List[float]:
        n = emb_mat.shape[0]
        d = emb_mat.shape[1] if emb_mat.ndim == 2 and n > 0 else 0
        z = np.zeros((d,), dtype=np.float64)

        def get_row(pos: int) -> np.ndarray:
            if 0 <= pos < n:
                return emb_mat[pos]
            return z

        m1 = get_row(i - 1)
        cur = get_row(i)
        p1 = get_row(i + 1)

        feat = np.concatenate([m1, cur, p1, cur - m1, p1 - cur], axis=0)
        return feat.tolist()

