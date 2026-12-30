from typing import Any

from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from core.adapters import validate_profile
from core.client import KnowledgeClient
from core.config import ProviderConfig
from core.errors import KnowledgeError
from core.reader import validate_reader


class KnowledgeEnrichmentProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        try:
            if credentials.get("profile") == "prompt_reader":
                validate_reader(credentials)
                return
            if validate_profile(credentials) == "export_only":
                return
            config = ProviderConfig.from_credentials(credentials)
        except KnowledgeError as error:
            raise ToolProviderCredentialValidationError(str(error)) from None

        with KnowledgeClient(config) as client:
            for dataset_id in config.allowed_dataset_ids:
                try:
                    client.get_dataset(dataset_id)
                except KnowledgeError as error:
                    raise ToolProviderCredentialValidationError(f"{dataset_id} — {error}") from None
