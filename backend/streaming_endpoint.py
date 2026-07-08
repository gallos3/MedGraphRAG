"""
MedGraphRAG - Streaming API Endpoint
Uses engine.stream_answer() for TRUE token-by-token streaming.
"""
import json
from flask import Flask, Response, request, stream_with_context


def create_sse_event(event_type: str, data=None) -> str:
    event = {"type": event_type}
    if event_type == "token":
        event["content"] = data if isinstance(data, str) else ""
    elif event_type == "error":
        event["content"] = str(data)
    elif event_type == "start":
        if isinstance(data, str):
            event["intent"] = data
        elif isinstance(data, dict):
            event.update(data)
    return f"data: {json.dumps(event)}\n\n"


def add_streaming_routes(app: Flask):
    @app.route("/ask_stream", methods=["POST", "OPTIONS"])
    def ask_stream():
        if request.method == "OPTIONS":
            response = Response()
            response.headers["Access-Control-Allow-Origin"] = "*"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type"
            response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
            return response

        data = request.get_json(force=True) or {}
        question = (data.get("question") or "").strip()
        history = data.get("history", []) # Λήψη ιστορικού
        from_voice = bool(data.get("from_voice"))

        web_search_enabled = bool(data.get("webSearch", True))

        if not question:
            return Response("No question", status=400)

        def generate():
            from engine import detect_intent, stream_answer
            intent = detect_intent(question, history)
            yield create_sse_event("start", {"intent": intent})
            try:

                for item in stream_answer(question, history=history, from_voice=from_voice, web_search_enabled=web_search_enabled):
                    if isinstance(item, dict):
                        if item.get('type') == 'action':
                            # Already fully formed action event from engine
                            yield f"data: {json.dumps(item)}\n\n"
                        else:
                            # Legacy dict without type wrapper
                            yield f"data: {json.dumps({'type': 'action', **item})}\n\n"
                    elif isinstance(item, str) and item:
                        # Real token from stream_llm
                        yield create_sse_event("token", item)

            except Exception as e:
                import traceback
                traceback.print_exc()
                yield create_sse_event("error", str(e))

            yield create_sse_event("end")

        return Response(
            stream_with_context(generate()),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
                "Access-Control-Allow-Origin": "*",
                "Content-Type": "text/event-stream; charset=utf-8",
            },
        )

    @app.after_request
    def add_cors_headers(response):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        return response
