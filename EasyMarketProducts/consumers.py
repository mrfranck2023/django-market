# from channels.generic.websocket import AsyncWebsocketConsumer
# import json
# from asgiref.sync import sync_to_async
# from .models import Product

# class BarcodeConsumer(AsyncWebsocketConsumer):
#     async def connect(self):
#         # await self.channel_layer.group_add('barcode_group', self.channel_name)
#         # await self.accept()
#         # Groupe unique par utilisateur (ex: barcode_group_1 pour l'utilisateur avec ID 1)
#         self.user = self.scope["user"]
#         if self.user.is_anonymous:
#             await self.close()
#             return
#         self.group_name = f"barcode_group_{self.user.id}"
#         await self.channel_layer.group_add(self.group_name, self.channel_name)
#         await self.accept()
#         print(f"[WS] connecté, group_name = {self.group_name}")


#     async def disconnect(self, close_code):
#         if hasattr(self, 'group_name') and self.group_name:
#             await self.channel_layer.group_discard(self.group_name, self.channel_name)

#     async def receive(self, text_data):
#         from .models import Product  # Importer ici pour éviter l'initialisation prématurée
#         # Vérifier si text_data est un dictionnaire ou une chaîne
#         if isinstance(text_data, dict):
#             text_data_json = text_data
#         else:
#             text_data_json = json.loads(text_data)

#         barcode = text_data_json.get('barcode')

#         if not barcode:
#             await self.send(text_data=json.dumps({
#                 'error': 'Aucun code-barres fourni'
#             }))
#             return

#         try:
#             # Utiliser sync_to_async pour la requête synchrone
#             product = await sync_to_async(Product.objects.get)(barcode=barcode)
#             product_data = {
#                 'id': product.id,
#                 'name': product.name,
#                 'price': float(product.price),
#                 'barcode': product.barcode,
#             }
            
#             await self.channel_layer.group_send(
#                 self.group_name, #ici on met le nom du groupe ouvert
#                 {
#                     'type': 'product_message',
#                     'product': product_data
#                 }
#             )
#         except Product.DoesNotExist:
#             await self.send(text_data=json.dumps({
#                 'error': f'Produit avec code-barres {barcode} non trouvé'
#             }))

#     async def product_message(self, event):

#         barcode = event['barcode']
#         print("Consumer reçoit barcode waiiiip:", barcode)

#         try:
#             product = await sync_to_async(Product.objects.get)(barcode=barcode)
#             print("Produit trouvé oh waiiiip:", product.name)

#             product_data = {
#                 'id': product.id,
#                 'name': product.name,
#                 'price': float(product.price),
#                 'barcode': product.barcode
#             }

#             await self.send(text_data=json.dumps({
#                 'product': product_data
#             }))

#         except Product.DoesNotExist:
#             await self.send(text_data=json.dumps({
#                 'error': f'Produit {barcode} introuvable'
#             }))


import json

from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from EasyMarketUsers.models import SessionCaisse
from .models import Product

# Code de fermeture que le navigateur reconnaît ("ta session de caisse est terminée")
CODE_SESSION_FERMEE = 4001


def _produit_en_dict(product):
    return {
        'id': product.id,
        'name': product.name,
        'price': float(product.price),
        'barcode': product.barcode,
    }


@sync_to_async
def _scan_autorise(user):
    """Un caissier ne peut scanner que pendant une session de caisse ouverte."""
    if getattr(user, "statut", None) != "caissier":
        return True
    return SessionCaisse.objects.ouvertes().filter(caissier_id=user.id).exists()


class BarcodeConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.user = self.scope["user"]
        if self.user.is_anonymous:
            await self.close()
            return
        # Un groupe par utilisateur : tous les sockets de CE caissier reçoivent ses
        # produits scannés (c'est aussi ce qui donne la traçabilité par caissier).
        self.group_name = f"barcode_group_{self.user.id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, 'group_name'):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive(self, text_data):
        """Reçoit {'barcode': '...'} envoyé par le scanner du navigateur."""
        # Session de caisse fermée (déconnexion, heure de fermeture...) : on refuse et on coupe
        if not await _scan_autorise(self.user):
            await self.send(text_data=json.dumps({'error': 'Votre session de caisse est fermée.'}))
            await self.close(code=CODE_SESSION_FERMEE)
            return

        try:
            data = json.loads(text_data)
        except (TypeError, ValueError):
            return

        barcode = str(data.get('barcode') or '').strip()
        if not barcode:
            await self.send(text_data=json.dumps({'error': 'Aucun code-barres fourni'}))
            return

        try:
            product = await sync_to_async(Product.objects.get)(barcode=barcode)
        except Product.DoesNotExist:
            # L'erreur ne va qu'à la page qui a scanné (pas d'alerte bloquante sur le ticket)
            await self.send(text_data=json.dumps({'error': f'Produit {barcode} introuvable'}))
            return

        # Le produit est diffusé à tous les sockets de ce caissier,
        # donc aussi à celui de script.js qui remplit le ticket
        await self.channel_layer.group_send(
            self.group_name,
            {'type': 'product_message', 'product': _produit_en_dict(product)},
        )

    async def product_message(self, event):
        await self.send(text_data=json.dumps({'product': event['product']}))