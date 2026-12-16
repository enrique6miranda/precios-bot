import json
import requests

GEO_POINTS = [
    ("-89.2182", "13.6929"),  # San Salvador / Escalón
    ("-89.2775", "13.6712"),  # Santa Tecla / Santa Elena
    ("-89.3600", "13.8300"),  # Zona norte / Opico / Quezaltepeque
    ("-89.5597", "13.9946"),  # Santa Ana
    ("-88.1775", "13.4833"),  # San Miguel
]

TARGETS = [
    ("walmart_sv", "https://www.walmart.com.sv"),
    ("maxidespensa_sv", "https://www.maxidespensa.com.sv"),
]

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
}


def fetch_pickup_points(base_url: str, lon: str, lat: str) -> list:
    url = f"{base_url}/api/checkout/pub/pickup-points"
    try:
        r = requests.get(
            url,
            params={"geoCoordinates": f"{lon};{lat}", "pageSize": 100},
            headers=HEADERS,
            timeout=15,
        )
        if not r.ok:
            return []
        data = r.json()
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return data["items"]
        return data if isinstance(data, list) else []
    except Exception:
        return []


def main() -> None:
    stores = {}
    seen_keys = set()

    for prefix_key, base_url in TARGETS:
        for lon, lat in GEO_POINTS:
            for raw_item in fetch_pickup_points(base_url, lon, lat):
                if not isinstance(raw_item, dict):
                    continue
                pt = raw_item.get("pickupPoint") if isinstance(raw_item.get("pickupPoint"), dict) else raw_item
                addr = pt.get("address") if isinstance(pt.get("address"), dict) else {}

                pid = str(pt.get("id") or pt.get("pickupPointId") or "").strip()
                addr_id = str(addr.get("addressId") or "").strip()
                friendly = str(pt.get("friendlyName") or pt.get("name") or pid or addr_id).strip()

                if "_" in pid:
                    seller_id = pid.split("_", 1)[0].strip()
                else:
                    seller_id = pid or addr_id

                if not seller_id:
                    continue

                store_id_suffix = pid or addr_id or seller_id
                unique_key = f"{prefix_key}_{store_id_suffix}"
                if unique_key in seen_keys:
                    continue
                seen_keys.add(unique_key)

                stores[unique_key] = {
                    "name": f"{friendly} ({seller_id})",
                    "base_url": base_url,
                    "seller_id": seller_id,
                    "multi_seller": True,
                }

    stores["siman_sv"] = {
        "name": "Siman SV (Catálogo online)",
        "base_url": "https://sv.siman.com",
        "seller_id": "1",
        "multi_seller": False,
    }

    with open("stores_cache.json", "w", encoding="utf-8") as f:
        json.dump(stores, f, ensure_ascii=False, indent=2)

    print(f"Total guardadas: {len(stores)} opciones en stores_cache.json")
    for k, v in list(stores.items())[:15]:
        print(f"  - {k}: {v['name']}")


if __name__ == "__main__":
    main()
