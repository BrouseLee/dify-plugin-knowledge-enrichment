from dify_plugin import Tool

from core.enrichment import run


class EnrichKnowledge(Tool):
    def _invoke(self, tool_parameters):
        result, data, blob = run(self.runtime.credentials, tool_parameters)
        for key in ("status", "message"):
            yield self.create_variable_message(key, result[key])
        yield self.create_variable_message("result", result)
        yield self.create_variable_message("data", data)
        if blob:
            yield self.create_blob_message(*blob)
