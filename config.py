import os

from dotenv import load_dotenv


load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev")
    DATA_DIR = os.path.join(BASE_DIR, "data")

    # External API keys / service config
    API_KEY = os.environ.get("API_KEY")
    NVD_API_KEY = os.environ.get("NVD_API_KEY")
    NVD_API_URL = os.environ.get(
        "NVD_API_URL", "https://services.nvd.nist.gov/rest/json/cves/2.0"
    )
    CISA_KEV_URL = os.environ.get(
        "CISA_KEV_URL",
        "https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
    )
    AI_SERVICE_API_KEY = os.environ.get("AI_SERVICE_API_KEY")
    AI_EXPLANATION_PROVIDER = None
    PROTOTYPE_MODE = os.environ.get("PROTOTYPE_MODE") == "1"
    BIND_ADAPTER_MODE = os.environ.get("BIND_ADAPTER_MODE", "deterministic")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    DATABASE_REQUIRED = False


class DevelopmentConfig(Config):
    DEBUG = True
    DATABASE_REQUIRED = True


class ProductionConfig(Config):
    DEBUG = False
    DATABASE_REQUIRED = True


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


config = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "submission": ProductionConfig,
    "testing": TestingConfig,
    "default": DevelopmentConfig,
}
