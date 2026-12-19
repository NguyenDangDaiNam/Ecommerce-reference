from fastapi import APIRouter

from app.api.v1 import admin, auth, cart, categories, chat, moderator, orders, products, seller_services, system, users

api_router = APIRouter()
for module in (auth, users, categories, products, cart, orders, moderator, admin, seller_services, chat, system):
    api_router.include_router(module.router)
