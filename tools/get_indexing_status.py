from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from core.client import KnowledgeClient
from core.config import ProviderConfig
from core.errors import KnowledgeError
from core.service import IndexResult, get_indexing_status


class GetIndexingStatusTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try:
            config = ProviderConfig.from_credentials(self.runtime.credentials)
        except KnowledgeError as error:
            result = IndexResult(error_code=error.code, message=str(error))
        else:
            with KnowledgeClient(config) as client:
                result = get_indexing_status(
                    client,
                    tool_parameters.get("dataset_id"),
                    tool_parameters.get("batch"),
                    tool_parameters.get("document_id"),
                )

        yield self.create_variable_message("status", result.status)
        yield self.create_variable_message("indexing_status", result.indexing_status or "")
        yield self.create_variable_message("batch", result.batch or "")
        yield self.create_variable_message("document_id", result.document_id or "")
        yield self.create_variable_message("result", result.as_result())
