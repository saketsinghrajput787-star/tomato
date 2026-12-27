from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import eval_auth, commerce, chat
from app.core.auth import get_user_by_token
from app.mcp.server import current_bearer_token, mcp

app = FastAPI(title="Twiggy Genie API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Cache"],
)


@app.middleware("http")
async def mcp_bearer_auth_middleware(request: Request, call_next):
    if request.url.path.startswith("/mcp"):
        auth_header = request.headers.get("authorization", "")
        token = ""
        if auth_header.startswith("Bearer "):
            token = auth_header.removeprefix("Bearer ").strip()
            try:
                get_user_by_token(token)
            except Exception:
                return JSONResponse(status_code=401, content={"detail": "Invalid authentication token."})
        reset_tok = current_bearer_token.set(token)
        try:
            return await call_next(request)
        finally:
            current_bearer_token.reset(reset_tok)
    return await call_next(request)


app.include_router(eval_auth.router)
app.include_router(commerce.router)
app.include_router(chat.router)

# Mount the Streamable HTTP MCP server at /mcp
app.mount("/mcp", mcp.streamable_http_app())


@app.get("/health")
def health():
    return {"status": "ok"}