"""HTTP client for the Rozetka.com.ua public read-only API.

Most Rozetka hosts are protected by Cloudflare and reject plain ``requests`` /
``httpx`` traffic with 403. We use ``curl_cffi`` with Chrome TLS impersonation
to look like a real browser. Two hosts (``search.rozetka.com.ua`` and
``product-api.rozetka.com.ua``) don't actually need this, but using the same
client everywhere keeps the code simple.
"""

from __future__ import annotations

from typing import Any

from curl_cffi.requests import AsyncSession


SEARCH = "https://search.rozetka.com.ua"
COMMON = "https://common-api.rozetka.com.ua"
XL = "https://xl-catalog-api.rozetka.com.ua"
PRODUCT = "https://product-api.rozetka.com.ua"
CATALOG = "https://catalog-api.rozetka.com.ua"
USS = "https://uss.rozetka.com.ua"


class RozetkaError(RuntimeError):
    """Raised when the Rozetka API returns an error envelope or non-2xx status."""


class RozetkaClient:
    """Async client for Rozetka's read-only API.

    Use as an async context manager so the underlying HTTP session is closed::

        async with RozetkaClient() as r:
            data = await r.search("samsung galaxy")
    """

    def __init__(self, lang: str = "ua", country: str = "UA") -> None:
        self.lang = lang
        self.country = country
        self._session: AsyncSession | None = None

    async def __aenter__(self) -> "RozetkaClient":
        await self.open()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    async def open(self) -> None:
        if self._session is None:
            self._session = AsyncSession(
                impersonate="chrome",
                headers={
                    "Referer": "https://rozetka.com.ua/",
                    "Accept": "application/json, text/plain, */*",
                    "Accept-Language": "uk-UA,uk;q=0.9,en;q=0.8",
                },
                timeout=30,
            )

    async def close(self) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None

    async def _get(self, url: str, params: dict[str, Any] | None = None) -> Any:
        await self.open()
        assert self._session is not None

        merged: dict[str, Any] = {"country": self.country, "lang": self.lang}
        if params:
            for k, v in params.items():
                if v is None:
                    continue
                if isinstance(v, bool):
                    merged[k] = "true" if v else "false"
                elif isinstance(v, (list, tuple)):
                    merged[k] = ",".join(str(x) for x in v)
                else:
                    merged[k] = v

        r = await self._session.get(url, params=merged)
        if r.status_code >= 400:
            raise RozetkaError(
                f"HTTP {r.status_code} from {url}: {r.text[:300]}"
            )
        try:
            payload = r.json()
        except Exception as exc:
            raise RozetkaError(f"Non-JSON response from {url}: {r.text[:300]}") from exc

        if isinstance(payload, dict):
            if payload.get("success") is False:
                raise RozetkaError(f"Rozetka error: {payload.get('errors')}")
            # Most endpoints return {"data": ...}. Some v2 ones return a bare list.
            if "data" in payload:
                return payload["data"]
        return payload

    # ------------------------------------------------------------------ search

    async def search(
        self,
        text: str,
        *,
        page: int = 1,
        sort: str | None = None,
        section_id: int | None = None,
        producer: str | list[str] | None = None,
        seller: str | None = None,
        price_min: int | None = None,
        price_max: int | None = None,
        state: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> Any:
        """Full-text product search.

        ``sort`` is one of ``cheap | expensive | rank | novelty``. Page size
        is fixed at 60 by Rozetka; the deep-pagination cap is ~1000 results.
        """
        params: dict[str, Any] = {
            "text": text,
            "page": page,
            "front-type": "xl",
        }
        if sort:
            params["sort"] = sort
        if section_id is not None:
            params["section_id"] = section_id
        if producer is not None:
            params["producer"] = (
                producer if isinstance(producer, str) else ",".join(producer)
            )
        if seller:
            params["seller"] = seller
        if price_min is not None or price_max is not None:
            params["price"] = f"{price_min or ''}-{price_max or ''}"
        if state:
            params["state"] = state
        if extra:
            params.update(extra)

        return await self._get(f"{SEARCH}/{self.lang}/search/api/v6/", params)

    # ----------------------------------------------------------------- catalog

    async def browse_category(
        self,
        category_id: int,
        *,
        page: int = 1,
        sort: str | None = None,
        seller: str | None = None,
        state: str | None = None,
        price_min: int | None = None,
        price_max: int | None = None,
        producer: str | list[str] | None = None,
        custom_filters: dict[str, str] | None = None,
        slug: str | None = None,
    ) -> Any:
        """Browse a category page with filters/sort/pagination.

        The catalog endpoint needs the URL to include the category slug
        (``/mobile-phones/c80003/``, not just ``/c80003/``). We fetch the
        canonical slug via ``get_category`` when the caller doesn't supply
        one. Filters must be alphabetically ordered — we do that here.
        """
        if slug is None:
            cat = await self.get_category(category_id)
            base_href = cat["category"]["href"]
        else:
            base_href = f"https://rozetka.com.ua/{self.lang}/{slug}/c{category_id}/"

        filters: dict[str, str] = {}
        if seller:
            filters["seller"] = seller
        if state:
            filters["state"] = state
        if producer:
            filters["producer"] = (
                producer if isinstance(producer, str) else ",".join(producer)
            )
        if price_min is not None or price_max is not None:
            filters["price"] = f"{price_min or ''}-{price_max or ''}"
        if sort:
            filters["sort"] = sort
        if page and page > 1:
            filters["page"] = str(page)
        if custom_filters:
            filters.update(custom_filters)

        filter_str = ";".join(f"{k}={v}" for k, v in sorted(filters.items()))
        url = base_href
        if filter_str:
            url += filter_str + "/"

        data = await self._get(
            f"{COMMON}/v1/api/pages/catalog/category", {"url": url}
        )
        # Follow the canonical redirect if Rozetka issued one.
        if isinstance(data, dict) and "redirect" in data and data["redirect"]:
            canonical = data["redirect"].get("url")
            if canonical:
                return await self._get(
                    f"{COMMON}/v1/api/pages/catalog/category", {"url": canonical}
                )
        return data

    async def browse_url(self, url: str) -> Any:
        """Browse a category by passing the full Rozetka URL directly."""
        data = await self._get(
            f"{COMMON}/v1/api/pages/catalog/category", {"url": url}
        )
        if isinstance(data, dict) and "redirect" in data and data["redirect"]:
            canonical = data["redirect"].get("url")
            if canonical:
                return await self._get(
                    f"{COMMON}/v1/api/pages/catalog/category", {"url": canonical}
                )
        return data

    async def get_category(self, category_id: int) -> Any:
        """Category metadata + breadcrumbs."""
        return await self._get(f"{XL}/v4/categories/get", {"id": category_id})

    async def get_category_tree(self) -> Any:
        """Full mega-menu category tree (large response — cache it)."""
        return await self._get(
            f"{COMMON}/v2/fat-menu/full", {"front-type": "xl"}
        )

    async def get_super_portals(self) -> Any:
        """Top-level "super-portal" category IDs (landing pages)."""
        return await self._get(f"{CATALOG}/v0.1/api/super-portals/list")

    # ----------------------------------------------------------------- product

    async def get_product(self, product_id: int, is_group: bool = False) -> Any:
        """Full single-product info (modern endpoint)."""
        return await self._get(
            f"{COMMON}/v1/api/pages/product/main",
            {"id": product_id, "isGroup": is_group},
        )

    async def get_products(self, product_ids: list[int]) -> Any:
        """Batch product details (modern endpoint).

        Returns title, price, images, brand, variants, etc. for each ID —
        the right call for hydrating search/category result lists. For more
        than 60 IDs, chunk the calls in the caller (Rozetka caps batches).
        """
        if len(product_ids) > 60:
            raise ValueError("Rozetka caps batch product details at 60 IDs per call")
        return await self._get(
            f"{COMMON}/v1/api/product/details", {"ids": product_ids}
        )

    async def get_product_prices(self, product_ids: list[int]) -> Any:
        """Fast bulk price refresh (no full product info)."""
        return await self._get(
            f"{COMMON}/v2/goods/get-price/",
            {
                "ids": product_ids,
                "with_show_in_site": 1,
                "with_wholesale": 1,
            },
        )

    async def get_product_description(self, product_id: int) -> Any:
        """Rich product description (text + structured rich-content blocks)."""
        return await self._get(
            f"{PRODUCT}/v4/goods/get-goods-description", {"goodsId": product_id}
        )

    async def get_product_characteristics(self, product_id: int) -> Any:
        """Grouped technical specifications."""
        return await self._get(
            f"{PRODUCT}/v4/goods/get-characteristic", {"goodsId": product_id}
        )

    async def get_product_seo_tags(self, product_id: int) -> Any:
        """Related/cross-link tags Rozetka shows under the product."""
        return await self._get(
            f"{PRODUCT}/v4/goods/get-seo-data", {"goodsId": product_id}
        )

    async def get_product_marketing_tags(self, product_id: int) -> Any:
        return await self._get(
            f"{PRODUCT}/v4/marketing/get-tags", {"goodsId": product_id}
        )

    async def get_product_promotions(self, product_id: int) -> Any:
        return await self._get(
            f"{PRODUCT}/v4/marketing/get-promotions", {"goodsId": product_id}
        )

    async def get_product_super_offer(self, product_id: int) -> Any:
        return await self._get(
            f"{PRODUCT}/v4/marketing/get-super-offer", {"goodsId": product_id}
        )

    async def get_product_gifts(self, product_id: int) -> Any:
        return await self._get(
            f"{PRODUCT}/v4/marketing/get-gifts", {"goodsId": product_id}
        )

    async def get_product_guarantee(self, product_id: int, category_id: int) -> Any:
        return await self._get(
            f"{PRODUCT}/v4/goods/get-guarantee",
            {"goodsId": product_id, "categoryId": category_id},
        )

    async def get_product_accessories(self, product_id: int) -> Any:
        """Recommended accessories for a product."""
        return await self._get(
            f"{COMMON}/v1/api/user/recommendations/accessories",
            {"id": product_id, "advAbTestSegment": "b"},
        )

    # ----------------------------------------------------------------- reviews

    async def list_reviews(
        self,
        product_id: int,
        *,
        page: int = 1,
        sort: str = "date",
        limit: int = 36,
        type_: str = "comment",
        top_seller_id: int | None = None,
    ) -> Any:
        """List product reviews or questions.

        ``sort``: ``date | from_buyer | helpful | with_attachments``.
        ``type_``: ``comment`` (reviews) or ``question`` (Q&A).
        """
        params: dict[str, Any] = {
            "goods": product_id,
            "page": page,
            "sort": sort,
            "limit": limit,
            "type": type_,
        }
        if top_seller_id is not None:
            params["topSellerId"] = top_seller_id
        return await self._get(f"{PRODUCT}/v4/comments/get", params)

    async def get_review_summary(self, product_ids: list[int]) -> Any:
        """Rating breakdown + counts for one or more products."""
        return await self._get(
            f"{PRODUCT}/v4/comments/get-goods-total",
            {"goodsIds": product_ids},
        )

    async def list_review_attachments(
        self,
        product_id: int,
        *,
        attachment_type: str = "images",
        limit: int = 20,
        offset: int = 0,
    ) -> Any:
        """Photos or videos posted by reviewers.

        ``attachment_type``: ``images`` or ``video``.
        """
        return await self._get(
            f"{PRODUCT}/v4/comments/get-attachments",
            {
                "goodsId": product_id,
                "type": attachment_type,
                "limit": limit,
                "offset": offset,
            },
        )

    # ----------------------------------------------------------------- sellers

    async def get_seller(self, seller_owox_id: int) -> Any:
        """Seller info by owox_id (e.g. ``5`` is Rozetka itself)."""
        return await self._get(
            f"{COMMON}/v1/api/sellers", {"ids": seller_owox_id}
        )

    async def get_seller_by_name(self, name: str) -> Any:
        """Seller info by URL slug (e.g. ``rozetka``)."""
        return await self._get(
            f"{COMMON}/v1/api/sellers", {"ids": "undefined", "name": name}
        )

    async def get_seller_rating(self, seller_owox_id: int) -> Any:
        """Full seller rating breakdown (delivery, manager, convenience…)."""
        return await self._get(
            f"{COMMON}/v1/api/sellers/rating", {"id": seller_owox_id}
        )

    # --------------------------------------------------------------- locations

    async def get_user_location(self) -> Any:
        """IP-based city/location detection."""
        return await self._get(
            f"{COMMON}/v2/locations/get-user-city/"
        )

    async def get_city(self, city_id: str) -> Any:
        """City by UUID."""
        return await self._get(
            f"{COMMON}/v1/api/locations/city", {"id": city_id}
        )

    # --------------------------------------------------------------------- seo

    async def get_product_seo(
        self, product_id: int, page_url: str, tab_name: str = "main,comments"
    ) -> Any:
        return await self._get(
            f"{COMMON}/v1/api/meta/seo/goods",
            {"goodsId": product_id, "tabName": tab_name, "url": page_url},
        )

    # ------------------------------------------------------------------- misc

    async def fetch_session(self) -> Any:
        """Bootstrap a session (cart, comparison, A/B segments, cookies)."""
        return await self._get(
            f"{USS}/session/fetch-v2", {"front-type": "xl"}
        )


__all__ = ["RozetkaClient", "RozetkaError"]
