import logging
import os


def get_required_env(key: str) -> str:
    """Get required environment variable or log warning if not found"""
    value = os.getenv(key, "").strip()
    if not value:
        logging.warning(f"{key} environment variable is not set. Using empty string as default.")
    return value


def get_bool_env(key: str, default: bool = False) -> bool:
    """Get boolean environment variable"""
    return os.getenv(key, str(default)).lower() == "true"


def get_float_env(key: str, default: float) -> float:
    """Get float environment variable"""
    return float(os.getenv(key, str(default)))


class EnvironmentVars:
    """Environmental variables for backend"""

    def __init__(self):
        # load_dotenv()
        # Required variables
        self.DATABASE_URI = get_required_env("POSTGRES_URI")

        # MySQL Database configuration - using connection string only
        self.MYSQL_URI = get_required_env("MYSQL_URI")

        self.BLOB_CONNECTION_STRING = get_required_env("BLOB_CONNECTION_STRING")
        self.BLOB_UPLOAD_TIMEOUT = get_float_env("BLOB_UPLOAD_TIMEOUT", 10.0)

        self.AUTH_DISABLED = get_bool_env("AUTH_DISABLED", False)
        # Initialize default user info attributes to avoid AttributeError when accessed elsewhere
        self.DEFAULT_USER_ID = os.getenv("DEFAULT_USER_ID", "").strip()
        self.DEFAULT_USER_EMAIL = os.getenv("DEFAULT_USER_EMAIL", "").strip()
        self.DEFAULT_USER_NAME = os.getenv("DEFAULT_USER_NAME", "").strip()
        
        # check if running in azure 
        self.IS_AZURE = os.getenv("WEBSITE_INSTANCE_ID") is not None

        if self.AUTH_DISABLED:
            logging.info("Authentication is disabled. All requests will be treated as authenticated.")

            if not self.DEFAULT_USER_ID:
                logging.warning("Authentication is disabled - DEFAULT_USER_ID is not set. Using placeholder value.")
                print("Authentication is disabled - DEFAULT_USER_ID is not set. Using placeholder value.")
                self.DEFAULT_USER_ID = "DEFAULT_USER_ID"

            if not self.DEFAULT_USER_EMAIL:
                logging.warning("Authentication is disabled - DEFAULT_USER_EMAIL is not set. Using placeholder value.")
                print("Authentication is disabled - DEFAULT_USER_EMAIL is not set. Using placeholder value.")
                self.DEFAULT_USER_EMAIL = "user@example.com"

            if not self.DEFAULT_USER_NAME:
                # Derive a name from email if possible, otherwise use a placeholder
                derived_name = self.DEFAULT_USER_EMAIL.split("@")[
                    0] if self.DEFAULT_USER_EMAIL else "DEFAULT_USER_NAME_NOT_SET"
                logging.warning(
                    "Authentication is disabled - DEFAULT_USER_NAME is not set. Using derived/placeholder value.")
                print("Authentication is disabled - DEFAULT_USER_NAME is not set. Using derived/placeholder value.")
                self.DEFAULT_USER_NAME = derived_name

        self.TENANT_ID = get_required_env("TENANT_ID")
        self.CLIENT_ID = get_required_env("CLIENT_ID")
        self.CLIENT_SECRET = os.getenv("CLIENT_SECRET", "").strip()
        # Only set AZURE_ISSUER if AZURE_TENANT_ID is not empty
        if self.TENANT_ID:
            self.AZURE_ISSUER = (
                f"https://login.microsoftonline.com/{self.TENANT_ID}/v2.0"
            )
        else:
            self.AZURE_ISSUER = ""
            logging.warning("AZURE_ISSUER could not be constructed because TENANT_ID is not set.")
        self.APPLICATION_INSIGHTS_CONNECTION_STRING = get_required_env(
            "APPLICATION_INSIGHTS_CONNECTION_STRING"
        )

        self.FRONTEND_ORIGIN = os.getenv(
            "FRONTEND_ORIGIN", "https://your-frontend-url.azurewebsites.net"
        )
        self.CORS_ORIGINS = [
            "http://localhost:5173",
            self.FRONTEND_ORIGIN,
        ]


# Global settings instance
environment = EnvironmentVars()
