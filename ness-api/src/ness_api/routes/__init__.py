from fastapi import APIRouter

from . import chat, conversations, keys, reminders

router = APIRouter()

router.include_router(chat.router)
router.include_router(conversations.router)
router.include_router(keys.router)
router.include_router(reminders.router)
