from functools import lru_cache

from fastembed import TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder
from faster_whisper import WhisperModel
from rapidocr_onnxruntime import RapidOCR


@lru_cache(maxsize=1)
def get_embedder() -> TextEmbedding:
    """Lazy-load local CPU embedding model (384-dim)."""
    return TextEmbedding(model_name="BAAI/bge-small-en-v1.5")


@lru_cache(maxsize=1)
def get_reranker() -> TextCrossEncoder:
    """Lazy-load local CPU cross-encoder decision model."""
    return TextCrossEncoder(model_name="Xenova/ms-marco-MiniLM-L-6-v2")


@lru_cache(maxsize=1)
def get_whisper() -> WhisperModel:
    """Lazy-load quantized CPU Whisper 'small' model for higher accuracy."""
    return WhisperModel("small", device="cpu", compute_type="int8")


@lru_cache(maxsize=1)
def get_ocr() -> RapidOCR:
    """Lazy-load ONNX CPU OCR engine for on-screen text."""
    return RapidOCR()
