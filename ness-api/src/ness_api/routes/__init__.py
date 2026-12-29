from fastapi import APIRouter

from . import chat, keys, reminders

router = APIRouter()

router.include_router(chat.router)
router.include_router(keys.router)
router.include_router(reminders.router)
