from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """TrustEngine Production Settings - v2.0"""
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
    WARM_MODELS_ON_STARTUP: bool = False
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


settings = Settings()
