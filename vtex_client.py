from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional
import requests


class VtexClient:
    def __init__(self, timeout: int = 10) -> None:
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})

    def search_products(self, base_url: str, query: str, max_results: int = 3) -> List[Dict[str, Any]]:
        clean = query.strip()
        if not clean:
            return []

        if clean.isdigit() and len(clean) >= 8:
            url_ean = f"{base_url}/api/catalog_system/pub/products/search/"
            resp = self.session.get(
                url_ean,
                params={"fq": f"alternateIds_Ean:{clean}"},
                timeout=self.timeout,
            )
            if resp.ok:
                data = resp.json()
                if isinstance(data, list) and data:
                    return data[:max_results]

        url_text = f"{base_url}/api/catalog_system/pub/products/search/{requests.utils.quote(clean)}"
        resp = self.session.get(url_text, params={"_from": 0, "_to": max_results - 1}, timeout=self.timeout)
        if not resp.ok:
            return []
        data = resp.json()
        return data if isinstance(data, list) else []

    def simulate_item(self, base_url: str, item_id: str, seller_id: str) -> Optional[Dict[str, Any]]:
        url = f"{base_url}/api/checkout/pub/orderForms/simulation"
        payload = {
            "items": [{"id": str(item_id), "quantity": 1, "seller": str(seller_id)}],
            "country": "SLV",
        }
        resp = self.session.post(url, json=payload, timeout=self.timeout)
        if not resp.ok:
            return None
        items = resp.json().get("items") or []
        return items[0] if items else None

    def check_query(self, store: Dict[str, Any], query: str) -> List[str]:
        products = self.search_products(store["base_url"], query)
        if not products:
            return []

        lines: List[str] = []
        if not store.get("multi_seller", True):
            for p in products:
                name = p.get("productName", "Sin nombre")
                items = p.get("items") or []
                offer = ((items[0].get("sellers") or [{}])[0].get("commertialOffer") or {}) if items else {}
                price = offer.get("Price")
                list_price = offer.get("ListPrice")
                stock = offer.get("AvailableQuantity", 0)
                lines.append(self._format_result(name, price, list_price, stock > 0))
            return lines

        def resolve_one(prod: Dict[str, Any]) -> Optional[str]:
            name = prod.get("productName", "Sin nombre")
            items = prod.get("items") or []
            if not items:
                return None
            item_id = items[0].get("itemId")
            if not item_id:
                return None

            sim = self.simulate_item(store["base_url"], item_id, store["seller_id"])
            if not sim:
                return f"• *{name}* — sin datos de simulación en sucursal."

            availability = sim.get("availability") == "available"
            selling_cents = sim.get("sellingPrice")
            list_cents = sim.get("listPrice")
            price = selling_cents / 100.0 if isinstance(selling_cents, (int, float)) else None
            list_price = list_cents / 100.0 if isinstance(list_cents, (int, float)) else None
            return self._format_result(name, price, list_price, availability)

        with ThreadPoolExecutor(max_workers=4) as pool:
            for res in pool.map(resolve_one, products):
                if res:
                    lines.append(res)
        return lines

    @staticmethod
    def _format_result(
        name: str,
        price: Optional[float],
        list_price: Optional[float],
        available: bool,
    ) -> str:
        estado = "✅ Disponible" if available else "⚠️ No disponible / sin stock en simulación"
        if price is None:
            return f"• *{name}*\n  Precio no disponible | {estado}"

        promo_txt = ""
        if list_price and list_price > price:
            pct = round(((list_price - price) / list_price) * 100)
            promo_txt = f" (antes ${list_price:.2f} · -{pct}%)"

        return f"• *{name}*\n  Precio: *${price:.2f}*{promo_txt} | {estado}"
