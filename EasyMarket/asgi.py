import os
from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'EasyMarket.settings')
django_asgi_app = get_asgi_application()   # initialise Django AVANT tout import de app-code

from channels.routing import ProtocolTypeRouter, URLRouter
from channels.auth import AuthMiddlewareStack
import EasyMarketProducts.routing

application = ProtocolTypeRouter({
    'http': django_asgi_app,
    'websocket': AuthMiddlewareStack(
        URLRouter(
            EasyMarketProducts.routing.websocket_urlpatterns
        )
    ),
})