"""AURA-IPO backend package."""

import os

# litellm calls dotenv.load_dotenv() on import unless LITELLM_MODE is not "DEV". That search walks
# up from litellm's own install folder and can load an unrelated .env (another checkout's
# SECRET_MASTER_KEY, DATABASE_URL, ARTIFACT_DIR) into the running server: the session secret then
# changes, every open session is lost and files can go to another folder. This app reads its own
# settings explicitly, so a library must never load a .env file on its behalf.
os.environ["LITELLM_MODE"] = "PRODUCTION"
