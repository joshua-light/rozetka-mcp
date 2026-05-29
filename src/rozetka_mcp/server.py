"""MCP server exposing the Rozetka.com.ua read-only API as tools.

Default response language is Ukrainian. Override per-request with the
``lang`` argument on any tool that accepts it, or globally via the
``ROZETKA_LANG`` env var (``ua`` | ``ru``).
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from mcp.server.fastmcp import Context, FastMCP

from rozetka_mcp.client import RozetkaClient


DEFAULT_LANG = os.environ.get("ROZETKA_LANG", "ua")
DEFAULT_COUNTRY = os.environ.get("ROZETKA_COUNTRY", "UA")


@asynccontextmanager
async def lifespan(_: FastMCP) -> AsyncIterator[dict[str, RozetkaClient]]:
    client = RozetkaClient(lang=DEFAULT_LANG, country=DEFAULT_COUNTRY)
    await client.open()
    try:
        yield {"client": client}
    finally:
        await client.close()


mcp = FastMCP("rozetka", lifespan=lifespan)


def _client(ctx: Context) -> RozetkaClient:
    return ctx.request_context.lifespan_context["client"]


# ============================================================ search & catalog


@mcp.tool()
async def search_products(
    text: str,
    ctx: Context,
    page: int = 1,
    sort: str | None = None,
    section_id: int | None = None,
    producer: str | None = None,
    seller: str | None = None,
    price_min: int | None = None,
    price_max: int | None = None,
    state: str | None = None,
) -> Any:
    """Full-text search across Rozetka products.

    Page size is 60 (fixed by Rozetka). Deep pagination is capped at ~1000
    results — narrow with filters for broad queries.

    Args:
        text: search query (Ukrainian or Russian).
        page: 1-based page index.
        sort: ``cheap`` | ``expensive`` | ``rank`` | ``novelty``.
        section_id: restrict to a category subtree (Rozetka category ID).
        producer: brand slug or comma-separated slugs (e.g. ``samsung,apple``).
        seller: marketplace seller slug (e.g. ``rozetka``).
        price_min / price_max: price range in UAH.
        state: ``new`` | ``used`` | ``refurbished`` | ``stock``.

    Returns: ``data`` object with ``goods`` (id + relevance), ``options``
    (facets), ``pagination``, ``quantities``, ``categories``, ``meta``.
    """
    return await _client(ctx).search(
        text,
        page=page,
        sort=sort,
        section_id=section_id,
        producer=producer,
        seller=seller,
        price_min=price_min,
        price_max=price_max,
        state=state,
    )


@mcp.tool()
async def browse_category(
    category_id: int,
    ctx: Context,
    page: int = 1,
    sort: str | None = None,
    seller: str | None = None,
    state: str | None = None,
    price_min: int | None = None,
    price_max: int | None = None,
    producer: str | None = None,
    custom_filters: dict[str, str] | None = None,
) -> Any:
    """Browse a Rozetka category with filters, sort, and pagination.

    Returns full product tiles (not just IDs) plus facet metadata describing
    every filter available on the category. Use this when the user wants to
    explore a category rather than search by keyword.

    Args:
        category_id: Rozetka category ID (e.g. 80003 for mobile phones).
        page: 1-based page index (page size 60).
        sort: ``cheap`` | ``expensive`` | ``novelty`` | ``rank``.
        seller: ``rozetka`` for first-party only, or another seller slug.
        state: ``new`` | ``used`` | ``refurbished`` | ``stock``.
        price_min / price_max: price range in UAH.
        producer: brand slug or comma-separated slugs.
        custom_filters: additional facet filters, e.g. ``{"ram-83142": "405543"}``.
            Filter slugs are exposed in ``filters.list[*]`` of the response.
    """
    return await _client(ctx).browse_category(
        category_id,
        page=page,
        sort=sort,
        seller=seller,
        state=state,
        price_min=price_min,
        price_max=price_max,
        producer=producer,
        custom_filters=custom_filters,
    )


@mcp.tool()
async def browse_url(url: str, ctx: Context) -> Any:
    """Load a Rozetka catalog page by full URL.

    Convenient when the user pastes a rozetka.com.ua URL with filters already
    applied. Follows the canonical 301 redirect once if needed.
    """
    return await _client(ctx).browse_url(url)


@mcp.tool()
async def get_category(category_id: int, ctx: Context) -> Any:
    """Fetch metadata + breadcrumbs for a single category."""
    return await _client(ctx).get_category(category_id)


@mcp.tool()
async def get_category_tree(ctx: Context) -> Any:
    """Return Rozetka's full mega-menu category tree.

    The response is large (~400KB) — call sparingly. ``category_id`` fields
    on inner nodes can be inaccurate; extract the canonical ID from each
    node's ``manual_url`` (regex ``/c(\\d+)/``) when reliability matters.
    """
    return await _client(ctx).get_category_tree()


@mcp.tool()
async def get_super_portals(ctx: Context) -> Any:
    """List Rozetka's "super-portal" category IDs — special landing pages."""
    return await _client(ctx).get_super_portals()


# =================================================================== products


@mcp.tool()
async def get_product(product_id: int, ctx: Context, is_group: bool = False) -> Any:
    """Fetch the richest single-product payload.

    Includes pricing, images, brand, breadcrumbs, full description, all
    characteristics, variant params (color/storage), and alternate sellers.

    Args:
        product_id: Rozetka goods ID.
        is_group: if True, return the canonical/parent variant of a
            color/storage group instead of this specific SKU.
    """
    return await _client(ctx).get_product(product_id, is_group=is_group)


@mcp.tool()
async def get_products(product_ids: list[int], ctx: Context) -> Any:
    """Batch product details (max 60 IDs per call).

    Best for hydrating search/category result lists. For more than 60 IDs,
    chunk the calls in the caller.
    """
    return await _client(ctx).get_products(product_ids)


@mcp.tool()
async def get_product_prices(product_ids: list[int], ctx: Context) -> Any:
    """Cheap multi-product price refresh — current + old price, USD, bonuses."""
    return await _client(ctx).get_product_prices(product_ids)


@mcp.tool()
async def get_product_description(product_id: int, ctx: Context) -> Any:
    """Long-form product description (plain text + structured rich-content)."""
    return await _client(ctx).get_product_description(product_id)


@mcp.tool()
async def get_product_characteristics(product_id: int, ctx: Context) -> Any:
    """Grouped technical specifications for a product."""
    return await _client(ctx).get_product_characteristics(product_id)


@mcp.tool()
async def get_product_seo_tags(product_id: int, ctx: Context) -> Any:
    """Related/cross-link tags shown under the product (useful as "see also")."""
    return await _client(ctx).get_product_seo_tags(product_id)


@mcp.tool()
async def get_product_marketing(product_id: int, ctx: Context) -> Any:
    """All marketing extras for a product — tags, promotions, super-offer, gifts.

    Returns a dict ``{"tags", "promotions", "super_offer", "gifts"}`` where
    any field may be ``null`` if absent.
    """
    client = _client(ctx)
    tags = await client.get_product_marketing_tags(product_id)
    promotions = await client.get_product_promotions(product_id)
    super_offer = await client.get_product_super_offer(product_id)
    gifts = await client.get_product_gifts(product_id)
    return {
        "tags": tags,
        "promotions": promotions,
        "super_offer": super_offer,
        "gifts": gifts,
    }


@mcp.tool()
async def get_product_guarantee(
    product_id: int, category_id: int, ctx: Context
) -> Any:
    """Warranty/guarantee information for a product."""
    return await _client(ctx).get_product_guarantee(product_id, category_id)


@mcp.tool()
async def get_product_accessories(product_id: int, ctx: Context) -> Any:
    """Recommended accessories for a product (may be empty)."""
    return await _client(ctx).get_product_accessories(product_id)


# ==================================================================== reviews


@mcp.tool()
async def list_reviews(
    product_id: int,
    ctx: Context,
    page: int = 1,
    sort: str = "date",
    limit: int = 36,
    type: str = "comment",
    top_seller_id: int | None = None,
) -> Any:
    """List user reviews or Q&A for a product.

    Args:
        product_id: Rozetka goods ID.
        page: 1-based page index.
        sort: ``date`` | ``from_buyer`` | ``helpful`` | ``with_attachments``.
        limit: page size (default 36).
        type: ``comment`` for reviews, ``question`` for Q&A.
        top_seller_id: surface this seller's replies first.
    """
    return await _client(ctx).list_reviews(
        product_id,
        page=page,
        sort=sort,
        limit=limit,
        type_=type,
        top_seller_id=top_seller_id,
    )


@mcp.tool()
async def get_review_summary(product_ids: list[int], ctx: Context) -> Any:
    """Aggregate rating + per-star counts for one or more products."""
    return await _client(ctx).get_review_summary(product_ids)


@mcp.tool()
async def list_review_attachments(
    product_id: int,
    ctx: Context,
    attachment_type: str = "images",
    limit: int = 20,
    offset: int = 0,
) -> Any:
    """List photos or videos posted by reviewers.

    Args:
        attachment_type: ``images`` or ``video``.
    """
    return await _client(ctx).list_review_attachments(
        product_id,
        attachment_type=attachment_type,
        limit=limit,
        offset=offset,
    )


# ==================================================================== sellers


@mcp.tool()
async def get_seller(seller_owox_id: int, ctx: Context) -> Any:
    """Seller info by ``owox_id`` (Rozetka itself is ``5``)."""
    return await _client(ctx).get_seller(seller_owox_id)


@mcp.tool()
async def get_seller_by_name(name: str, ctx: Context) -> Any:
    """Look up a seller by URL slug (e.g. ``rozetka``, ``foxtrot``)."""
    return await _client(ctx).get_seller_by_name(name)


@mcp.tool()
async def get_seller_rating(seller_owox_id: int, ctx: Context) -> Any:
    """Full seller rating breakdown — delivery, manager, convenience, dispatch."""
    return await _client(ctx).get_seller_rating(seller_owox_id)


# ================================================================== locations


@mcp.tool()
async def get_user_location(ctx: Context) -> Any:
    """IP-based city detection used for localized pricing/availability."""
    return await _client(ctx).get_user_location()


@mcp.tool()
async def get_city(city_id: str, ctx: Context) -> Any:
    """City details by UUID."""
    return await _client(ctx).get_city(city_id)


# ================================================================== entrypoint


def main() -> None:
    """Console script entrypoint — runs the server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
