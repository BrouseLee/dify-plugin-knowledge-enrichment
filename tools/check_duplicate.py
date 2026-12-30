from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from core.client import KnowledgeClient
from core.config import ProviderConfig
from core.duplicate import DuplicateResult, check_duplicate
from core.errors import KnowledgeError


class CheckDuplicateTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try:
            config = ProviderConfig.from_credentials(self.runtime.credentials)
        except KnowledgeError as error:
            receipt = DuplicateResult(error_code=error.code, message=str(error))
        else:
            with KnowledgeClient(config) as client:
                receipt = check_duplicate(
                    client,
                    tool_parameters.get("dataset_id"),
                    tool_parameters.get("text"),
                    tool_parameters.get("match_mode"),
                    tool_parameters.get("original_formats"),
                )

        result = receipt.as_result()
        yield self.create_variable_message("status", receipt.status)
        yield self.create_variable_message("fingerprint", receipt.fingerprint or "")
        yield self.create_variable_message("normalization_version", receipt.normalization_version or "")
        yield self.create_variable_message("match_mode", receipt.match_mode or "")
        yield self.create_variable_message("matched_document_ids", receipt.matched_document_ids)
        yield self.create_variable_message("evidence_type", receipt.evidence_type)
        yield self.create_variable_message("checked_documents", receipt.checked_documents)
        yield self.create_variable_message("coverage", result["coverage"])
        yield self.create_variable_message("message", receipt.message)
        yield self.create_variable_message("error_code", receipt.error_code or "")
        yield self.create_variable_message("result", result)
