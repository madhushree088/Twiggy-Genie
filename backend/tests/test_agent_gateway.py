import ast
from pathlib import Path


def test_streamable_http_sdk_returns_two_streams_and_gateway_unpacks_two():
    gateway_source = (Path(__file__).parents[1] / "src" / "agent" / "gateway.py").read_text(encoding="utf-8")
    tree = ast.parse(gateway_source)
    stream_contexts = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.AsyncWith):
            continue
        for item in node.items:
            call = item.context_expr
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "streamable_http_client":
                stream_contexts.append(item.optional_vars)
    assert len(stream_contexts) == 1
    unpack = stream_contexts[0]
    assert isinstance(unpack, ast.Tuple)
    assert [element.id for element in unpack.elts] == ["read", "write"]


def test_gateway_forwards_the_callers_bearer_token():
    source = (Path(__file__).parents[1] / "src" / "agent" / "gateway.py").read_text(encoding="utf-8")
    assert 'headers={"Authorization": f"Bearer {token}"}' in source
