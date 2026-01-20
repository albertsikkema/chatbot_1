from routers.auth import router as auth_router
from routers.chat import router as chat_router
from routers.documents import router as documents_router
from routers.users import router as users_router

__all__ = ["auth_router", "users_router", "chat_router", "documents_router"]
