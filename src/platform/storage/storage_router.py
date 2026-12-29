##################################################
# IMPORTS
##################################################

import json
from pathlib import Path
from src.config.paths import STORAGE_CONFIG_FILE

from src.platform.storage.local_storage_repository import (
    LocalStorageRepository,
)

from src.platform.storage.supabase_storage_repository import (
    SupabaseStorageRepository,
)

##################################################
# LOAD STORAGE CONFIG
##################################################

def load_storage_config():

    config_path = STORAGE_CONFIG_FILE

    if not config_path.is_file():
        raise FileNotFoundError(
            f"Storage configuration missing for selected environment: {config_path}"
        )

    with open(config_path, "r", encoding="utf-8") as file:

        return json.load(file)


##################################################
# STORAGE ROUTER
##################################################

class StorageRouter:

    @staticmethod
    def get_repository():

        config = load_storage_config()

        backend = config["backend"].lower()

        if backend == "local":

            return LocalStorageRepository()

        if backend == "supabase":

            return SupabaseStorageRepository()

        raise ValueError(
            f"Unknown storage backend: {backend}"
        )


##################################################
# TEST
##################################################

if __name__ == "__main__":

    repository = StorageRouter.get_repository()

    print(type(repository).__name__)