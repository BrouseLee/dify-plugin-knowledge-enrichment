from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from core.client import KnowledgeClient
from core.config import ProviderConfig
from core.errors import KnowledgeError
from core.service import WriteReceipt, write_text


class WriteTextTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try:
            config = ProviderConfig.from_credentials(self.runtime.credentials)
        except KnowledgeError as error:
            receipt = WriteReceipt(error_code=error.code, message=str(error))
        else:
            with KnowledgeClient(config) as client:
                receipt = write_text(
                    client, tool_parameters.get("dataset_id"), tool_parameters.get("name"), tool_parameters.get("text")
                )

        yield self.create_variable_message("status", receipt.status)
        yield self.create_variable_message("indexing_status", receipt.indexing_status or "")
        yield self.create_variable_message("batch", receipt.batch or "")
        yield self.create_variable_message("document_id", receipt.document_id or "")
        yield self.create_variable_message("result", receipt.as_result())
