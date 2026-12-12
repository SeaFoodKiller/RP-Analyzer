"""M0-02 local shapes only. No client construction, endpoint or inference."""

import json

from google.genai import types
from langchain_core.messages import AIMessage, ToolMessage
from langchain_google_genai._function_utils import convert_to_genai_function_declarations
from langchain_google_genai.chat_models import _parse_chat_history

name = "read_assertion"
schema = {
    "type": "object",
    "properties": {"attemptId": {"type": "integer"}},
    "required": ["attemptId"],
}
config = types.GenerateContentConfig(response_mime_type="application/json", response_json_schema=schema)
assert config.response_json_schema == schema
call = types.FunctionCall(id="call-1", name=name, args={"attemptId": 101})
reply = types.FunctionResponse(id=call.id, name=name, response={"logId": 521})
for part in (call, reply):
    assert type(part).model_validate_json(part.model_dump_json()).id == "call-1"
print("M0-02-SDK local schema and explicit call/result IDs retained")

# Pinned adapter internals. Observe correlation separately from outgoing ID preservation.
tools = convert_to_genai_function_declarations([{"name": name, "parameters": schema}])
declaration = tools[0].function_declarations[0]
assert declaration.name == name and declaration.parameters.required == ["attemptId"]
proposal = AIMessage(content="", tool_calls=[{"id": call.id, "name": name, "args": call.args}])


def history(result_id):
    result = ToolMessage(content=json.dumps(reply.response), tool_call_id=result_id)
    return _parse_chat_history([proposal, result])[1]


request, response = history(call.id)
outgoing = request.parts[0].function_call
returned = response.parts[0].function_response
assert outgoing.name == returned.name == name and outgoing.args == call.args
assert returned.response == reply.response
assert not any(part.function_response for msg in history("wrong") for part in msg.parts)
print("M0-02-LC declaration, paired history, mismatched result omitted",
      "call_id_retained", outgoing.id == call.id, "result_id_retained", returned.id == call.id)
