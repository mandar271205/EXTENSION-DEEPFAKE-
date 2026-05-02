from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """TrustEngine Production Settings - v2.0 + SecureVista v2.3 Additive"""
    model_config = SettingsConfigDict(env_file=".env")

    # ─── API Configuration ─────────────────────────────
    APP_NAME: str = "TrustEngine API"
    API_PREFIX: str = "/api/v1"
    API_PORT: int = 8001
    LOG_LEVEL: str = "info"

    # ─── Model Configuration ───────────────────────────
    # Primary HuggingFace models
    IMAGE_MODEL_ID: str = "prithivMLmods/AI-vs-Deepfake-vs-Real-Siglip2"
    TEXT_MODEL_ID: str = "cybersectony/phishing-email-detection-distilbert_v2.4.1"
    
    # Tier 2 LLM explanation (optional, GPU only)
    ENABLE_LLM_EXPLANATION: bool = False
    LLM_EXPLANATION_MODEL: str = "MBZUAI/Qwen-2.5-VL-Instruct-3B-Pointwise-DFJ"
    
    # Fine-tuned model paths (override if using custom fine-tuned models)
    FINETUNED_IMAGE_MODEL: str = ""   # e.g. "./fine_tuned/image_model"
    FINETUNED_TEXT_MODEL: str = ""    # e.g. "./fine_tuned/text_model"
    
    # Model loading
    WARM_MODELS_ON_STARTUP: bool = True
    DEVICE: str = "cpu"  # "cuda" if GPU available
    MODEL_CACHE_DIR: str = "./model_cache"

    # ─── Database Configuration ────────────────────────
    DB_URL: str = "sqlite:///./trustengine.db"

    # ─── CORS & Origins ────────────────────────────────
    ALLOWED_ORIGINS: List[str] = [
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://127.0.0.1:8001",
        "http://localhost:8001",
        "https://mail.google.com",
        "https://www.instagram.com",
    ]
    ALLOWED_ORIGIN_REGEX: Optional[str] = r"chrome-extension://.*"

    # ─── Authentication ────────────────────────────────
    REQUIRE_CLIENT_ID: bool = False
    CLIENT_IDS: List[str] = []

    # ─── Privacy & Logging ─────────────────────────────
    LOG_RAW_TEXT: bool = False        # NEVER store raw text in logs
    LOG_RAW_IMAGES: bool = False      # NEVER store raw images
    
    # ─── Rate Limiting ─────────────────────────────────
    RATE_LIMIT_PER_MINUTE: int = 30
    RATE_LIMIT: str = "30/minute"

    # ─── Inference Configuration ───────────────────────
    IMAGE_MAX_SIZE_MB: int = 10
    TEXT_MAX_LENGTH: int = 5000
    TEXT_MIN_LENGTH: int = 3

    # ═══════════════════════════════════════════════════════════════════════
    # SecureVista v2.3 — Additive Configuration (NIM + RAG + Audio + UPI)
    # ═══════════════════════════════════════════════════════════════════════

    # ─── NVIDIA NIM API Keys ───────────────────────────────────────────────
    NVIDIA_API_KEY: str        = ""   # Universal fallback key
    NVIDIA_API_KEY_LLM: str    = ""   # Main reasoning LLM  (Llama-3.1)
    NVIDIA_API_KEY_EMBED: str  = ""   # Embeddings for RAG
    NVIDIA_API_KEY_SAFETY: str = ""   # Content safety (nemotron-3)

    # ─── NVIDIA NIM Model IDs ─────────────────────────────────────────────
    NIM_BASE_URL: str     = "https://integrate.api.nvidia.com/v1"
    NIM_LLM_MODEL: str    = "meta/llama-3.1-8b-instruct"
    NIM_EMBED_MODEL: str  = "nvidia/nv-embedqa-e5-v5"
    NIM_SAFETY_MODEL: str = "nvidia/nemotron-3-content-safety"

    # ─── v2.3 Feature Flags ───────────────────────────────────────────────
    ENABLE_NIM_AUTOPILOT: bool   = True
    ENABLE_URL_ONNX_MODEL: bool  = True
    ENABLE_AUDIO_WAVLM: bool     = True
    ENABLE_UPI_ML_ENSEMBLE: bool = True
    ENABLE_RAG: bool             = True

    # ─── Risk Thresholds (NIM Autopilot triggers above these) ────────────
    TH_SMS_HIGH: float   = 45.0
    TH_URL_HIGH: float   = 35.0
    TH_AUDIO_HIGH: float = 30.0
    TH_UPI_HIGH: float   = 35.0

    # ─── v2.3 HF / ONNX Model IDs ────────────────────────────────────────
    WAVLM_MODEL_ID: str    = "DavidCombei/wavLM-base-Deepfake_V2"
    WHISPER_MODEL: str     = "base"   # tiny | base | small
    URL_ONNX_MODEL_ID: str = "pirocheto/phishing-url-detection"
    UPI_MODEL_PATH: str    = "./model_cache/upi_ensemble.pkl"

    # ─── ChromaDB (RAG vector store) ─────────────────────────────────────
    CHROMA_PERSIST_DIR: str = "./chroma_db"
    RAG_TOP_K: int          = 5

    # ─── Supabase (production DB — optional) ─────────────────────────────
    SUPABASE_URL: str         = ""
    SUPABASE_ANON_KEY: str    = ""
    SUPABASE_SERVICE_KEY: str = ""
    DATABASE_URL: str         = ""   # postgresql://postgres.xxx:[PASS]@host:6543/postgres


settings = Settings()
