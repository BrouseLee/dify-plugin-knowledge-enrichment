from dify_plugin import Tool

from core.reader import read_document


class ReadDocumentTool(Tool):
    def _invoke(self, tool_parameters):
        result, text = read_document(self.runtime.credentials, tool_parameters)
        for key in ("status", "message"):
            yield self.create_variable_message(key, result[key])
        yield self.create_variable_message("result", result)
        if result["status"] == "ok":
            yield self.create_text_message(text)
