import yaml
from pathlib import Path

def load_config():
    """
    Charge le fichier config.yaml du projet indépendamment du script appelant.
    """
    BASE_DIR = Path(__file__).resolve().parents[1]
    CONFIG_PATH = BASE_DIR / "config" / "config.yaml"

    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Config file not found at {CONFIG_PATH}")

    with open(CONFIG_PATH, "r") as f:
        return yaml.safe_load(f)
