from typing import Any

from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from core.client import KnowledgeClient
from core.config import ProviderConfig
from core.errors import KnowledgeError


class KnowledgeEnrichmentProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        try:
            config = ProviderConfig.from_credentials(credentials)
        except KnowledgeError as error:
            raise ToolProviderCredentialValidationError(str(error)) from None

        with KnowledgeClient(config) as client:
            for dataset_id in config.allowed_dataset_ids:
                try:
                    client.get_dataset(dataset_id)
                except KnowledgeError as error:
                    raise ToolProviderCredentialValidationError(f"{dataset_id} — {error}") from None
