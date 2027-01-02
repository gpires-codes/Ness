from fastapi import APIRouter

from . import chat, conversations, downloads, keys, links, media, reminders

router = APIRouter()

router.include_router(chat.router)
router.include_router(conversations.router)
router.include_router(downloads.router)
router.include_router(keys.router)
router.include_router(links.router)
router.include_router(media.router)
router.include_router(reminders.router)
